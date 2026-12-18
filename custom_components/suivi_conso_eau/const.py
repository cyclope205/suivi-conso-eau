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

# Photos de factures : dossier privé `<config>/suivi_conso_eau/photos`, hors des dossiers « media »
# que tout utilisateur de Home Assistant peut parcourir. Identifiants : `media-source://suivi_conso_eau/<fichier>`.
PHOTO_DIR_NAME = "photos"
MEDIA_FOLDER_URI = f"media-source://{DOMAIN}"
MAX_PHOTO_BYTES = 20 * 1024 * 1024

# Ancien emplacement (dossier « media » de Home Assistant), conservé pour migrer les photos existantes.
OLD_MEDIA_DIR_ID = "local"
OLD_MEDIA_FOLDER_NAME = "suivi_conso_eau"
OLD_MEDIA_FOLDER_URI = f"media-source://media_source/{OLD_MEDIA_DIR_ID}/{OLD_MEDIA_FOLDER_NAME}"
