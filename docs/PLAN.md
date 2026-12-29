# Audit et plan de remise en service

Établi le 2026-12-29 à partir du code du dépôt, des projets PHP `php-api-fr-gouv-ensap-interface` et `-object`,
du script Ruby d'origine (`mqu/ensap`) et du client web public ENSAP v12.0.1.
Aucune connexion authentifiée n'a été effectuée : ce qui en dépend est signalé « à vérifier ».

## 1. Pourquoi le projet ne fonctionne plus

1. **La connexion a changé.** Le site officiel utilise `POST /public/connexion/v1` et exige un captcha.
   Il répond aussi 403 (page de maintenance) à tout `POST` sans en-tête `Origin` ou `Referer`, ce que le code
   n'envoie pas. Avec cet en-tête, l'ancien `/authentification` redirige (307) vers `/`.
2. **Les dépendances sont cassées.** `requests==2.24.0` ne s'importe pas sous Python 3.13
   (`No module named 'urllib3.packages.six.moves'`), et `dateparser` manque dans `requirements.txt`.

### Connexion actuelle, lue dans le client web

Tous les `POST` doivent porter `Origin: https://ensap.gouv.fr`.

1. `GET /public/captcha/v1` renvoie `{uuid, image, audio}`. L'image et l'audio sont encodés deux fois en base64.
2. `POST /public/connexion/v1`, corps JSON `{identifiant, secret, code, uuid}`.
   `secret` est le mot de passe passé dans `encodeURIComponent`.
3. Code `60` : succès. Puis `POST /prive/initialiserhabilitation/v1` avec `{}`.

| Code | Sens |
|---|---|
| 60 | connecté |
| 61 | échec d'identification |
| 62, 64 | échec avec blocage, compte bloqué |
| 63 | identifiant absent |
| 65 | plusieurs comptes |
| 66 | service indisponible |
| 67 | message fourni par le serveur |
| 68 | authentification requise (HTTP 401) |
| 76 | captcha invalide |

Le site bloque momentanément l'accès **après 3 échecs** : l'outil ne doit jamais réessayer seul un mot de passe.

## 2. Comparaison

| Sujet | Ce dépôt | Projet PHP | Site actuel |
|---|---|---|---|
| Connexion | `POST /authentification` | `POST /`, formulaire | `POST /public/connexion/v1`, JSON et captcha |
| Habilitation après connexion | absente | oui | oui |
| Jeton `XSRF-TOKEN` | absent | renvoyé en en-tête | à vérifier |
| Années | `accueilconnecte` | `accueilconnecte` | aussi `listeranneeremunerationpaie/v1` |
| Liste des documents de paie | `remunerationpaie/v1?annee=` | identique | identique |
| Téléchargement | `telechargerremunerationpaie/v1` | identique | identique |
| Type de document | déduit de `libelle3` | `codeSousThemeGed` (43 bulletin, 45 attestation, 47 rappel) | `codeSousThemeGed` |
| Pensions, titres, documents employeur | non | non | oui |
| Déconnexion | `GET` | non vérifié | `POST` |
| Lecture du contenu des bulletins | non | oui, par coordonnées PDF | sans objet |

**Le projet PHP n'est pas une référence fiable pour la connexion.** Il ne mentionne ni captcha ni `/public/connexion`,
et ses commits récents examinés sont de la maintenance d'outillage. `POST /` répond encore à une requête vide (code 80),
mais rien ne prouve qu'il accepte de vrais identifiants. Il reste utile pour les modèles de données, les codes de
documents et la lecture des bulletins (licence MIT).

## 3. Défauts du code existant

| Gravité | Défaut | Emplacement |
|---|---|---|
| Critique | Identifiants à écrire en clair dans les scripts | `example/*.py` |
| Haute | Échec de connexion ignoré par les exemples, qui continuent | `example/*.py` |
| Haute | Libellé sans mois : plantage `AttributeError` (reproduit) | `ensap/connector.py`, `parse_documents` |
| Haute | Décompte de rappel avec un mois classé en bulletin `BP` (reproduit) | `parse_documents` |
| Haute | En janvier, cherche décembre de l'année **en cours** | `example/download_specific_month_file.py` |
| Moyenne | Nom de fichier du serveur utilisé sans contrôle dans le chemin | `save_file` |
| Moyenne | Écriture non atomique : une coupure laisse un PDF tronqué | `save_file` |
| Moyenne | Ni délai maximal, ni contrôle du statut HTTP ou du type de contenu | tout le connecteur |
| Moyenne | Tout est retéléchargé à chaque lancement | `save_file` |
| Basse | `print` dans la bibliothèque, dictionnaires non typés | tout le connecteur |
| Basse | Ni packaging, ni tests, ni CI | dépôt |

## 4. Choix techniques

- **Captcha saisi par l'utilisateur** (décidé le 2026-12-29, seul mode de connexion pour le moment)**.** L'outil affiche l'image (ou joue l'audio) et attend la saisie. Pas de résolution
  automatique : ce serait contourner une protection du site. Conséquence : pas de synchronisation sans présence humaine,
  sauf pendant la durée de vie d'une session (à mesurer).
- **Python 3.13 minimum**, testé sur 3.13, 3.14 et 3.15. `uv`, `pyproject.toml`, `uv.lock`, organisation `src/ensap/`.
- **Dépendances** : `httpx`, `pydantic`, `typer`, `pillow`, `platformdirs`. `dateparser` disparaît (table des 12 mois).
- **Développement** : `pytest`, `respx`, `ruff`, `mypy`.
- **Secrets** : mot de passe saisi à chaque connexion et jamais enregistré. Jamais en argument, en fichier ou dans les logs.

## 5. Plan d'exécution

### Phase 0 : valider la connexion (bloquante)
- Script minimal (retiré depuis, remplacé par la commande `ensap`) : captcha, connexion, habilitation, liste d'une année, un téléchargement, déconnexion.
- Lancé par le propriétaire du compte dans son terminal, une tentative à la fois.
- Relever sans donnée personnelle : structure des réponses, cookies, besoin du jeton XSRF, durée de session.
- **Fini quand** un PDF valide est téléchargé. Sinon, étudier une connexion dans un vrai navigateur.

- **Essai du 2026-12-29** : captcha, connexion, habilitation et listes validés en réel. Le téléchargement a dépassé
  30 s (cause non établie). `XSRF-TOKEN` est bien émis. Une liste ne contient plus `nomDocument` : le nom de fichier
  devra venir de `Content-Disposition` ou des libellés. La déconnexion répond 302, effet à vérifier.
- **Incident côté ENSAP le 2026-12-29** : le téléchargement répond 302 après 30 à 38 s, sans PDF. Le propriétaire du
  compte obtient aussi « Un incident technique est apparu » dans son navigateur. À refaire quand le site sera rétabli.
  La bibliothèque devra reconnaître ce cas (« service indisponible ») et ne jamais enregistrer la réponse comme un PDF.

### Phase 1 : socle technique
- `pyproject.toml`, `uv.lock`, `src/ensap/`, `ruff`, `mypy`, `pytest`, `.gitignore` complété.
- CI GitHub Actions sur les trois versions de Python, sans accès au site réel.
- **Fini quand** `uv sync && uv run pytest` passe sur un clone neuf.
- **Réalisé le 2026-12-29** sur la branche `modernisation`. L'ancien connecteur est déplacé sans modification et exclu
  de `ruff` et `mypy` ; trois défauts connus sont décrits par des tests `xfail` stricts, à lever en phase 2.

### Phase 2 : bibliothèque
- `client.py` (HTTP, session), `auth.py` (captcha, connexion), `models.py`, `storage.py`, `errors.py`.
- Une exception par cas utile : identifiants, compte bloqué, captcha, session expirée, service indisponible, API modifiée.
- Correction de tous les défauts de la section 3, chacun avec son test.
- Fixtures fictives uniquement ; test contre le site réel séparé et lancé à la main.
- **Fini quand** la bibliothèque reproduit le parcours de la phase 0.

- **Réalisé le 2026-12-29**, sauf validation réelle : la bibliothèque est testée sur un faux site, et le vrai n'a servi
  qu'au captcha. `respx` n'a pas été nécessaire. Reste à vérifier quand ENSAP sera rétabli :
  - le téléchargement d'un PDF (une redirection est aujourd'hui traitée comme un incident) ;
  - la stabilité de `documentUuid` d'une session à l'autre : le nom des fichiers et `sync` en dépendent ;
  - le format réel de `libelle1`, d'où vient le mois, pour chaque type de document.

### Phase 3 : ligne de commande
- Exigence du 2026-12-29 : PC sous Windows, macOS et Linux. Serveur sans écran : souhaité, non bloquant.
- `ensap login`, `logout`, `status`, `list`, `sync` (documents manquants, avec filtres), `download` (par identifiant).
- Session gardée dans un fichier privé, identique sur tous les systèmes. Pas de trousseau : absent des serveurs.
- Captcha ouvert dans la visionneuse du système, sinon dessiné en braille dans le terminal.
- **Réalisé le 2026-12-29**, sauf validation réelle. Tests passés sous macOS et Linux ; sous Windows, seuls le typage
  et la disponibilité des paquets sont vérifiés, la CI reste à lancer.
- La durée réelle d'une session se relève avec `ensap status`.

### Phase 3 bis : connexion à distance par Discord (proposée)
- But : `ensap login --via discord` sur un serveur. Le bot envoie l'image, l'utilisateur répond, le script continue.
- Un bot est nécessaire : un webhook ne sait pas lire les réponses. Message privé plutôt que canal partagé.
- Seule la réponse de l'utilisateur autorisé (identifiant Discord configuré) au message du captcha est acceptée.
- Seuls l'image et les caractères du captcha passent par Discord, jamais le NIR, le mot de passe ni un document.
- NIR, mot de passe et jeton du bot : lus dans des fichiers secrets du serveur, à protéger comme le compte lui-même.
- Délai d'attente limité, une seule tentative de connexion par exécution.
- Interface commune « présenter un captcha, obtenir une réponse », pour ajouter ensuite Telegram ou autre.

### Phase 4 : usage par les LLM
- `AGENTS.md` : source commune (architecture, commandes, règles de sécurité). `CLAUDE.md` court qui l'importe.
- `.claude/settings.json` : tests et lint autorisés, lecture des secrets et des PDF refusée par défaut.
- Deux skills : `ensap-documents` (utiliser la CLI) et `ensap-api-check` (comparer le client web public à nos endpoints).
- Un sous-agent en lecture seule pour l'analyse du client web, dont les fichiers volumineux encombrent le contexte.
- Serveur MCP local optionnel : `status`, `list`, `download`. Il n'expose ni connexion ni mot de passe.
- Le contenu des bulletins (NIR, IBAN, salaire) n'est transmis à un modèle que sur demande explicite, NIR et IBAN masqués.
- **Fini quand** Claude et un autre agent listent et téléchargent un document sans voir de secret.

### Phase 5 : extensions, selon le besoin
- Pensions, titres de pension, documents employeur.
- Extraction des bulletins en JSON ou CSV, en s'inspirant du parseur PHP.
- Connexion par navigateur pour FranceConnect.

### Phase 6 : publication
- README en français, guide de migration, changelog, version 1.0, éventuellement PyPI.

Ordre : 0, puis 1, 2, 3, 4. Les phases 5 et 6 sont indépendantes.
