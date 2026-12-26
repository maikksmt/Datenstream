from drf_spectacular.authentication import SessionScheme


class ControlSessionScheme(SessionScheme):
    """Beschreibt die Sitzungsanmeldung des Control Centers im OpenAPI-Dokument."""

    target_class = "apps.control.api.base.Session"
    priority = 1
