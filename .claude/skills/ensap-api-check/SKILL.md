---
name: ensap-api-check
description: Vérifier si le site ensap.gouv.fr a changé par rapport à ce que le client Python attend. À utiliser quand une commande ensap signale un format ou une réponse inattendue, ou pour un contrôle avant publication.
---

# Contrôle de l'API ENSAP

Le client web public décrit les adresses utilisées. Ce contrôle est anonyme et ne touche à aucun compte.

1. Lancer `uv run python .claude/skills/ensap-api-check/scripts/check_api.py`.
2. Code 0 : rien n'a changé dans ce que nous utilisons. Le problème vient d'ailleurs : incident du site, session, ou
   format d'une réponse privée.
3. Code 2 : site injoignable, réessayer plus tard. Code 1 : confier l'analyse au sous-agent `ensap-web-analyst`, en lui donnant la liste des écarts et le dossier
   affiché par le script. Les fichiers sont volumineux, ne pas les lire ici.
4. Présenter les écarts et proposer une correction de `client.py`, avec mise à jour de `tests/fake_site.py`, de la liste
   `EXPECTED` du script et de `docs/PLAN.md`.

Ne jamais tester une hypothèse par une vraie connexion : c'est l'utilisateur qui la fait.
