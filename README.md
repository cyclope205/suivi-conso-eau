# Suivi Conso Eau

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![Release](https://img.shields.io/github/v/release/cyclope205/suivi-conso-eau)](https://github.com/cyclope205/suivi-conso-eau/releases)
[![Build](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/validate.yml/badge.svg)](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/validate.yml)
[![Tests](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/tests.yml/badge.svg)](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/tests.yml)
[![Lint](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/lint.yml/badge.svg)](https://github.com/cyclope205/suivi-conso-eau/actions/workflows/lint.yml)
[![Issues](https://img.shields.io/github/issues/cyclope205/suivi-conso-eau)](https://github.com/cyclope205/suivi-conso-eau/issues)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/cyclope205/suivi-conso-eau/blob/main/LICENSE)
[![Downloads](https://img.shields.io/github/downloads/cyclope205/suivi-conso-eau/total)](https://github.com/cyclope205/suivi-conso-eau/releases)
[![Downloads latest](https://img.shields.io/github/downloads/cyclope205/suivi-conso-eau/latest/total)](https://github.com/cyclope205/suivi-conso-eau/releases/latest)
[![Stars](https://img.shields.io/github/stars/cyclope205/suivi-conso-eau)](https://github.com/cyclope205/suivi-conso-eau/stargazers)
[![Forks](https://img.shields.io/github/forks/cyclope205/suivi-conso-eau)](https://github.com/cyclope205/suivi-conso-eau/network/members)

---

### ❤️ Sponsors GitHub

<!--START_SECTION:github-sponsors-->
<!-- Aucun sponsor GitHub public actif pour le moment -->
<!--END_SECTION:github-sponsors-->

---
### ☕ Merci aux donateurs

<!--START_SECTION:paypal-->

<!--END_SECTION:paypal-->

<!--START_SECTION:buy-me-a-coffee-->
<!-- Les nouveaux dons seront ajoutés ici automatiquement -->
<!--END_SECTION:buy-me-a-coffee-->

---

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-cyclope205-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://bmc-eight-red.vercel.app/api/donate?repo=suivi-conso-eau) [![PayPal](https://img.shields.io/badge/PayPal-Donate-00457C?style=for-the-badge&logo=paypal&logoColor=white)](https://bmc-eight-red.vercel.app/api/paypal?repo=suivi-conso-eau&amount=5)

### ☕ Offrez-moi un café pour m'aider à rester éveillé et coder vos intégrations préférées !

En remerciement, votre nom apparaîtra (de façon anonymisée) dans la section « ☕ Merci aux donateurs » ci-dessus.

---

Intégration Home Assistant : suivi du volume, du coût TTC et du prix au m³ de l'eau, à partir des factures papier (photo lue par une IA, ou import CSV).

> ## ⚠️ À lire avant tout : des périodes de relevé, pas des années civiles
>
> Les valeurs saisies sont celles **des périodes de relevé imprimées sur chaque facture** (par exemple du 19/12/2011 au 07/07/2012). Une facture ne correspond **jamais forcément à une année civile**, ni à un mois.
>
> - Les chiffres « par année » et « par mois » affichés par la carte ne sont **pas** des montants facturés pour cette année ou ce mois. Ce sont des **répartitions calculées** de chaque facture sur les années et les mois que sa période recoupe : le volume au prorata des jours, le coût selon les dates propres à chaque ligne quand la facture en imprime, sinon au prorata des jours.
> - Une année peut donc n'être **que partiellement couverte** : la carte indique « Année couverte sur N jours sur 365 par les factures saisies ». Une année incomplète ne se compare pas à une année complète.
> - Les périodes sans facture restent vides : **aucune estimation** n'est faite.
> - Le **prix au m³** est le total TTC de la période (abonnement compris) divisé par le volume de la même période.
> - Le montant **« payé en année »** est rattaché à l'année de la date limite de paiement (ou de prélèvement) imprimée sur la facture, pas à l'année de consommation.
> - Une régularisation remplace l'acompte qu'elle déduit : l'acompte n'est alors plus compté. Le jour de relevé commun à deux factures consécutives n'est compté qu'une fois.
> - Les statistiques externes (`suivi_conso_eau:volume`, `suivi_conso_eau:cout_ttc`) contiennent un cumul avec **un point par facture, à la fin de sa période**.

## Aperçu

Captures réalisées avec des **factures fictives** (aucune donnée réelle).

![Carte Suivi Conso Eau](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/carte.png)

| Importer une facture | Exporter |
| --- | --- |
| ![Importer](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/import.png) | ![Exporter](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/export.png) |

Les photos de factures ne sont visibles que par un administrateur. La carte ne propose pas le bouton photo aux autres utilisateurs, qui ne reçoivent pas non plus les identifiants des photos. Une demande directe de photo par un non-administrateur est refusée (code 403) :

![Refus 403 pour un utilisateur non administrateur](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/acces-non-admin.jpg)

## Prérequis

- Home Assistant avec les intégrations de base `frontend`, `http`, `recorder` et `websocket_api` (déclarées dans le `manifest.json`).
- Pour la **lecture des factures par photo** : une entité **Tâche IA** (`ai_task`) capable de lire des images. Dans les essais, c'est l'entité `ai_task.google_ai_task` qui a été utilisée ; aucune autre n'a été testée. L'intégration `media_source` doit aussi être disponible.
- Un compte Home Assistant **administrateur** : seul un administrateur peut envoyer une photo ou enregistrer une facture.
- Les photos sont rangées dans le dossier de configuration de Home Assistant (`suivi_conso_eau/photos`), hors des dossiers `media` : seul un administrateur peut les envoyer et les afficher.
- Les deux faces de la facture (**recto et verso**) en images ; les PDF ne sont pas acceptés.
- Sans photo, l'import par **CSV** (service `suivi_conso_eau.import_csv` ou fenêtre de la carte) ne demande aucune IA.
- Versions de Home Assistant utilisées pour les tests automatiques : 2026.2 et 2026.12. La version minimale n'a pas été déterminée.

## Installation

### Via HACS (dépôt personnalisé)

Suivi Conso Eau n'est pas dans la liste par défaut de HACS : le bouton ci-dessous propose de l'ajouter comme dépôt personnalisé.

1. Ouvrir le dépôt dans HACS et l'installer :

   [![Ouvrir dans HACS](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/badges/badge-hacs-fr.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=cyclope205&repository=suivi-conso-eau&category=integration)
   [![Ouvrir dans Marketplace](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/badges/badge-marketplace-fr.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=cyclope205&repository=suivi-conso-eau&category=integration)

   ou, dans HACS, menu ⋮ → Dépôts personnalisés → `https://github.com/cyclope205/suivi-conso-eau` → catégorie « Intégration ».
2. Redémarrer Home Assistant, puis vider le cache du navigateur (Ctrl+F5).
3. Ajouter l'intégration :
   [![Ajouter l'intégration](https://raw.githubusercontent.com/cyclope205/suivi-conso-eau/main/docs/badges/badge-add-integration-fr.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=suivi_conso_eau)
   ou Paramètres → Appareils et services → Ajouter une intégration → rechercher « Suivi Conso Eau ».
4. Ajouter `type: custom:suivi-conso-eau-card` à un tableau de bord (la carte est enregistrée automatiquement).

### Installation manuelle

1. Copier le dossier `custom_components/suivi_conso_eau` dans le dossier `custom_components` de Home Assistant.
2. Redémarrer Home Assistant, puis vider le cache du navigateur (Ctrl+F5).
3. Ajouter l'intégration (Paramètres > Appareils et services).
4. Ajouter `type: custom:suivi-conso-eau-card` à un tableau de bord (la carte est enregistrée automatiquement).

## Utilisation

- **Par photo** : bouton d'ajout de la carte, puis « Choisir les photos de la facture » (recto puis verso). L'IA lit la facture ; l'intégration contrôle chaque ligne (quantité × prix, TVA, total TTC recalculé contre le total imprimé), relance l'IA si elle trouve des incohérences, et corrige automatiquement les erreurs de lecture connues. L'enregistrement n'est possible que si le contrôle est entièrement cohérent.
- **Par CSV** : appeler le service `suivi_conso_eau.import_csv` (réservé aux administrateurs, comme `suivi_conso_eau.delete_year`) avec le contenu d'un CSV. Sans `enregistrer`, il ne fait que l'aperçu (erreurs et incohérences de totaux). Avec `enregistrer: true`, il enregistre si l'aperçu est sans erreur.
- **Export** : icône d'export dans l'en-tête de la carte. Au choix, toutes les années ou une seule (les factures dont la période se termine cette année-là). Le CSV exporté est réimportable tel quel. Un administrateur peut aussi cocher « Inclure les photos » : il obtient un fichier ZIP (`factures.csv` et un dossier `photos`, avec deux colonnes `photo_recto` et `photo_verso`). L'import ne relit pas les photos d'un ZIP : il lit seulement le CSV.
- **Capteurs** : volume cumulé, coût TTC cumulé, dernier prix au m³.

## 🚨 ATTENTION : mises en garde sur la transmission des factures à l'IA 🚨

> ### 🚨 LIRE UNE FACTURE PAR PHOTO = ENVOYER LES IMAGES DE VOTRE FACTURE À L'ENTITÉ TÂCHE IA QUE VOUS AVEZ CHOISIE.

- 🚨 **Où vont les images ?** Là où ce fournisseur les traite. Avec un service en ligne, elles **QUITTENT VOTRE RÉSEAU**. Vérifiez ses conditions d'utilisation, sa politique de conservation des données et si vos données peuvent servir à entraîner ses modèles. L'intégration n'a aucun contrôle sur cela.
- 🚨 **Ce que contient une facture** : nom et adresse, identifiant et code d'accès à l'espace abonné, adresse e-mail, IBAN (souvent partiel), numéro de compteur, consommations. L'intégration demande à l'IA de ne recopier ni identifiant, ni code d'accès, ni IBAN, ni adresse, ni nom, mais **ce n'est qu'une consigne** : **l'image envoyée, elle, contient tout.**
- 🚨 **Recommandation : MASQUEZ** ces zones (identifiant, code d'accès, IBAN, adresse, e-mail) avant de photographier, quand la facture le permet, et n'envoyez que les factures que vous acceptez de partager avec ce fournisseur.
- ⚠️ **Stockage local** : les photos sont conservées dans le dossier `suivi_conso_eau/photos` de votre dossier de configuration Home Assistant, hors des dossiers `media` (le navigateur de médias ne les montre pas). Seul un administrateur peut les envoyer, les afficher ou les exporter. Au démarrage, les photos d'une version précédente sont déplacées automatiquement depuis `media/suivi_conso_eau`. Elles sont supprimées si vous annulez l'ajout, si vous supprimez l'année ou si la facture est enregistrée de nouveau avec d'autres photos. Vérifiez que vos sauvegardes incluent le dossier de configuration, et à qui vous donnez accès à votre Home Assistant.
- ⚠️ **L'IA peut se tromper** : elle peut mal lire un chiffre, oublier une ligne ou confondre deux colonnes. Les contrôles automatiques en attrapent beaucoup, mais **pas toutes les erreurs**. Comparez toujours le résultat à la facture papier avant d'enregistrer.

## Limitation de responsabilité

Cette intégration est fournie **« en l'état », sans garantie d'aucune sorte**, expresse ou implicite, notamment d'exactitude, d'exhaustivité, d'adéquation à un usage particulier ou de disponibilité.

- Les montants, volumes et prix affichés sont des **indications personnelles de suivi**. Ils ne remplacent ni vos factures, ni vos relevés, ni les documents de votre fournisseur d'eau, **seuls documents faisant foi**. Ne vous en servez pas pour une déclaration, un litige, un justificatif ou une décision financière sans les vérifier.
- Les répartitions par année ou par mois sont des **calculs** (voir l'avertissement en tête de ce document).
- La lecture par IA est assurée par un service tiers que l'intégration ne maîtrise pas. L'auteur n'est pas responsable de ce que ce service fait des images transmises, ni de ses erreurs de lecture.
- L'utilisateur est seul responsable du choix de transmettre ses factures à l'IA, de la protection de ses données personnelles et de la vérification des résultats.
- **L'auteur et les contributeurs ne sauraient être tenus responsables** d'un dommage, d'une perte de données, d'un préjudice financier ou d'une divulgation de données personnelles résultant de l'utilisation, ou de l'impossibilité d'utiliser, cette intégration. Pensez à sauvegarder Home Assistant avant toute installation ou mise à jour.

Voir aussi le fichier `LICENSE` du dépôt.

## Format CSV

Une ligne par ligne de facture ; l'en-tête de facture se renseigne sur la première ligne. Colonnes obligatoires : `facture;rubrique;montant_ht;taux_tva`. En-tête : `date_emission;type;periode_debut;periode_fin;compteur;index_ancien;index_nouveau;volume_m3;total_ttc;remplace;date_paiement`. Ligne : `libelle;quantite;unite;prix_unitaire_ht;ligne_debut;ligne_fin`. Voir `tests/fixtures/factures_fictives.csv`.

Une régularisation indique `remplace` = numéro de l'acompte, qui n'est alors plus compté. Les périodes sans facture restent vides, sans estimation.
