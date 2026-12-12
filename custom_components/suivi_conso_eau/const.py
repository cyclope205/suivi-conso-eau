"""Constantes de l'intégration Suivi Conso Eau."""

DOMAIN = "suivi_conso_eau"

RUBRIQUES = ("eau_potable", "assainissement", "organismes_publics", "acompte")
TYPES = ("reel", "estime", "acompte", "regularisation")
UNITES = ("m3", "an")
TVA_MAX = 20  # taux de TVA maximal accepté (en %)

# Écart toléré (en euros) entre un montant imprimé et le montant recalculé :
# les factures arrondissent la TVA ligne par ligne ou par taux selon leur format.
TOLERANCE_EUR = "0.02"

SIGNAL_UPDATED = f"{DOMAIN}_updated"

# Dossier des photos de factures, dans le dossier « media » de Home Assistant (protégé par l'authentification).
MEDIA_DIR_ID = "local"
MEDIA_FOLDER_NAME = "suivi_conso_eau"
MEDIA_FOLDER_URI = f"media-source://media_source/{MEDIA_DIR_ID}/{MEDIA_FOLDER_NAME}"
