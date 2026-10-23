from django.db import models


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Новая"
        CONTACTED = "contacted", "Связались"
        CONVERTED = "converted", "Стал клиентом"
        REJECTED = "rejected", "Отказ"

    name = models.CharField("Имя", max_length=200)
    company = models.CharField("Компания", max_length=200)
    email = models.EmailField("Email")
    team_size = models.CharField("Объём найма", max_length=40, blank=True)
    language = models.CharField("Язык", max_length=5, default="ru")
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    notes = models.TextField("Заметки", blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Заявка с сайта"
        verbose_name_plural = "Заявки с сайта"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.company} — {self.name}"
