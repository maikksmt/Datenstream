import re

ADDRESS = re.compile(r"(rtmps?://[^\s/]+)\S*", re.IGNORECASE)
SECRETS = re.compile(
    r"(?i)([\w-]*(?:token|key|playpath|secret|password|authorization))(\s*[=:]\s*)(?:bearer\s+)?\S+"
)


def clean(text: str, secrets: tuple[str, ...] = (), *, limit: int = 400) -> str:
    """Protokolltext ohne Schlüssel, Token und Zielpfade."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[entfernt]")
    text = ADDRESS.sub(r"\1/[entfernt]", text)
    text = SECRETS.sub(r"\1\2[entfernt]", text)
    return "".join(char if char.isprintable() else " " for char in text).strip()[:limit]
