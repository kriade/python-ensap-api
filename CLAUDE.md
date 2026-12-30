@AGENTS.md

## Propre à Claude Code

- Utiliser les documents de l'utilisateur : skill `ensap-documents`.
- Le site semble avoir changé : skill `ensap-api-check`, avant de modifier `client.py`.
- Si une commande sort avec le code 3, demander à l'utilisateur de lancer `uv run ensap login` dans un terminal séparé,
  pas avec le préfixe `!` : sa saisie resterait dans la conversation.
