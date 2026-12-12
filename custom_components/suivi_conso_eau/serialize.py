"""Conversion des factures en dictionnaires JSON, pour le stockage."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from .invoice import Invoice, Line


def _d(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _n(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value)


def _i(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _o(value: Any) -> date | None:
    return None if value is None else date.fromisoformat(value)


def line_to_dict(line: Line) -> dict[str, Any]:
    return {
        "rubrique": line.rubrique, "libelle": line.libelle,
        "montant_ht": str(line.montant_ht), "taux_tva": str(line.taux_tva),
        "quantite": _d(line.quantite), "unite": line.unite,
        "prix_unitaire_ht": _d(line.prix_unitaire_ht),
        "debut": _i(line.debut), "fin": _i(line.fin),
    }  # fmt: skip


def line_from_dict(data: dict[str, Any]) -> Line:
    return Line(
        rubrique=data["rubrique"], libelle=data["libelle"],
        montant_ht=Decimal(data["montant_ht"]), taux_tva=Decimal(data["taux_tva"]),
        quantite=_n(data.get("quantite")), unite=data.get("unite"),
        prix_unitaire_ht=_n(data.get("prix_unitaire_ht")),
        debut=_o(data.get("debut")), fin=_o(data.get("fin")),
    )  # fmt: skip


def invoice_to_dict(inv: Invoice) -> dict[str, Any]:
    return {
        "numero": inv.numero, "date_emission": _i(inv.date_emission), "type": inv.type,
        "periode_debut": _i(inv.periode_debut), "periode_fin": _i(inv.periode_fin),
        "compteur": inv.compteur, "index_ancien": _d(inv.index_ancien),
        "index_nouveau": _d(inv.index_nouveau), "volume_m3": _d(inv.volume_m3),
        "total_ttc": _d(inv.total_ttc), "remplace": inv.remplace,
        "date_paiement": _i(inv.date_paiement),
        "image": inv.image, "image_verso": inv.image_verso,
        "lines": [line_to_dict(ln) for ln in inv.lines],
    }  # fmt: skip


def invoice_from_dict(data: dict[str, Any]) -> Invoice:
    return Invoice(
        numero=data["numero"], date_emission=date.fromisoformat(data["date_emission"]),
        type=data["type"], periode_debut=date.fromisoformat(data["periode_debut"]),
        periode_fin=date.fromisoformat(data["periode_fin"]),
        compteur=data.get("compteur", ""), index_ancien=_n(data.get("index_ancien")),
        index_nouveau=_n(data.get("index_nouveau")), volume_m3=_n(data.get("volume_m3")),
        total_ttc=_n(data.get("total_ttc")), remplace=data.get("remplace"),
        date_paiement=_o(data.get("date_paiement")),
        image=data.get("image"), image_verso=data.get("image_verso"),
        lines=[line_from_dict(ln) for ln in data.get("lines", [])],
    )  # fmt: skip
