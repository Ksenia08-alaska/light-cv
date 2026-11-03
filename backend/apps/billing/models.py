"""
Подписки и кредиты (ТЗ «Тарифы, кредиты и лимиты вакансий», ред. 1.1).

1 кредит = 1 успешно завершённый анализ анкеты кандидата по конкретной вакансии.
* Подписка START / PRO / BUSINESS даёт месячную квоту; период привязан к дате активации, остатки не переносятся.
* Годовая оплата — 12 отдельных месячных начислений, не одно большое.
* Докупленные кредиты действуют до конца текущего расчётного периода.
* Бесплатный старт — 3 анкеты без срока (пробный грант).
* Оплата пока вручную: администратор платформы оформляет подписку и пакеты в админке.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class Subscription(models.Model):
    class Cycle(models.TextChoices):
        MONTH = "month", "Помесячно"
        YEAR = "year", "За год"

    class Status(models.TextChoices):
        ACTIVE = "active", "Действует"
        CANCELLED = "cancelled", "Завершена"

    organization = models.OneToOneField("accounts.Organization", on_delete=models.CASCADE, related_name="subscription", verbose_name="Компания")
    plan = models.ForeignKey("accounts.Plan", on_delete=models.PROTECT, verbose_name="Тариф")
    cycle = models.CharField("Оплата", max_length=5, choices=Cycle.choices, default=Cycle.MONTH)
    started_at = models.DateTimeField("Дата активации", help_text="От неё считаются месячные периоды начисления кредитов")
    paid_until = models.DateTimeField("Оплачено до")
    status = models.CharField("Статус", max_length=10, choices=Status.choices, default=Status.ACTIVE)
    note = models.CharField("Комментарий (счёт, договор)", max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Подписка"
        verbose_name_plural = "Подписки"

    def __str__(self):
        return f"{self.organization} — {self.plan} ({self.get_cycle_display()})"


class CreditGrant(models.Model):
    class Source(models.TextChoices):
        TRIAL = "trial", "Бесплатный старт"
        INCLUDED = "included", "По подписке"
        TOPUP = "topup", "Докупка"
        LEGACY = "legacy", "Остаток старых пакетов"
        MANUAL = "manual", "Ручная корректировка"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="credit_grants", verbose_name="Компания")
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True, related_name="grants")
    source = models.CharField("Источник", max_length=10, choices=Source.choices)
    amount = models.IntegerField("Кредитов")
    period_start = models.DateTimeField("Начало действия")
    expires_at = models.DateTimeField("Сгорает", null=True, blank=True, help_text="Пусто — без срока (бесплатный старт)")
    key = models.CharField("Ключ идемпотентности", max_length=120, unique=True)
    price_cents = models.PositiveIntegerField("Цена, центы USD", default=0)
    note = models.CharField("Комментарий", max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Начисление кредитов"
        verbose_name_plural = "Начисления кредитов"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_source_display()}: {self.amount}"


class CreditEntry(models.Model):
    """Неизменяемый журнал: начисления, списания, освобождения резервов, корректировки."""

    class Kind(models.TextChoices):
        GRANT = "grant", "Начисление"
        RESERVE = "reserve", "Резерв"
        CHARGE = "charge", "Списание"
        RELEASE = "release", "Резерв снят"
        ADJUST = "adjust", "Корректировка"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="credit_entries")
    grant = models.ForeignKey(CreditGrant, on_delete=models.SET_NULL, null=True, blank=True, related_name="entries")
    campaign = models.ForeignKey("recruiting.Campaign", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    application = models.ForeignKey("recruiting.Application", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    delta = models.IntegerField(default=0)
    key = models.CharField(max_length=120, unique=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Запись журнала кредитов"
        verbose_name_plural = "Журнал кредитов"
        ordering = ["-created_at"]


class CreditRequest(models.Model):
    """Заявка клиента на подписку или докупку (оплата пока вручную через администратора)."""

    class Kind(models.TextChoices):
        PLAN = "plan", "Подключить тариф"
        TOPUP = "topup", "Докупить кредиты"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="credit_requests", verbose_name="Компания")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="Кто отправил")
    kind = models.CharField("Что", max_length=6, choices=Kind.choices)
    plan_code = models.CharField("Тариф", max_length=20, blank=True)
    cycle = models.CharField("Период", max_length=5, blank=True)
    amount = models.PositiveIntegerField("Кредитов", default=0)
    contact_method = models.CharField("Связаться через", max_length=10, blank=True,
                                      choices=[("telegram", "Telegram"), ("phone", "Телефон"), ("email", "Почта")])
    contact = models.CharField("Контакт", max_length=120, blank=True)
    comment = models.CharField("Реквизиты / комментарий", max_length=600, blank=True)
    done = models.BooleanField("Обработана", default=False)
    created_at = models.DateTimeField("Дата", auto_now_add=True)

    class Meta:
        verbose_name = "Заявка на оплату"
        verbose_name_plural = "Заявки на оплату"
        ordering = ["-created_at"]
