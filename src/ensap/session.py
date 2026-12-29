"""Conservation de la session entre deux commandes, de la même façon sur tous les systèmes."""

import json
from datetime import UTC, datetime
from pathlib import Path

import platformdirs
from pydantic import AwareDatetime, BaseModel, ValidationError

from ensap.client import Cookie
from ensap.storage import write_private


class Session(BaseModel):
    opened_at: AwareDatetime
    cookies: list[Cookie]


class SessionStore:
    """Fichier privé contenant les cookies de session, jamais le mot de passe."""

    def __init__(self, path: Path | None = None) -> None:
        folder = platformdirs.user_state_path("ensap", appauthor=False)
        self.path = path or folder / "session.json"

    def load(self) -> Session | None:
        try:
            return Session.model_validate(json.loads(self.path.read_bytes()))
        except (FileNotFoundError, ValueError, ValidationError):
            return None

    def save(self, cookies: list[Cookie], opened_at: datetime | None = None) -> None:
        session = Session(opened_at=opened_at or datetime.now(UTC), cookies=cookies)
        write_private(self.path, session.model_dump_json().encode())

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
