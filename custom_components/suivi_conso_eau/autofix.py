"""Corrections automatiques, et seulement celles qui sont démontrables, de la lecture d'une facture par l'IA.

Chaque correction est vérifiable sur les chiffres de la facture elle-même ; si plusieurs corrections sont
possibles, on ne corrige pas. Rien n'est inventé : en cas de doute le champ reste tel quel et la facture
reste bloquée par le contrôle de cohérence.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .invoice import TOLERANCE, Invoice, _key, money
from .reader import LINE_COLUMNS, split_lines

_IDX = {name: n for n, name in enumerate(LINE_COLUMNS)}


def _dec(text: str) -> Decimal | None:
    try:
        value = Decimal(text.strip().replace(",", ".").replace(" ", ""))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _dec_text(value: Decimal) -> str:
    return format(value, "f").replace(".", ",")


def _fix_quantity(quantity: str, price: Decimal, amount: Decimal) -> str | None:
    """Quantité lue avec un chiffre manquant (1,151 au lieu de 1,1151) : une seule insertion d'un chiffre
    doit redonner le montant imprimé, sinon on ne touche à rien."""
    base = quantity.strip()
    if not re.fullmatch(r"\d+(,\d+)?", base):
        return None
    found: set[str] = set()
    for pos in range(len(base) + 1):
        for digit in "0123456789":
            cand = base[:pos] + digit + base[pos:]
            if not re.fullmatch(r"\d+(,\d+)?", cand) or cand.startswith(","):
                continue
            value = _dec(cand)
            if value is not None and abs(money(value * price) - amount) <= TOLERANCE:
                found.add(cand)
    # Le candidat doit rester proche de la lecture initiale (un seul chiffre ajouté) et être unique.
    return found.pop() if len(found) == 1 else None


def repair_data(data: dict[str, Any], existing: list[Invoice]) -> tuple[dict[str, Any], list[str]]:
    """Renvoie la réponse de l'IA corrigée et la liste des corrections appliquées (affichées à l'utilisateur)."""
    out = dict(data)
    notes: list[str] = []

    numero = str(out.get("facture") or "")
    clean = re.sub(r"\s*/\s*", "/", numero.strip())
    if clean != numero:
        out["facture"] = clean
        notes.append(f"Numéro de facture mis en forme : « {numero.strip()} » → « {clean} ».")

    rows = split_lines(out.get("lignes"))
    changed = False
    for row in rows:
        qty, price, amount = (
            _dec(row[_IDX["quantite"]]),
            _dec(row[_IDX["prix_unitaire_ht"]]),
            _dec(row[_IDX["montant_ht"]]),
        )
        if qty is None or price is None or amount is None:
            continue
        if abs(money(qty * price) - amount) <= TOLERANCE:
            continue
        label = row[_IDX["libelle"]]
        if price == amount and qty != 1:
            # Le montant de la ligne a été recopié dans la colonne du prix unitaire : on ne l'invente pas, on le vide.
            row[_IDX["prix_unitaire_ht"]] = ""
            notes.append(f"{label} : le prix unitaire était le montant de la ligne, il a été vidé.")
            changed = True
            continue
        fixed = _fix_quantity(row[_IDX["quantite"]], price, amount)
        if fixed is not None:
            notes.append(f"{label} : quantité {row[_IDX['quantite']]} corrigée en {fixed}.")
            row[_IDX["quantite"]] = fixed
            changed = True
    if changed:
        out["lignes"] = "\n".join(";".join(r) for r in rows)

    # Seule une vraie ligne d'acompte rend la facture une régularisation : un montant négatif d'une autre
    # rubrique (remise, correction) reste signalé par le contrôle au lieu d'être masqué.
    has_credit = any(r[_IDX["rubrique"]] == "acompte" for r in rows)
    if has_credit and str(out.get("type") or "").strip() in ("reel", "estime"):
        notes.append(
            f"Type « {out['type']} » changé en « regularisation » : la facture déduit un acompte."
        )
        out["type"] = "regularisation"

    if (
        str(out.get("type") or "").strip() == "regularisation"
        and not str(out.get("remplace") or "").strip()
    ):
        target = _unique_acompte(out, existing)
        if target is not None:
            out["remplace"] = target.numero
            notes.append(
                f"Facture remplacée retrouvée parmi les acomptes enregistrés : {target.numero}."
            )
    return out, notes


def _parse_date(text: Any) -> date | None:
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", str(text or ""))
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


def _unique_acompte(data: dict[str, Any], existing: list[Invoice]) -> Invoice | None:
    """Acompte enregistré, même compteur (connu des deux côtés), pas encore remplacé, dont la période recoupe
    celle de la facture : retenu seulement s'il est unique."""
    start, end = _parse_date(data.get("periode_debut")), _parse_date(data.get("periode_fin"))
    if start is None or end is None:
        return None
    meter = _key(str(data.get("compteur") or ""))
    if not meter:
        return None  # sans numéro de compteur lu, rien ne prouve que l'acompte est le bon
    replaced = {_key(i.remplace) for i in existing if i.remplace}
    found = [
        i
        for i in existing
        if i.type == "acompte"
        and _key(i.numero) not in replaced
        and i.compteur
        and _key(i.compteur) == meter
        and i.periode_debut <= end
        and start <= i.periode_fin
    ]
    return found[0] if len(found) == 1 else None
