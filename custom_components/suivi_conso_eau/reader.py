"""Lecture d'une photo de facture par une entité « Tâche IA » de Home Assistant.

L'IA ne fait que transcrire ce qu'elle lit. Son résultat est converti en CSV puis passe
par le même contrôle que l'import CSV (recalcul des montants, de la TVA et du total) :
rien n'est enregistré sans aperçu et validation de l'utilisateur.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from .const import RUBRIQUES

HEADER_COLUMNS = (
    "facture", "date_emission", "type", "periode_debut", "periode_fin", "compteur",
    "index_ancien", "index_nouveau", "volume_m3", "total_ttc", "remplace", "date_paiement",
)  # fmt: skip
LINE_COLUMNS = (
    "rubrique", "libelle", "quantite", "unite", "prix_unitaire_ht",
    "montant_ht", "taux_tva", "ligne_debut", "ligne_fin",
)  # fmt: skip
CSV_COLUMNS = HEADER_COLUMNS + LINE_COLUMNS
# Champs que l'IA doit toujours renseigner (sans eux la facture ne peut pas être enregistrée).
REQUIRED_FIELDS = ("facture", "date_emission", "type", "periode_debut", "periode_fin")

INSTRUCTIONS = """\
Tu transcris une facture d'eau française en données structurées. Tu reçois deux photos : la première est le recto, la seconde le verso ; utilise les deux (le détail ou le total peut être au verso). Tu ne calcules rien et tu n'inventes rien :
si une valeur n'est pas lisible ou absente, laisse le champ vide.
Ignore et ne recopie jamais : identifiant ou code d'accès à l'espace abonné, IBAN, adresse, nom.
Champs d'en-tête :
- facture : numéro de la facture, tel qu'imprimé, sans espace autour de la barre oblique (ex. 2013/10707 F).
- date_emission, periode_debut, periode_fin : au format JJ/MM/AAAA. La période est celle de la consommation facturée (« du … au … », ou de l'ancien relevé au nouveau relevé).
- type : « reel » (relevé réel), « estime », « acompte » ou « regularisation ». Si la facture déduit un acompte déjà payé (colonne ou lignes « Acompte »), c'est une « regularisation ».
- compteur : numéro du compteur ; index_ancien, index_nouveau : index relevés ; volume_m3 : volume facturé en m3.
- total_ttc : montant total TTC à payer imprimé sur la facture.
- remplace : numéro de la facture d'acompte remplacée, seulement pour une régularisation et seulement s'il est imprimé ; sinon vide (ne le devine pas).
- date_paiement : JJ/MM/AAAA, la date limite de paiement (« net à payer avant le », « à régler avant le ») ou, si la facture est prélevée, la date de prélèvement. Vide si absente.
Champ lignes : une ligne de texte par ligne de détail de la facture, séparées par un retour à la ligne (jamais par « | »), chacune avec 9 valeurs séparées par « ; » dans cet ordre :
rubrique;libelle;quantite;unite;prix_unitaire_ht;montant_ht;taux_tva;ligne_debut;ligne_fin
- rubrique : « eau_potable », « assainissement », « organismes_publics » (redevances Agence de l'eau, etc.) ou « acompte » (acompte déjà payé, montant négatif).
- quantite : recopie exactement la valeur imprimée, avec toutes ses décimales (ex. 1,1151 et non 1,151). Ne l'arrondis jamais.
- unite : « m3 » pour un prix au m3, « an » pour une part fixe / abonnement (quantité = fraction d'année).
- prix_unitaire_ht : le prix HT d'une seule unité (colonne « Prix unitaire HT »), jamais le montant de la ligne ; vide s'il n'est pas imprimé.
- montant_ht : montant HT de la ligne ; taux_tva : taux en % (ex. 5,5 ou 10), obligatoire sur chaque ligne ; dates JJ/MM/AAAA, vides si absentes.
- Acompte : une ligne « acompte » par taux de TVA du tableau des totaux (colonne « Acompte HT »), avec son montant HT négatif et le taux de TVA du même tableau. Ne la saute pas.
- Utilise la virgule décimale, pas de séparateur de milliers, pas de symbole €.
"""


def build_structure() -> dict[str, Any]:
    """Structure attendue pour `ai_task.generate_data` : uniquement des champs texte."""
    fields = {
        name: {"description": desc, "required": name in REQUIRED_FIELDS, "selector": {"text": {}}}
        for name, desc in (
            ("facture", "Numéro de la facture"),
            ("date_emission", "Date d'émission JJ/MM/AAAA"),
            ("type", "reel, estime, acompte ou regularisation"),
            ("periode_debut", "Début de la période de consommation JJ/MM/AAAA (du ...)"),
            ("periode_fin", "Fin de la période de consommation JJ/MM/AAAA (au ...)"),
            ("compteur", "Numéro du compteur"),
            ("index_ancien", "Ancien index"),
            ("index_nouveau", "Nouvel index"),
            ("volume_m3", "Volume facturé en m3"),
            ("total_ttc", "Total TTC à payer"),
            ("remplace", "Numéro de l'acompte remplacé (régularisation)"),
            ("date_paiement", "Date limite de paiement ou de prélèvement JJ/MM/AAAA"),
        )
    }
    fields["lignes"] = {
        "description": "Une ligne par ligne de détail : " + ";".join(LINE_COLUMNS),
        "required": True,
        "selector": {"text": {"multiline": True}},
    }
    return fields


def _clean(value: Any) -> str:
    return " ".join(str(value if value is not None else "").replace(";", ",").split())


def split_lines(text: Any) -> list[list[str]]:
    """Découpe le champ `lignes` en lignes de 9 valeurs.

    Les lignes sont normalement séparées par un retour à la ligne (ou « | »). Certains modèles les
    enchaînent avec « ; » sur une seule ligne : on repère alors le début de chaque ligne à sa rubrique
    (eau_potable, assainissement, organismes_publics, acompte), qui ne peut pas être une valeur d'un autre champ.
    """
    rows: list[list[str]] = []
    width = len(LINE_COLUMNS)
    for raw in re.split(r"[\n|]+", str(text or "")):
        if not raw.strip():
            continue
        cells = [c.strip() for c in raw.split(";")]
        starts = [0]
        for i in range(
            width - 2, len(cells)
        ):  # une ligne compte au moins 7 valeurs avant la suivante
            if cells[i] in RUBRIQUES and i - starts[-1] >= width - 2:
                starts.append(i)
        bounds = starts + [len(cells)]
        for a, b in zip(bounds, bounds[1:], strict=False):
            rows.append((cells[a:b] + [""] * width)[:width])
    return rows


def to_csv(data: dict[str, Any]) -> str:
    """Convertit la réponse de l'IA en CSV au format de l'import (séparateur « ; »)."""
    head = {c: _clean(data.get(c)) for c in HEADER_COLUMNS}
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    first = True
    # Lignes séparées par un retour à la ligne, « | » ou simplement enchaînées par « ; » (voir split_lines).
    for cells in split_lines(data.get("lignes")):
        # Seule la première ligne porte l'en-tête, comme dans le CSV d'import.
        prefix = [head[c] if first or c == "facture" else "" for c in HEADER_COLUMNS]
        writer.writerow(prefix + cells)
        first = False
    return out.getvalue()
