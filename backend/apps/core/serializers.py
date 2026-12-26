from rest_framework import serializers


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()
    fields = serializers.DictField(required=False)
    request_id = serializers.CharField(allow_null=True)


DATA_MODES = [("live", "live"), ("demo", "demo")]
