import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email обязателен")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """Сотрудник работодателя или администратор платформы. Вход по email."""

    username = None
    email = models.EmailField("Email", unique=True)
    full_name = models.CharField("Имя и фамилия", max_length=200, blank=True)
    language = models.CharField("Язык интерфейса", max_length=5, default="ru")
    email_verified = models.BooleanField("Почта подтверждена", default=False)
    # «отпечаток» ящика: у Gmail точки и +метки не различаются — второй раз тот же ящик не зарегистрировать
    email_key = models.CharField(max_length=254, blank=True, db_index=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []
    objects = UserManager()

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def __str__(self):
        return self.full_name or self.email

    def save(self, *args, **kwargs):
        from .signup_checks import email_key

        self.email = (self.email or "").strip().lower()
        self.email_key = email_key(self.email)
        super().save(*args, **kwargs)


class Plan(models.Model):
    """Тариф. Лимиты задаёт администратор платформы."""

    code = models.SlugField("Код", unique=True)
    name = models.CharField("Название", max_length=100)
    max_active_campaigns = models.PositiveIntegerField("Активных кампаний", default=1)
    max_candidates_per_month = models.PositiveIntegerField("Завершённых анкет в месяц", default=15)
    max_users = models.PositiveIntegerField("Пользователей", default=2)
    ai_enabled = models.BooleanField("ИИ-функции", default=True)
    price_note = models.CharField("Цена (для себя)", max_length=100, blank=True)
    is_trial = models.BooleanField("Пробный тариф", default=False)
    credits_per_month = models.PositiveIntegerField("Кредитов (анализов) в месяц", default=0)
    price_month_cents = models.PositiveIntegerField("Цена в месяц, центы USD", default=0)
    price_year_cents = models.PositiveIntegerField("Цена за год, центы USD", default=0)
    is_public = models.BooleanField("Показывать клиентам", default=True)
    sort = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        verbose_name = "Тариф"
        verbose_name_plural = "Тарифы"

    def __str__(self):
        return self.name


class Organization(models.Model):
    class Status(models.TextChoices):
        TRIAL = "trial", "Пробный период"
        ACTIVE = "active", "Активна"
        SUSPENDED = "suspended", "Заблокирована"

    name = models.CharField("Название компании", max_length=200)
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.TRIAL)
    plan = models.ForeignKey(Plan, verbose_name="Тариф", on_delete=models.PROTECT, null=True, blank=True)
    trial_ends_at = models.DateTimeField("Пробный период до", null=True, blank=True)
    paid_until = models.DateTimeField("Оплачено до (необязательно)", null=True, blank=True)
    # Модель оплаты — пакеты анкет: каждая отправленная кандидатом анкета списывает одну.
    application_credits = models.PositiveIntegerField("Анкет всего (бесплатные + купленные)", default=0)
    country = models.CharField("Страна", max_length=60, blank=True)
    website = models.CharField("Сайт", max_length=200, blank=True)
    data_retention_days = models.PositiveIntegerField(
        "Срок хранения данных кандидатов, дней", default=0,
        help_text="0 — хранить, пока компания работает с Light CV (удаление по запросу или после прекращения договора)")
    closed_at = models.DateTimeField(
        "Договор прекращён", null=True, blank=True,
        help_text="Через 30 дней после этой даты данные компании (кандидаты, сотрудники, опросы, обращения) удаляются автоматически")
    ai_enabled = models.BooleanField("Использовать ИИ", default=True)
    pulse_access = models.BooleanField("Доступ к «Пульсу команды»", default=False,
                                       help_text="Модуль подключается администратором платформы по договорённости с компанией")
    notify_new_applications = models.BooleanField("Письмо о каждом новом кандидате", default=True)
    reply_to_email = models.EmailField("Почта для ответов кандидатов", blank=True,
                                       help_text="Если пусто — ответ кандидата придёт тому, кто принял решение")
    expiry_notices = models.JSONField("Отправленные напоминания об окончании доступа", default=dict, blank=True)
    signup_ip = models.GenericIPAddressField("IP при регистрации", null=True, blank=True)
    signup_source = models.JSONField("Откуда пришли (метки utm)", default=dict, blank=True,
                                     help_text="utm_source, utm_campaign и т. д. из ссылки, по которой компания пришла на сайт")
    risk_flags = models.JSONField("Признаки повторной регистрации", default=list, blank=True)
    admin_notes = models.TextField("Заметки администратора платформы", blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Организация"
        verbose_name_plural = "Организации"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    # --- доступ и лимиты ---
    @property
    def is_trial_expired(self) -> bool:
        return self.status == self.Status.TRIAL and bool(self.trial_ends_at) and self.trial_ends_at < timezone.now()

    @property
    def is_paid_expired(self) -> bool:
        return self.status == self.Status.ACTIVE and bool(self.paid_until) and self.paid_until < timezone.now()

    @property
    def can_operate(self) -> bool:
        """Можно ли запускать кампании и принимать новых кандидатов."""
        if self.status == self.Status.SUSPENDED:
            return False
        return not (self.is_trial_expired or self.is_paid_expired)

    @property
    def access_state(self) -> str:
        if self.status == self.Status.SUSPENDED:
            return "suspended"
        if self.is_trial_expired:
            return "trial_expired"
        if self.is_paid_expired:
            return "paid_expired"
        if self.applications_left() <= 0:
            return "no_credits"  # анкеты принимаются, анализ ждёт пополнения
        return self.status

    def effective_plan(self) -> Plan:
        from apps.billing.service import active_subscription

        sub = active_subscription(self)
        if sub:
            return sub.plan
        if self.plan and self.status == self.Status.ACTIVE:
            return self.plan
        return Plan.objects.filter(is_trial=True).first() or Plan(code="trial", name="Trial", is_trial=True)

    # --- анкеты (пакеты) ---
    def applications_used(self) -> int:
        from apps.recruiting.models import Application

        return Application.objects.filter(campaign__organization=self, status=Application.Status.SUBMITTED).count()

    def applications_left(self) -> int:
        """Доступно кредитов (анализов) в текущем периоде — по журналу кредитов."""
        from apps.billing.service import balance

        return balance(self).available

    @property
    def is_free(self) -> bool:
        """Компания ещё не покупала анкеты — работает на бесплатных."""
        return self.status == self.Status.TRIAL

    def completed_this_month(self) -> int:
        from apps.recruiting.models import Application

        start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return Application.objects.filter(campaign__organization=self, submitted_at__gte=start).count()


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Владелец"
        ADMIN = "admin", "Администратор"
        RECRUITER = "recruiter", "Рекрутер"
        HIRING_MANAGER = "hiring_manager", "Нанимающий руководитель"
        INTERVIEWER = "interviewer", "Интервьюер"
        PSYCHOLOGIST = "psychologist", "Психолог / психометрист"
        AUDITOR = "auditor", "Аудитор / DPO"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership_rel")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField("Роль", max_length=30, choices=Role.choices, default=Role.RECRUITER)
    is_active = models.BooleanField("Активен", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Сотрудник организации"
        verbose_name_plural = "Сотрудники организаций"

    def __str__(self):
        return f"{self.user} — {self.organization} ({self.get_role_display()})"


def _token():
    return secrets.token_urlsafe(32)


def _invite_expiry():
    return timezone.now() + timedelta(days=7)


class Invitation(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.CharField(max_length=30, choices=Membership.Role.choices, default=Membership.Role.RECRUITER)
    token = models.CharField(max_length=64, unique=True, default=_token)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_invite_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Приглашение"
        verbose_name_plural = "Приглашения"
        ordering = ["-created_at"]

    @property
    def is_valid(self):
        return self.accepted_at is None and self.expires_at > timezone.now()


class Device(models.Model):
    """Устройство (браузер), с которого пользователь входил и подтвердил вход кодом из письма.

    * Вход с известного устройства — без кода; с нового — только после подтверждения по почте.
    * Токены входа привязаны к устройству (sid + epoch): «Выйти» на устройстве или «Отключить» его
      в настройках сразу делает старые токены недействительными.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices", verbose_name="Пользователь")
    key_hash = models.CharField(max_length=64, db_index=True)
    name = models.CharField("Устройство", max_length=120, blank=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("Первый вход", auto_now_add=True)
    last_seen = models.DateTimeField("Последняя активность", auto_now_add=True)
    epoch = models.PositiveIntegerField(default=0)  # +1 при выходе: старые токены недействительны, устройство остаётся знакомым
    revoked_at = models.DateTimeField("Отключено", null=True, blank=True)

    class Meta:
        verbose_name = "Устройство входа"
        verbose_name_plural = "Устройства входа"
        ordering = ["-last_seen"]

    def __str__(self):
        return f"{self.user} — {self.name or 'устройство'}"


class AuthCode(models.Model):
    """Код подтверждения из письма: регистрация, вход с нового устройства, восстановление пароля."""

    class Purpose(models.TextChoices):
        SIGNUP = "signup", "Регистрация"
        LOGIN = "login", "Вход с нового устройства"
        RESET = "reset", "Восстановление пароля"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="auth_codes")
    purpose = models.CharField("Для чего", max_length=10, choices=Purpose.choices)
    code_hash = models.CharField(max_length=64)
    link_hash = models.CharField(max_length=64, db_index=True)
    device_hash = models.CharField(max_length=64)
    device_name = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    sent_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField("Действует до")
    sends = models.PositiveSmallIntegerField(default=1)
    attempts = models.PositiveSmallIntegerField("Попыток ввода", default=0)
    confirmed_at = models.DateTimeField("Подтверждён", null=True, blank=True)
    confirmed_via = models.CharField(max_length=10, blank=True)  # code / link
    used_at = models.DateTimeField("Использован", null=True, blank=True)

    class Meta:
        verbose_name = "Код подтверждения"
        verbose_name_plural = "Коды подтверждения"
        ordering = ["-created_at"]
