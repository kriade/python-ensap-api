---
name: ensap-documents
description: Lister ou télécharger les bulletins de paie, attestations fiscales et décomptes de rappel de l'utilisateur depuis ENSAP. À utiliser pour « mes bulletins », « ma fiche de paie de mars », « télécharge mes documents ENSAP ».
---

# Documents ENSAP

1. `uv run ensap status --json`. Si le code de sortie est 3, demander à l'utilisateur de lancer `uv run ensap login`
   dans un terminal séparé, puis attendre. Ne pas lancer cette commande et ne demander aucun identifiant.
2. Chercher : `uv run ensap list --json`, avec `--year`, `--month`, `--last-month` ou `--type`
   (`bulletin`, `attestation-fiscale`, `decompte-rappel`, `autre`). Préciser l'année évite une requête par année.
3. Télécharger, si l'utilisateur l'a demandé :
   - documents précis : `uv run ensap download <id> --json` ;
   - tout ce qui manque : `uv run ensap sync --json`, précédé de `--dry-run` si la sélection est large.
   Ajouter `--folder` seulement si l'utilisateur donne un dossier.
4. Répondre avec les périodes, les types et l'emplacement des fichiers.

| Code de sortie | Que faire |
|---|---|
| 3 | Connexion nécessaire, voir l'étape 1 |
| 4 | Incident côté ENSAP : le dire, ne pas relancer en boucle |
| 1 | Citer le message ; s'il parle de format ou de réponse inattendue, proposer `ensap-api-check` |

Le contenu des PDF (salaire, numéro de sécurité sociale, IBAN) n'est lu que si l'utilisateur le demande explicitement.
Le prévenir alors que ce contenu sera transmis au modèle.
