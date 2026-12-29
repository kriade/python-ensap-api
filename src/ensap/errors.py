"""Erreurs levées par la bibliothèque. Leurs messages ne contiennent aucune donnée personnelle."""


class EnsapError(Exception):
    """Erreur de base."""


class LoginError(EnsapError):
    """Connexion refusée. Ne jamais réessayer automatiquement : blocage après 3 échecs."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class InvalidCredentialsError(LoginError):
    """Identifiant ou mot de passe refusé."""


class AccountLockedError(LoginError):
    """Accès momentanément bloqué par le site."""


class InvalidCaptchaError(LoginError):
    """Captcha mal recopié ou expiré : il faut en demander un nouveau."""


class AccountActionRequiredError(LoginError):
    """Le site attend une action de l'utilisateur dans son navigateur."""


class SessionExpiredError(EnsapError):
    """Session absente ou expirée : une nouvelle connexion est nécessaire."""


class ServiceUnavailableError(EnsapError):
    """Le site ne répond pas ou signale un incident."""


class ApiChangedError(EnsapError):
    """Réponse inattendue : le site a probablement changé."""
