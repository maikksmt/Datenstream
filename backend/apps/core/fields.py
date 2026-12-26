from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .clock import iso_z


@extend_schema_field(OpenApiTypes.DATETIME)
class UtcDateTimeField(serializers.Field):
    """ISO-8601 in UTC mit Z, unabhängig von der Anzeigezeitzone des Servers."""

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value):
        return iso_z(value)


class ValueField(serializers.DecimalField):
    """Fachwert als Dezimalzeichenkette mit sechs Nachkommastellen."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=16, decimal_places=6, **kwargs)
