# backend — API Light CV

Django 5.2 + DRF + Celery. Запуск и деплой — см. README.md в корне проекта.

Структура:
- apps/accounts — пользователи, организации, тарифы, приглашения, права
- apps/recruiting — кампании, роли, анкета кандидата, расчёт баллов, Team Builder, XLSX
  - bank/v1.py — банк вопросов (версионируется)
  - services/scoring.py — детерминированный расчёт Role Fit
- apps/ai — OpenRouter: разбор резюме, оценка открытых ответов, объяснения
- apps/audit — неизменяемый журнал
- apps/leads — заявки с сайта

Тесты: `python manage.py test tests`
