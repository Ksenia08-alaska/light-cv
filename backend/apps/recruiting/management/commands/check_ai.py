"""Проверка ИИ: python manage.py check_ai"""

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.ai.client import AIError, chat_json, is_configured


class Command(BaseCommand):
    help = "Проверить подключение к OpenRouter одним коротким запросом"

    def handle(self, *args, **opts):
        if not is_configured():
            self.stderr.write(self.style.ERROR("OPENROUTER_API_KEY не задан. Впишите ключ в backend/.env и перезапустите бэкенд."))
            return
        key = settings.OPENROUTER_API_KEY
        self.stdout.write(f"Ключ:   {key[:12]}…{key[-4:]}  (длина {len(key)} символов)")
        problems = []
        if not key.startswith("sk-or-v1-"):
            problems.append("ключ OpenRouter должен начинаться с sk-or-v1-")
        if len(key) != 73:
            problems.append(f"обычный ключ OpenRouter состоит из 73 символов, а у вас {len(key)} — похоже, скопирован не полностью или с лишними символами")
        if any(c in key for c in " \"'<>«»"):
            problems.append("в ключе есть пробелы или кавычки — уберите их")
        for p in problems:
            self.stdout.write(self.style.WARNING("Внимание: " + p))
        self.stdout.write(f"Модель: {settings.OPENROUTER_MODEL}")
        try:
            import httpx

            info = httpx.get(f"{settings.OPENROUTER_BASE_URL}/auth/key", headers={"Authorization": f"Bearer {key}"}, timeout=20).json().get("data") or {}
        except Exception:
            info = {}
        if info.get("is_management_key") or info.get("is_provisioning_key"):
            self.stderr.write(self.style.ERROR("Это управляющий ключ (Management / Provisioning key): им нельзя обращаться к моделям."))
            self.stderr.write("Нужен обычный ключ: openrouter.ai/settings/keys → раздел «API Keys» (не «Management Keys») → Create Key.")
            return
        try:
            data = chat_json('Ответь строго JSON-объектом {"ok": true, "reply": "<одно короткое предложение по-русски>"}.',
                             "Проверка связи с платформой Light CV.", {"ok": None, "reply": str}, max_tokens=80)
        except AIError as e:
            self.stderr.write(self.style.ERROR(f"Ошибка: {e}"))
            if "401" in str(e):
                self.stderr.write("OpenRouter не узнал ключ. Создайте новый ключ: openrouter.ai → Settings → API Keys → Create Key,")
                self.stderr.write("скопируйте его целиком кнопкой копирования и замените строку OPENROUTER_API_KEY в backend/.env.")
            elif "402" in str(e):
                self.stderr.write("Закончился баланс OpenRouter или у ключа стоит лимит расходов.")
            elif "404" in str(e):
                self.stderr.write("Неверное имя модели в OPENROUTER_MODEL.")
            return
        self.stdout.write(self.style.SUCCESS(f"ИИ работает. Ответ модели: {data['reply']}"))
