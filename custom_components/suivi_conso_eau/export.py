"""Export des factures enregistrées au format CSV de l'import (réimportable tel quel)."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from .const import MEDIA_FOLDER_URI
from .invoice import Invoice, Line
from .reader import HEADER_COLUMNS, LINE_COLUMNS

PHOTO_COLUMNS = (
    "photo_recto",
    "photo_verso",
)  # colonnes ajoutées dans le CSV du ZIP (ignorées à l'import)


def _num(value: Decimal | None) -> str:
    return "" if value is None else format(value, "f").replace(".", ",")


def _date(value: date | None) -> str:
    return "" if value is None else value.strftime("%d/%m/%Y")


def _header_cells(inv: Invoice) -> dict[str, str]:
    return {
        "facture": inv.numero,
        "date_emission": _date(inv.date_emission),
        "type": inv.type,
        "periode_debut": _date(inv.periode_debut),
        "periode_fin": _date(inv.periode_fin),
        "compteur": inv.compteur or "",
        "index_ancien": _num(inv.index_ancien),
        "index_nouveau": _num(inv.index_nouveau),
        "volume_m3": _num(inv.volume_m3),
        "total_ttc": _num(inv.total_ttc),
        "remplace": inv.remplace or "",
        "date_paiement": _date(inv.date_paiement),
    }


def _line_cells(line: Line) -> dict[str, str]:
    return {
        "rubrique": line.rubrique,
        "libelle": line.libelle,
        "quantite": _num(line.quantite),
        "unite": line.unite or "",
        "prix_unitaire_ht": _num(line.prix_unitaire_ht),
        "montant_ht": _num(line.montant_ht),
        "taux_tva": _num(line.taux_tva),
        "ligne_debut": _date(line.debut),
        "ligne_fin": _date(line.fin),
    }


def invoices_to_csv(
    invoices: list[Invoice], photos: dict[str, tuple[str, str]] | None = None
) -> str:
    """CSV (séparateur « ; ») : l'en-tête de chaque facture est sur sa première ligne, comme à l'import.

    Sans `photos`, aucune photo n'est mentionnée. Avec `photos` (numéro -> chemins recto, verso dans le
    ZIP), deux colonnes supplémentaires les indiquent ; l'import les ignore.
    """
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\n")
    extra = PHOTO_COLUMNS if photos is not None else ()
    writer.writerow(HEADER_COLUMNS + LINE_COLUMNS + extra)
    for inv in sorted(invoices, key=lambda i: (i.periode_debut, i.periode_fin, i.numero)):
        head = _header_cells(inv)
        for n, line in enumerate(inv.lines):
            cells = _line_cells(line)
            row = head if n == 0 else {"facture": inv.numero}
            tail: list[str] = []
            if photos is not None:
                tail = list(photos.get(inv.numero, ("", ""))) if n == 0 else ["", ""]
            writer.writerow(
                [row.get(c, "") for c in HEADER_COLUMNS] + [cells[c] for c in LINE_COLUMNS] + tail
            )
    return out.getvalue()


def _photo_file(media_id: str | None, folder: Path) -> Path | None:
    """Fichier d'une photo de l'intégration, seulement s'il est directement dans son dossier."""
    prefix = MEDIA_FOLDER_URI + "/"
    if not media_id or not media_id.startswith(prefix):
        return None
    name = media_id[len(prefix) :]
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    path = folder / name
    return path if path.is_file() else None


def build_zip(invoices: list[Invoice], folder: Path) -> tuple[bytes, int, int]:
    """ZIP : `factures.csv` + dossier `photos/`. Renvoie (octets, photos ajoutées, photos introuvables).

    Bloquant (lecture de fichiers) : à appeler dans un exécuteur.
    """
    paths: dict[str, tuple[str, str]] = {}
    added: dict[str, Path] = {}
    missing = 0
    for inv in invoices:
        pair = []
        for media in (inv.image, inv.image_verso):
            if not media:
                pair.append("")
                continue
            file = _photo_file(media, folder)
            if file is None:
                missing += 1
                pair.append("")
            else:
                added[file.name] = file
                pair.append(f"photos/{file.name}")
        paths[inv.numero] = (pair[0], pair[1])
    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer, "w", zipfile.ZIP_STORED
    ) as archive:  # les JPEG sont déjà compressés
        archive.writestr("factures.csv", "﻿" + invoices_to_csv(invoices, paths))
        for name, file in added.items():
            archive.write(file, f"photos/{name}")
    return buffer.getvalue(), len(added), missing
