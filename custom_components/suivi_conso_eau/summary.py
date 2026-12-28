"""Résumé JSON des factures, destiné à la carte Lovelace."""

from __future__ import annotations

from typing import Any

from .invoice import (
    Invoice,
    _key,
    completions,
    find_duplicate,
    pending_links,
    replacement_problems,
    with_links,
)
from .stats import annual_summary, effective, monthly_summary, prix_m3


def _f(value) -> float | None:
    return None if value is None else float(value)


def _item(inv: Invoice, replaced_by: dict[str, str], photo_ids: bool) -> dict[str, Any]:
    item = {
        "numero": inv.numero,
        "type": inv.type,
        "date_emission": inv.date_emission.isoformat(),
        "date_paiement": inv.date_paiement.isoformat() if inv.date_paiement else None,
        "debut": inv.periode_debut.isoformat(),
        "fin": inv.periode_fin.isoformat(),
        "jours": (inv.periode_fin - inv.periode_debut).days + 1,
        "volume": _f(inv.volume_m3),
        "ttc": _f(inv.gross.ttc),
        "a_payer": _f(inv.net.ttc),
        "prix_m3": _f(prix_m3(inv)),
        "rubriques": {k: float(v) for k, v in inv.ht_by_rubrique().items()},
        "composantes": {k: float(v) for k, v in inv.components.items()},
        "remplacee_par": replaced_by.get(_key(inv.numero)),
        "photo": bool(inv.image),
        "anomalies": len(inv.check()),
    }
    # Les identifiants donnent accès au contenu (Tâche IA) : réservés aux administrateurs.
    if photo_ids:
        item["image"] = inv.image
        item["image_verso"] = inv.image_verso
    return item


def build_summary(invoices: list[Invoice], photo_ids: bool = True) -> dict[str, Any]:
    replaced_by = {_key(i.remplace): i.numero for i in invoices if i.remplace}
    ordered = sorted(invoices, key=lambda i: (i.periode_fin, i.date_emission))
    items = [_item(i, replaced_by, photo_ids) for i in ordered]
    eff = effective(invoices)
    volume = sum((i.volume_m3 or 0 for i in eff), 0)
    cost = sum((i.gross.ttc for i in eff), 0)
    annual = [
        {
            "annee": year,
            "volume": float(a.volume),
            "ttc": float(a.ttc),
            "prix_m3": _f(a.prix_m3),
            "jours": a.days_covered,
            "complet": a.complete(year),
            "estime": a.estimated,
            "composantes": {k: float(v) for k, v in a.composantes.items()},
            "repartition": [
                {
                    "numero": p["numero"],
                    "debut": p["debut"].isoformat(),
                    "fin": p["fin"].isoformat(),
                    "jours_facture": p["jours_facture"],
                    "jours_annee": p["jours_annee"],
                    "ttc_facture": float(p["ttc_facture"]),
                    "ttc_annee": float(p["ttc_annee"]),
                    "volume_annee": float(p["volume_annee"]),
                }
                for p in a.parts
            ],
        }
        for year, a in annual_summary(invoices).items()
    ]
    monthly = [
        {"mois": f"{y:04d}-{mo:02d}", "volume": float(v), "ttc": float(c)}
        for (y, mo), (v, c) in monthly_summary(invoices).items()
    ]
    # Montant payé par année : année de la date limite de paiement / prélèvement (acomptes et régularisations compris).
    paid: dict[int, list] = {}
    for inv in invoices:
        if inv.date_paiement:
            row = paid.setdefault(inv.date_paiement.year, [0, 0])
            row[0] += inv.net.ttc
            row[1] += 1
    paye = [{"annee": y, "ttc": float(v[0]), "factures": v[1]} for y, v in sorted(paid.items())]
    return {
        "paye_par_annee": paye,
        "sans_date_paiement": sum(1 for inv in invoices if not inv.date_paiement),
        "factures": items,
        "annuel": annual,
        "mensuel": monthly,
        "total": {
            "volume": float(volume),
            "ttc": float(cost),
            "prix_moyen": round(float(cost) / float(volume), 2) if volume else None,
            "factures": len(eff),
        },
    }


def split_duplicates(invoices, existing: list[Invoice]):
    """Sépare les factures nouvelles des doublons (déjà enregistrées, ou répétées dans le même import)."""
    seen = list(existing)
    fresh, dups = [], []
    for inv in invoices:
        if why := find_duplicate(seen, inv):
            dups.append((inv, why))
        else:
            fresh.append(inv)
            seen.append(inv)
    return fresh, dups


def build_preview(
    preview, existing: list[Invoice] | None = None, skip_duplicates: bool = False
) -> dict[str, Any]:
    """Aperçu d'un import (CSV ou lu par l'IA) pour la carte, sans rien enregistrer.

    Avec `skip_duplicates` (import d'un fichier CSV), les doublons sont simplement ignorés et listés ;
    sans, un doublon bloque l'import (ajout d'une seule facture par photo).
    """
    existing_list = existing if existing is not None else []
    fresh, dups = (
        split_duplicates(preview.invoices, existing_list)
        if existing is not None
        else (list(preview.invoices), [])
    )
    shown = fresh if skip_duplicates else preview.invoices
    items = []
    for inv in shown:
        items.append(
            {
                "numero": inv.numero,
                "type": inv.type,
                "date_emission": inv.date_emission.isoformat(),
                "debut": inv.periode_debut.isoformat(),
                "fin": inv.periode_fin.isoformat(),
                "volume": _f(inv.volume_m3),
                "ttc_calcule": _f(inv.net.ttc),
                "ttc_imprime": _f(inv.total_ttc),
                "lignes": [
                    {
                        "rubrique": ln.rubrique,
                        "libelle": ln.libelle,
                        "montant_ht": float(ln.montant_ht),
                        "taux_tva": float(ln.taux_tva),
                    }
                    for ln in inv.lines
                ],
                "incoherences": preview.issues.get(inv.numero, []),
            }
        )
    checked = fresh  # un doublon n'est jamais enregistré : seule la raison du doublon est signalée
    links = pending_links(
        checked, existing_list
    )  # régularisations enregistrées à relier à un acompte importé
    known = with_links(existing_list, links)
    errors = list(preview.errors) + replacement_problems(checked, known)
    doublons = [{"numero": inv.numero, "raison": why} for inv, why in dups]
    if skip_duplicates:
        ok = not errors and not any(preview.issues.get(inv.numero) for inv in fresh)
    else:
        errors += [f"{d['numero']} : {d['raison']}. Elle n'est pas ajoutée." for d in doublons]
        ok = preview.ok and not doublons and not replacement_problems(checked, known)
    a_completer = (
        [new.numero for _, new in completions(existing_list, [inv for inv, _ in dups])]
        if skip_duplicates
        else []
    )
    return {
        "ok": ok,
        "erreurs": errors,
        "factures": items,
        "doublons": doublons,
        "a_completer": a_completer,
        "liens": [f"{reg.numero} remplace désormais {ac.numero}." for reg, ac in links],
    }
