# python-ensap-api

Outil en ligne de commande et bibliothèque Python pour télécharger ses documents de rémunération depuis ensap.gouv.fr.
Usage manuel, sur PC (Windows, macOS, Linux). Les décisions et leur contexte sont dans `docs/PLAN.md`.

## Commandes

```sh
uv sync                                        # installer
uv run pytest                                  # tests, sans réseau
uv run ruff check && uv run ruff format --check
uv run mypy
uv run ensap --help
```

Avant de conclure une modification : ces trois contrôles doivent passer.

## Architecture (`src/ensap/`)

| Fichier | Rôle |
|---|---|
| `client.py` | Requêtes HTTP vers ENSAP, seul endroit qui connaît les adresses du site |
| `models.py`, `dates.py` | Données validées, types de documents, mois en français |
| `errors.py` | Une exception par situation que l'appelant peut traiter |
| `storage.py` | Nom des fichiers, écriture atomique |
| `session.py` | Cookies gardés entre deux commandes |
| `captcha.py` | Affichage du captcha selon le système |
| `service.py` | Opérations partagées par la CLI et le serveur MCP |
| `cli.py`, `mcp_server.py` | Interfaces, sans logique métier |

`tests/fake_site.py` imite le site. Toute nouvelle réponse observée en réel y est ajoutée, avec des données fictives.

## Règles de sécurité

- Ne jamais demander, lire, afficher ou enregistrer le numéro de sécurité sociale, le mot de passe ou les cookies.
- `ensap login` est réservé à l'utilisateur, dans son terminal. Le captcha est lu par un humain : ne pas le résoudre
  automatiquement, ne pas chercher à l'éviter.
- Ne jamais réessayer une connexion : le site bloque l'accès après 3 échecs.
- Ne pas ouvrir les PDF téléchargés ni le fichier de session sans demande explicite de l'utilisateur.
- Aucun message d'erreur, journal ou test ne contient de donnée personnelle réelle.

## Pièges connus

- Tout `POST` sans en-tête `Origin` reçoit un 403 qui ressemble à une page de maintenance.
- Un incident de téléchargement se traduit par une redirection 302 après environ 30 secondes, pas par une erreur 5xx.
- Les cookies du site peuvent déclarer un domaine : le conserver tel quel, sinon la session est perdue.
- Le captcha est noir sur fond transparent : sans fond blanc, il est illisible.

## Conventions

- Code en anglais ; docstrings, messages et documentation interne en français ; README en anglais.
- Données sur la sortie standard, messages sur la sortie d'erreur. Codes de sortie : voir `ensap --help`.
- Un défaut corrigé est accompagné d'un test qui échouait avant.
- Rester portable : `pathlib`, `platformdirs`, encodage UTF-8 explicite.
