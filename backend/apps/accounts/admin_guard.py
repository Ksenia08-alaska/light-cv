"""Закрывает /admin/ для вошедших в систему пользователей без прав персонала.

Адрес админки не меняется (на нём настроены поддомены). Анонимный пользователь по-прежнему
видит форму входа Django, но войти может только сотрудник платформы (is_staff);
обычный клиент компании с активной сессией получает 404, как будто страницы нет.
"""
from django.http import HttpResponseNotFound


class AdminGuardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/admin"):
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated and not user.is_staff:
                return HttpResponseNotFound()
        return self.get_response(request)
