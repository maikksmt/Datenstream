"""Konfigurationsschema der Streamprofile.

Gespeichert werden nur Abweichungen. Wirksam ist: Vorgabe im Code, darüber die globalen
Standardwerte, darüber das Profil. Unbekannte Schlüssel werden abgelehnt, damit weder
Tippfehler noch freie Prozessparameter unbemerkt gespeichert werden.
"""

from rest_framework import serializers

from apps.dashboards.modules import DashboardModule

IMMEDIATE = "immediate"
RENDERER_RESTART = "renderer_restart"
NEW_BROADCAST = "new_broadcast"
# Ab wann eine Änderung in einer laufenden Sendesitzung wirkt.
EFFECTS = {
    "display": IMMEDIATE,
    "module": IMMEDIATE,
    "maintenance": IMMEDIATE,
    "recovery": IMMEDIATE,
    "video": RENDERER_RESTART,
    "limits": NEW_BROADCAST,
    "broadcast": NEW_BROADCAST,
}
EFFECT_LABELS = [
    (IMMEDIATE, "wirkt sofort"),
    (RENDERER_RESTART, "nach Encoder-Neustart"),
    (NEW_BROADCAST, "erst mit der nächsten Sendung"),
]


def _choices(*values):
    return [(value, value) for value in values]


class PlainText(serializers.CharField):
    """Einzeiliger Text ohne Steuerzeichen."""

    def to_internal_value(self, data):
        text = super().to_internal_value(data)
        if any(ord(char) < 32 for char in text):
            raise serializers.ValidationError("Steuerzeichen und Zeilenumbrüche sind unzulässig.")
        return text


class DisplaySerializer(serializers.Serializer):
    title = PlainText(max_length=40, default="Pegelmonitor")
    subtitle = PlainText(max_length=80, allow_blank=True, default="")
    source_note = PlainText(
        max_length=120,
        allow_blank=True,
        default="",
        help_text="Zusatz zur festen Quellenangabe; ersetzt sie nicht.",
    )
    timezone = serializers.ChoiceField(_choices("Europe/Berlin", "UTC"), default="Europe/Berlin")
    layout = serializers.ChoiceField(
        [("map_left", "Karte links"), ("map_right", "Karte rechts")], default="map_left"
    )
    show_kpis = serializers.BooleanField(default=True)
    show_rankings = serializers.BooleanField(default=True)
    show_focus = serializers.BooleanField(default=True)
    show_legend = serializers.BooleanField(default=True)


class VideoSerializer(serializers.Serializer):
    resolution = serializers.ChoiceField(_choices("1920x1080", "1280x720"), default="1920x1080")
    fps = serializers.ChoiceField([(25, "25"), (30, "30")], default=30)
    preset = serializers.ChoiceField(
        [
            ("ultrafast", "sparsam (ultrafast)"),
            ("superfast", "ausgewogen (superfast)"),
            ("veryfast", "bessere Kompression (veryfast)"),
        ],
        default="veryfast",
    )
    bitrate_kbps = serializers.IntegerField(min_value=3000, max_value=14000, default=8000)

    def validate(self, attrs):
        # YouTube nennt für 1080p30 mindestens 5 Mbit/s.
        if attrs["resolution"] == "1920x1080" and attrs["bitrate_kbps"] < 5000:
            raise serializers.ValidationError(
                {"bitrate_kbps": ["Für 1920x1080 sind mindestens 5000 kbit/s nötig."]}
            )
        return attrs


class RecoverySerializer(serializers.Serializer):
    encoder_restarts = serializers.IntegerField(
        min_value=0,
        max_value=20,
        default=6,
        help_text="Neustarts von Browser und Encoder je Stunde innerhalb einer Sitzung, mit "
        "Wartezeiten von 5 Sekunden bis 5 Minuten.",
    )
    resume_after_interruption = serializers.BooleanField(
        default=False,
        help_text="Dauerbetrieb: Sitzung nach einem Ausfall des Runners oder Servers fortsetzen, "
        "statt sie zu beenden. Ein bewusster Stop bleibt bestehen.",
    )
    replace_lost_broadcast = serializers.BooleanField(
        default=False,
        help_text="Neue Sendung anlegen und live schalten, wenn eine Livesendung unerwartet endet, "
        "auch bei einem Ende über YouTube Studio. Höchstens drei Ersatzübertragungen in 24 h.",
    )


class MaintenanceSerializer(serializers.Serializer):
    title = PlainText(max_length=60, default="Wartung")
    text = PlainText(
        max_length=200,
        allow_blank=True,
        default="Die Anzeige wird gerade gewartet und ist in Kürze wieder verfügbar.",
    )


class LimitsSerializer(serializers.Serializer):
    test_minutes = serializers.IntegerField(min_value=1, max_value=240, default=10)
    max_hours = serializers.IntegerField(
        min_value=0, max_value=720, default=0, help_text="0 bedeutet ohne Zeitlimit."
    )


class BroadcastSerializer(serializers.Serializer):
    title = PlainText(max_length=100, default="Datenstream live")
    description = serializers.CharField(
        max_length=4900, allow_blank=True, default="", style={"base_template": "textarea.html"}
    )
    privacy = serializers.ChoiceField(
        [("private", "privat"), ("unlisted", "nicht gelistet"), ("public", "öffentlich")],
        default="private",
    )
    made_for_kids = serializers.BooleanField(default=False)
    monitor_stream = serializers.BooleanField(
        default=True, help_text="Vorschau in YouTube, bevor die Sendung live geschaltet wird."
    )
    auto_go_live = serializers.BooleanField(
        default=False, help_text="Ohne weitere Bestätigung live schalten, sobald Video ankommt."
    )
    latency = serializers.ChoiceField([("normal", "normal"), ("low", "niedrig")], default="normal")
    dvr = serializers.BooleanField(default=True)

    def _no_angle_brackets(self, value):
        if "<" in value or ">" in value:
            raise serializers.ValidationError("YouTube erlaubt hier keine spitzen Klammern.")
        return value

    validate_title = _no_angle_brackets
    validate_description = _no_angle_brackets


GROUPS = {
    "display": DisplaySerializer,
    "video": VideoSerializer,
    "recovery": RecoverySerializer,
    "maintenance": MaintenanceSerializer,
    "limits": LimitsSerializer,
    "broadcast": BroadcastSerializer,
}


def groups_for(module: DashboardModule | None) -> dict:
    if module is None:
        return dict(GROUPS)
    return {**GROUPS, "module": module.settings_serializer}


def _check_keys(data, groups):
    if not isinstance(data, dict):
        raise serializers.ValidationError("Objekt mit Einstellungsgruppen erwartet.")
    errors = {}
    for name, values in data.items():
        if name not in groups:
            errors[name] = ["Unbekannte Einstellungsgruppe."]
        elif not isinstance(values, dict):
            errors[name] = ["Objekt erwartet."]
        elif unknown := set(values) - set(groups[name]().fields):
            errors[name] = {key: ["Unbekannte Einstellung."] for key in sorted(map(str, unknown))}
    if errors:
        raise serializers.ValidationError(errors)


def merge(*layers: dict) -> dict:
    """Spätere Ebenen gewinnen je Einstellung; Listen werden ersetzt, nicht verlängert."""
    result: dict = {}
    for layer in layers:
        for group, values in layer.items():
            result[group] = {**result.get(group, {}), **values}
    return result


def _complete(data: dict, groups: dict) -> dict:
    result, errors = {}, {}
    for name, serializer_class in groups.items():
        serializer = serializer_class(data=data.get(name, {}))
        if serializer.is_valid():
            result[name] = dict(serializer.validated_data)
        else:
            errors[name] = serializer.errors
    if errors:
        raise serializers.ValidationError(errors)
    return result


def builtin(module: DashboardModule | None) -> dict:
    return _complete({}, groups_for(module))


def effective(module: DashboardModule, defaults: dict, overrides: dict) -> dict:
    return _complete(merge(defaults, overrides), groups_for(module))


def broadcast_of(defaults: dict, overrides: dict) -> dict:
    """Wirksame Einstellungen der externen Sendung; auf sie bezieht sich jede Freigabe."""
    return _complete(merge(defaults, overrides), {"broadcast": BroadcastSerializer})["broadcast"]


def clean(module: DashboardModule | None, defaults: dict, overrides: dict) -> dict:
    """Geprüfte Abweichungen in normalisierter Form. Geprüft wird das wirksame Ergebnis."""
    groups = groups_for(module)
    _check_keys(overrides, groups)
    complete = _complete(merge(defaults, overrides), groups)
    return {
        group: {key: complete[group][key] for key in values}
        for group, values in overrides.items()
        if values
    }


def changed_groups(old: dict, new: dict) -> list[str]:
    return [name for name in EFFECTS if old.get(name) != new.get(name)]


def changes(old: dict, new: dict) -> dict:
    """Nichtgeheime Gegenüberstellung für das Auditprotokoll."""
    result = {}
    for group in sorted(set(old) | set(new)):
        before, after = old.get(group, {}), new.get(group, {})
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                result[f"{group}.{key}"] = {"alt": before.get(key), "neu": after.get(key)}
    return result
