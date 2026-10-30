"""
«Пульс команды» (Team Health): короткий опрос сотрудников раз в 14 дней, адаптация, запросы помощи.

Анонимность заложена в схеме данных:
* Assignment знает, КТО прошёл опрос (для процента прохождения и напоминаний), но не хранит ответов;
* PulseResponse хранит ответы, но не знает, чей он: только цикл и команда, случайный UUID и без времени отправки,
  поэтому ответ нельзя сопоставить с сотрудником ни по порядку, ни по времени;
* личные индексы сотрудника (для его собственной динамики) лежат в Assignment.personal и никогда не отдаются работодателю.
"""

import secrets
import uuid

from django.conf import settings
from django.db import models


def _token():
    return secrets.token_urlsafe(24)


class HealthSettings(models.Model):
    organization = models.OneToOneField("accounts.Organization", on_delete=models.CASCADE, related_name="health")
    enabled = models.BooleanField("Пульс команды включён", default=False)
    min_group = models.PositiveSmallIntegerField("Минимум ответов для показа команды", default=7)
    cycle_days = models.PositiveSmallIntegerField("Периодичность опроса, дней", default=14)
    window_days = models.PositiveSmallIntegerField("Сколько дней открыт опрос", default=7)
    hr_emails = models.CharField("Почта HR для обращений (через запятую)", max_length=500, blank=True)
    emergency_note = models.TextField("Контакты экстренной помощи компании", blank=True)
    adaptation_enabled = models.BooleanField("Опросы адаптации новичков (7/30/90/180 дней)", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Настройки пульса"
        verbose_name_plural = "Настройки пульса"

    def __str__(self):
        return f"Пульс: {self.organization}"


class Team(models.Model):
    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="health_teams")
    name = models.CharField("Команда", max_length=120)
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Руководитель", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="health_teams")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Команда"
        verbose_name_plural = "Команды"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Employee(models.Model):
    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="employees")
    team = models.ForeignKey(Team, verbose_name="Команда", on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    full_name = models.CharField("Имя и фамилия", max_length=200)
    email = models.EmailField("Email", blank=True)  # без почты — ссылку HR отправляет сам (мессенджер)
    position = models.CharField("Должность", max_length=200, blank=True)
    hired_at = models.DateField("Дата выхода", null=True, blank=True)
    language = models.CharField(max_length=5, default="ru")
    token = models.CharField(max_length=64, unique=True, default=_token)  # личная страница сотрудника
    is_active = models.BooleanField("Работает", default=True)
    application = models.ForeignKey("recruiting.Application", on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Сотрудник"
        verbose_name_plural = "Сотрудники"
        ordering = ["full_name"]
        constraints = [models.UniqueConstraint(fields=["organization", "email"], condition=~models.Q(email=""), name="uniq_employee_email")]

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)


class PulseCycle(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Идёт опрос"
        CLOSED = "closed", "Завершён"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="pulse_cycles")
    number = models.PositiveIntegerField("Номер")
    block = models.CharField("Сменный блок", max_length=1)
    starts_at = models.DateTimeField("Начало")
    closes_at = models.DateTimeField("Окончание")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    summary_sent = models.BooleanField(default=False)
    custom = models.JSONField("Свои вопросы компании в этом опросе", default=list, blank=True)  # [{code, text}]

    class Meta:
        verbose_name = "Опрос (цикл)"
        verbose_name_plural = "Опросы (циклы)"
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["organization", "number"], name="uniq_cycle_number")]

    def __str__(self):
        return f"{self.organization} · опрос №{self.number}"


class Assignment(models.Model):
    """Факт приглашения и прохождения. Ответов здесь нет."""

    cycle = models.ForeignKey(PulseCycle, on_delete=models.CASCADE, related_name="assignments")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="assignments")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    token = models.CharField(max_length=64, unique=True, default=_token)
    invited_at = models.DateTimeField(null=True, blank=True)
    reminders = models.PositiveSmallIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    personal = models.JSONField("Личные индексы (видит только сотрудник)", default=dict, blank=True)

    class Meta:
        verbose_name = "Приглашение в опрос"
        verbose_name_plural = "Приглашения в опрос"
        constraints = [models.UniqueConstraint(fields=["cycle", "employee"], name="uniq_assignment")]


class PulseResponse(models.Model):
    """Анонимный ответ: без сотрудника, без времени отправки, со случайным id."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cycle = models.ForeignKey(PulseCycle, on_delete=models.CASCADE, related_name="responses")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    answers = models.JSONField(default=dict)  # {"P01": 4, "P05": null, ...}

    class Meta:
        verbose_name = "Анонимный ответ"
        verbose_name_plural = "Анонимные ответы"


class HelpRequest(models.Model):
    class Mode(models.TextChoices):
        ANONYMOUS = "anonymous", "Анонимно"
        CONTACT = "contact", "Хочу, чтобы со мной связались"

    class Status(models.TextChoices):
        NEW = "new", "Новое"
        IN_PROGRESS = "in_progress", "В работе"
        CLOSED = "closed", "Закрыто"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="help_requests")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    employee = models.ForeignKey(Employee, on_delete=models.SET_NULL, null=True, blank=True, related_name="help_requests")  # пусто, если анонимно
    owner_key = models.CharField(max_length=64, db_index=True, blank=True)  # чтобы сотрудник видел свои анонимные обращения
    mode = models.CharField(max_length=10, choices=Mode.choices)
    topic = models.CharField(max_length=20)
    recipient = models.CharField(max_length=10)  # manager | hr | trusted
    urgency = models.CharField(max_length=10, default="week")  # today | 3days | week | none
    comment = models.TextField(blank=True)
    critical = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW)
    reply = models.TextField("Ответ сотруднику", blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    due_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Запрос помощи"
        verbose_name_plural = "Запросы помощи"
        ordering = ["-created_at"]


class Signal(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Новый"
        REVIEWED = "reviewed", "Рассмотрен"
        ACTION = "action", "План действий"
        CLOSED = "closed", "Закрыт"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="health_signals")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="signals")
    cycle = models.ForeignKey(PulseCycle, on_delete=models.CASCADE, related_name="signals")
    kind = models.CharField(max_length=20)  # drop_red | drop_yellow | workload | safety | participation
    index = models.CharField(max_length=20, blank=True)
    value = models.FloatField(null=True, blank=True)
    delta = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    note = models.TextField(blank=True)
    action_text = models.TextField(blank=True)
    action_owner = models.CharField(max_length=200, blank=True)
    action_due = models.DateField(null=True, blank=True)
    due_notified = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Сигнал"
        verbose_name_plural = "Сигналы"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["team", "cycle", "kind", "index"], name="uniq_signal")]


class PulseQuestion(models.Model):
    """Свой вопрос компании (шкала согласия 1–5). Не входит в общий индекс; по команде — только при пороге анонимности."""

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="pulse_questions")
    text = models.CharField("Вопрос", max_length=300)
    active = models.BooleanField("Включён", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Свой вопрос опроса"
        verbose_name_plural = "Свои вопросы опроса"
        ordering = ["created_at"]

    @property
    def code(self) -> str:
        return f"X{self.pk}"


class AdaptationCheck(models.Model):
    """Опрос адаптации новичка на 7/30/90/180 день. Не анонимный: ответы видят HR и руководитель команды."""

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="adaptation_checks")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="adaptation_checks")
    day = models.PositiveSmallIntegerField("День")
    token = models.CharField(max_length=64, unique=True, default=_token)
    sent_at = models.DateTimeField(null=True, blank=True)
    reminded = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    answers = models.JSONField(default=dict, blank=True)
    comment = models.TextField(blank=True)
    contact = models.CharField(max_length=10, blank=True)  # none | manager | hr | trusted
    score = models.FloatField(null=True, blank=True)
    low = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = "Опрос адаптации"
        verbose_name_plural = "Опросы адаптации"
        ordering = ["employee", "day"]
        constraints = [models.UniqueConstraint(fields=["employee", "day"], name="uniq_adaptation_day")]


class PulsePreview(HealthSettings):
    """Только для админки платформы: страница «Отправить пробный опрос»."""

    class Meta:
        proxy = True
        verbose_name = "Пробный опрос (отправить)"
        verbose_name_plural = "Пробный опрос (отправить)"
