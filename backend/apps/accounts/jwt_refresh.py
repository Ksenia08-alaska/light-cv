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
        from django.contrib.auth import get_user_model

        try:
            data = super().validate(attrs)
        except get_user_model().DoesNotExist:
            # учётную запись удалили, а в браузере остался старый токен — просим войти заново, а не падаем с ошибкой 500
            raise InvalidToken({"detail": "Сеанс завершён. Войдите снова.", "code": "user_not_found"})
        if token.get("sid"):
            Device.objects.filter(pk=token["sid"]).update(last_seen=timezone.now())
        return data


class DeviceRefreshView(TokenRefreshView):
    serializer_class = DeviceRefreshSerializer
