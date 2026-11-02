import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

DEFAULT_WEIGHTS = {
    "work_sample": 35,  # рабочие задания и профессиональные навыки
    "interview": 25,  # ситуационные задания (SJT) + структурированные открытые ответы
    "cognitive": 15,  # когнитивное рассуждение
    "experience": 10,  # подтверждённый релевантный опыт (резюме)
    "profile": 10,  # рабочий поведенческий профиль
    "motivation": 5,  # мотивация и доступность
}


def _token(n=24):
    return secrets.token_urlsafe(n)


def public_token():
    return secrets.token_urlsafe(9)


class Campaign(models.Model):
    class Kind(models.TextChoices):
        SINGLE = "single", "Один сотрудник"
        TEAM = "team", "Команда"
        POOL = "pool", "Кадровый резерв"

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        ACTIVE = "active", "Идёт набор"
        CLOSED = "closed", "Завершена"

    class AIPolicy(models.TextChoices):
        FORBIDDEN = "forbidden", "Использование ИИ запрещено"
        DISCLOSED = "disclosed", "Разрешено при раскрытии"
        ALLOWED = "allowed", "Часть рабочего процесса"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="campaigns")
    kind = models.CharField("Тип", max_length=10, choices=Kind.choices, default=Kind.SINGLE)
    title = models.CharField("Название", max_length=200)
    description = models.TextField("Описание для кандидатов", blank=True)
    budget_limit = models.PositiveIntegerField("Лимит анализов на текущий месяц", default=0)
    budget_period = models.DateTimeField("Период лимита", null=True, blank=True)
    budget_auto_renew = models.BooleanField("Восстанавливать лимит в новом месяце", default=False)
    budget_alert = models.PositiveSmallIntegerField(default=0)  # последний отправленный уровень предупреждения: 80/95/100
    status = models.CharField("Статус", max_length=10, choices=Status.choices, default=Status.DRAFT)
    public_token = models.CharField(max_length=32, unique=True, default=public_token)
    deadline = models.DateTimeField("Дедлайн", null=True, blank=True)
    language = models.CharField("Язык по умолчанию", max_length=5, default="ru")
    weights = models.JSONField("Веса компонентов", default=dict)
    strict_mode = models.BooleanField("Strict Attempt Mode", default=False)
    ai_policy = models.CharField(max_length=12, choices=AIPolicy.choices, default=AIPolicy.FORBIDDEN)
    collect_telegram = models.BooleanField(default=True)
    collect_instagram = models.BooleanField(default=False)
    require_cv = models.BooleanField(default=True)
    include_cognitive = models.BooleanField(default=True)
    include_profile = models.BooleanField(default=True)
    include_open = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    # правки общего банка вопросов только для этой кампании: {qid: {hidden, text, options, rubric, trait, reverse}}
    bank_overrides = models.JSONField("Изменения вопросов банка", default=dict, blank=True)
    notify_emails = models.CharField("Кому отправить итоги", max_length=500, blank=True)
    response_time = models.CharField("Когда кандидату ждать ответа", max_length=120, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Кампания"
        verbose_name_plural = "Кампании"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_weights(self) -> dict:
        w = dict(DEFAULT_WEIGHTS)
        w.update({k: v for k, v in (self.weights or {}).items() if k in DEFAULT_WEIGHTS})
        return w

    @property
    def is_open(self) -> bool:
        if self.status != self.Status.ACTIVE:
            return False
        return not (self.deadline and self.deadline < timezone.now())


class Role(models.Model):
    """Роль (вакансия) внутри кампании. В «Команде» ролей несколько, у каждой — число мест."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="roles")
    title = models.CharField("Название роли", max_length=200)
    description = models.TextField("Обязанности", blank=True)
    seats = models.PositiveIntegerField("Мест", default=1)
    level = models.CharField("Уровень", max_length=60, blank=True)
    employer_note = models.TextField("Примечание работодателя", blank=True)
    required_skills = models.JSONField("Обязательные навыки", default=list, blank=True)
    nice_skills = models.JSONField("Желательные навыки", default=list, blank=True)
    criteria = models.JSONField("Критерии", default=list, blank=True)  # [{name, weight, description}]
    profile_targets = models.JSONField("Целевой рабочий профиль", default=dict, blank=True)  # {trait: low|mid|high}
    success_criteria = models.TextField("Критерии успеха через 3–6 месяцев", blank=True)
    criteria_confirmed = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Роль"
        verbose_name_plural = "Роли"
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class CustomQuestion(models.Model):
    """Свой вопрос работодателя в любой категории анкеты (задание, условия, ситуации, логика, профиль, открытый)."""

    class Kind(models.TextChoices):
        CHOICE = "choice", "Выбор варианта"
        OPEN = "open", "Открытый ответ"
        LIKERT = "likert", "Шкала согласия"

    class Component(models.TextChoices):
        WORK_SAMPLE = "work_sample", "Рабочее задание / навыки"
        MOTIVATION = "motivation", "Мотивация и доступность"
        PROFILE = "profile", "Рабочий стиль"
        COGNITIVE = "cognitive", "Логика"
        SJT = "sjt", "Рабочие ситуации"
        OPEN = "open", "Открытые вопросы"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="questions")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, null=True, blank=True, related_name="questions")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CHOICE)
    component = models.CharField(max_length=20, choices=Component.choices, default=Component.WORK_SAMPLE)
    text = models.TextField("Вопрос")
    options = models.JSONField(default=list, blank=True)  # [{text, score}] score 0..3
    rubric = models.TextField("Критерии оценки ответа", blank=True)
    trait = models.CharField("Качество (для рабочего стиля)", max_length=20, blank=True)
    reverse = models.BooleanField("Обратное утверждение", default=False)
    hidden = models.BooleanField("Скрыт", default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Вопрос работодателя"
        verbose_name_plural = "Вопросы работодателя"
        ordering = ["order", "id"]

    @property
    def qid(self):
        return f"cq:{self.pk}"


class Candidate(models.Model):
    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="candidates")
    full_name = models.CharField("Имя и фамилия", max_length=200)
    phone = models.CharField("Телефон", max_length=40)
    email = models.EmailField("Email", blank=True)
    telegram = models.CharField(max_length=100, blank=True)
    instagram = models.CharField(max_length=200, blank=True)
    no_telegram = models.BooleanField(default=False)
    no_instagram = models.BooleanField(default=False)
    language = models.CharField(max_length=5, default="ru")
    in_pool = models.BooleanField("В кадровом резерве", default=False)
    future_offers = models.BooleanField("Согласен на предложения", default=False)
    anonymized = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Кандидат"
        verbose_name_plural = "Кандидаты"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "phone"])]

    def __str__(self):
        return self.full_name


class Consent(models.Model):
    class Kind(models.TextChoices):
        PROCESSING = "processing", "Обработка данных для рассмотрения кандидатуры"
        POOL = "pool", "Включение в кадровый резерв"
        OFFERS = "offers", "Предложения о будущих вакансиях"
        REFERENCES = "references", "Проверка рекомендаций и сертификатов"
        RESEARCH = "research", "Обезличенные результаты для улучшения методики"

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="consents")
    campaign = models.ForeignKey(Campaign, on_delete=models.SET_NULL, null=True, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    accepted = models.BooleanField(default=True)
    text_version = models.CharField(max_length=20)
    language = models.CharField(max_length=5)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Согласие"
        verbose_name_plural = "Согласия"


class Application(models.Model):
    """Участие кандидата в кампании: ответы, резюме, баллы, решения."""

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "Проходит"
        SUBMITTED = "submitted", "Завершил"

    class Pipeline(models.TextChoices):
        NEW = "new", "Новый"
        REVIEW = "review", "На рассмотрении"
        SHORTLIST = "shortlist", "Шорт-лист"
        INTERVIEW = "interview", "Интервью"
        OFFER = "offer", "Оффер"
        HIRED = "hired", "Нанят"
        REJECTED = "rejected", "Отказ"
        WITHDRAWN = "withdrawn", "Отозвал"

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="applications")
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS)
    pipeline = models.CharField(max_length=20, choices=Pipeline.choices, default=Pipeline.NEW)
    campaign_version = models.PositiveIntegerField(default=1)
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    cv_file = models.FileField(upload_to="cv/%Y/%m/", null=True, blank=True)
    cv_filename = models.CharField(max_length=255, blank=True)
    cv_text = models.TextField(blank=True)
    cv_data = models.JSONField(default=dict, blank=True)  # структура от ИИ
    cv_checks = models.JSONField(default=list, blank=True)  # противоречия/проверки
    employment_checks = models.JSONField(default=dict, blank=True)  # ручные отметки рекрутера по местам работы

    profile = models.JSONField(default=dict, blank=True)  # Big Five рабочий профиль
    results = models.JSONField(default=dict, blank=True)  # результаты компонентов
    role_scores = models.JSONField(default=dict, blank=True)  # {role_id: {...}}
    integrity = models.JSONField(default=dict, blank=True)
    ai_insights = models.JSONField(default=dict, blank=True)
    recommended_role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    scoring_version = models.CharField(max_length=20, blank=True)
    scored_at = models.DateTimeField(null=True, blank=True)
    ai_status = models.CharField(max_length=20, default="none")  # none|pending|done|failed|disabled
    ai_attempts = models.PositiveSmallIntegerField(default=0)
    # кредиты: none → queued (ждёт лимита) | reserved → charged; released — анализ не удался, повторим; free — отчёт по баллам без списания;
    # legacy — анкета из старой модели пакетов
    credit_state = models.CharField(max_length=10, default="none", db_index=True)
    credit_grant = models.ForeignKey("billing.CreditGrant", on_delete=models.SET_NULL, null=True, blank=True, related_name="applications")
    charged_at = models.DateTimeField(null=True, blank=True)  # сколько раз ИИ-анализ не удался (повторяем автоматически)

    class Meta:
        verbose_name = "Отклик / прохождение"
        verbose_name_plural = "Отклики / прохождения"
        ordering = ["-started_at"]
        unique_together = [("candidate", "campaign")]

    def __str__(self):
        return f"{self.candidate} → {self.campaign}"


class AssessmentSession(models.Model):
    """Попытка прохождения. В Strict-режиме при выходе попытка аннулируется и создаётся новая."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Идёт"
        SUBMITTED = "submitted", "Отправлена"
        ANNULLED = "annulled", "Аннулирована"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="sessions")
    token = models.CharField(max_length=64, unique=True, default=_token)
    attempt = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    seed = models.PositiveIntegerField(default=0)
    plan = models.JSONField(default=list)  # упорядоченный список id вопросов
    index = models.PositiveIntegerField(default=0)
    cv_step_done = models.BooleanField(default=False)
    started_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(null=True, blank=True)
    annul_reason = models.CharField(max_length=60, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    retry_allowed = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Попытка"
        verbose_name_plural = "Попытки"
        ordering = ["-started_at"]


class Response(models.Model):
    session = models.ForeignKey(AssessmentSession, on_delete=models.CASCADE, related_name="responses")
    qid = models.CharField(max_length=40)
    value = models.JSONField()
    time_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    ai_score = models.JSONField(default=dict, blank=True)  # для открытых ответов
    manual_score = models.FloatField(null=True, blank=True)  # оценка рекрутера 1..5 для открытых

    class Meta:
        unique_together = [("session", "qid")]
        ordering = ["created_at"]


class IntegrityEvent(models.Model):
    session = models.ForeignKey(AssessmentSession, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=30)
    qid = models.CharField(max_length=40, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class HumanDecision(models.Model):
    class Decision(models.TextChoices):
        ADVANCE = "advance", "Продвинуть"
        SHORTLIST = "shortlist", "В шорт-лист"
        INTERVIEW = "interview", "Пригласить на интервью"
        OFFER = "offer", "Оффер"
        HIRE = "hire", "Нанять"
        REJECT = "reject", "Отказ"
        OVERRIDE = "override", "Не согласен с рекомендацией"
        ASSIGN_ROLE = "assign_role", "Назначить роль"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="decisions")
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True)
    decision = models.CharField(max_length=20, choices=Decision.choices)
    reason = models.TextField(blank=True)
    ai_snapshot = models.JSONField(default=dict, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Comment(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class DataRequest(models.Model):
    class Kind(models.TextChoices):
        REVIEW = "review", "Человеческий пересмотр"
        DELETION = "deletion", "Удаление данных"
        CORRECTION = "correction", "Исправление данных"

    class Status(models.TextChoices):
        OPEN = "open", "Открыт"
        DONE = "done", "Выполнен"
        DECLINED = "declined", "Отклонён"

    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE, related_name="data_requests")
    application = models.ForeignKey(Application, on_delete=models.SET_NULL, null=True, blank=True, related_name="data_requests")
    candidate_name = models.CharField(max_length=200)
    contact = models.CharField(max_length=200, blank=True)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    response = models.TextField(blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Запрос кандидата"
        verbose_name_plural = "Запросы кандидатов"
        ordering = ["-created_at"]


class ExportJob(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="exports")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    file = models.FileField(upload_to="exports/%Y/%m/")
    token = models.CharField(max_length=64, unique=True, default=_token)
    expires_at = models.DateTimeField()
    sent_to = models.CharField(max_length=500, blank=True)
    downloads = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Выгрузка"
        verbose_name_plural = "Выгрузки XLSX"
        ordering = ["-created_at"]

    @property
    def is_valid(self):
        return self.expires_at > timezone.now()


class TeamRun(models.Model):
    """Сохранённый расчёт вариантов команды (для истории и выгрузки)."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="team_runs")
    variants = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


def new_uuid():
    return uuid.uuid4().hex
