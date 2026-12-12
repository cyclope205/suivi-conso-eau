"""Import CSV de factures d'eau : une ligne de CSV par ligne de facture, avec aperçu."""

from __future__ import annotations

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .invoice import Invoice, Line

REQUIRED = ("facture", "rubrique", "montant_ht", "taux_tva")
HEADER_FIELDS = (
    "date_emission", "type", "periode_debut", "periode_fin", "compteur",
    "index_ancien", "index_nouveau", "volume_m3", "total_ttc", "remplace", "date_paiement",
)  # fmt: skip


MAX_CSV_CHARS = 1_000_000  # au-delà, le fichier n'est pas une liste de factures


class CsvImportError(ValueError):
    """Erreur corrigeable par l'utilisateur."""


@dataclass
class ImportPreview:
    invoices: list[Invoice] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    issues: dict[str, list[str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors and not any(self.issues.values())


def _norm(value: str) -> str:
    text = unicodedata.normalize("NFKD", (value or "").replace("﻿", "").strip())
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return text.replace(" ", "_")


def _num(value: str | None) -> Decimal | None:
    text = (value or "").replace("\xa0", "").replace(" ", "").replace("€", "").strip()
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        number = Decimal(text)
    except InvalidOperation as err:
        raise CsvImportError(f"valeur numérique invalide : {value!r}") from err
    if not number.is_finite():  # NaN et Infinity ne sont pas des montants
        raise CsvImportError(f"valeur numérique invalide : {value!r}")
    return number


def _date(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise CsvImportError(f"date invalide : {value!r}")


def _need(value, name: str):
    if value is None:
        raise CsvImportError(f"champ obligatoire manquant : {name}")
    return value


def _line(row: dict[str, str]) -> Line:
    return Line(
        rubrique=_norm(row.get("rubrique", "")),
        libelle=(row.get("libelle") or "").strip(),
        montant_ht=_need(_num(row.get("montant_ht")), "montant_ht"),
        taux_tva=_need(_num(row.get("taux_tva")), "taux_tva"),
        quantite=_num(row.get("quantite")),
        unite=_norm(row.get("unite", "")) or None,
        prix_unitaire_ht=_num(row.get("prix_unitaire_ht")),
        debut=_date(row.get("ligne_debut")),
        fin=_date(row.get("ligne_fin")),
    )


def _header(row: dict[str, str]) -> dict:
    return {
        "date_emission": _date(row.get("date_emission")),
        "type": _norm(row.get("type", "")) or None,
        "periode_debut": _date(row.get("periode_debut")),
        "periode_fin": _date(row.get("periode_fin")),
        "compteur": (row.get("compteur") or "").strip(),
        "index_ancien": _num(row.get("index_ancien")),
        "index_nouveau": _num(row.get("index_nouveau")),
        "volume_m3": _num(row.get("volume_m3")),
        "total_ttc": _num(row.get("total_ttc")),
        "remplace": (row.get("remplace") or "").strip() or None,
        "date_paiement": _date(row.get("date_paiement")),
    }


def parse_csv(text: str) -> ImportPreview:
    """Analyse un CSV (séparateur ; ou ,) et renvoie un aperçu sans rien enregistrer."""
    if len(text) > MAX_CSV_CHARS:
        raise CsvImportError("fichier trop volumineux")
    text = text.replace("﻿", "")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = ";" if first.count(";") >= first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    reader.fieldnames = [_norm(n) for n in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in reader.fieldnames]
    if missing:
        raise CsvImportError(f"colonnes manquantes : {', '.join(missing)}")

    preview = ImportPreview()
    headers: dict[str, dict] = {}
    lines: dict[str, list[Line]] = {}
    bad: set[str] = set()
    for number, raw in enumerate(reader, start=2):
        row = {k: (v or "") for k, v in raw.items() if k}
        numero = row.get("facture", "").strip()
        if not numero:
            preview.errors.append(f"ligne {number} : numéro de facture vide")
            continue
        try:
            head = _header(row)
            line = _line(row)
        except CsvImportError as err:
            preview.errors.append(f"ligne {number} ({numero}) : {err}")
            bad.add(numero)
            continue
        known = headers.setdefault(numero, head)
        for key in HEADER_FIELDS:
            if head[key] not in (None, "") and known[key] not in (None, "", head[key]):
                preview.errors.append(f"ligne {number} ({numero}) : {key} incohérent")
                bad.add(numero)
            elif known[key] in (None, ""):
                known[key] = head[key]
        lines.setdefault(numero, []).append(line)

    for numero, head in headers.items():
        if numero in bad:
            continue
        absent = [
            k for k in ("date_emission", "type", "periode_debut", "periode_fin") if not head[k]
        ]
        if absent:
            preview.errors.append(f"{numero} : champs d'en-tête manquants : {', '.join(absent)}")
            continue
        invoice = Invoice(numero=numero, lines=lines[numero], **head)
        preview.invoices.append(invoice)
        preview.issues[numero] = invoice.check()
    return preview
