"""Обновление токена с проверкой устройства."""

from django.utils import timezone
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .devices import session_ok
from .models import Device


class DeviceRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            token = RefreshToken(attrs["refresh"])
        except TokenError as e:
            raise InvalidToken(e.args[0])
        if not session_ok(token):
            raise InvalidToken({"detail": "Сеанс завершён. Войдите снова.", "code": "session_ended"})
        data = super().validate(attrs)
        if token.get("sid"):
            Device.objects.filter(pk=token["sid"]).update(last_seen=timezone.now())
        return data


class DeviceRefreshView(TokenRefreshView):
    serializer_class = DeviceRefreshSerializer
