"""JWT, привязанные к устройству: после выхода или отключения устройства его токены перестают работать сразу.
Здесь только класс проверки (его DRF импортирует при старте); обновление токена — в jwt_refresh.py."""

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken


class DeviceJWTAuthentication(JWTAuthentication):
    def get_validated_token(self, raw_token):
        from .devices import session_ok

        token = super().get_validated_token(raw_token)
        if not session_ok(token):
            raise InvalidToken({"detail": "Сеанс завершён. Войдите снова.", "code": "session_ended"})
        return token
