"""ИИ не должен выдумывать: всё, что он вернул, проверяется по исходным данным."""
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.ai import service

CV = """Иван Петров
Менеджер по продажам, ООО «Ромашка», 2019 — 2024
Навыки: CRM, переговоры, Excel
Образование: БГЭУ, экономист, 2018
Языки: английский B2"""


class GroundingTest(SimpleTestCase):
    def test_cv_keeps_only_facts_from_text(self):
        fake = {
            "full_name": "Иван Петров",
            "total_years": 250,
            "skills": ["CRM", "переговоры", "Python", "Kubernetes"],
            "positions": [{"title": "Менеджер по продажам", "company": "ООО «Ромашка»"}, {"title": "CTO", "company": "Google"}],
            "education": [{"institution": "БГЭУ", "degree": "экономист"}, {"institution": "MIT", "degree": "PhD"}],
            "languages": ["английский B2", "китайский"],
        }
        with patch.object(service, "chat_json", return_value=fake):
            d = service.parse_cv(CV)
        self.assertEqual(d["skills"], ["CRM", "переговоры"])
        self.assertEqual([p["company"] for p in d["positions"]], ["ООО «Ромашка»"])
        self.assertEqual([e["institution"] for e in d["education"]], ["БГЭУ"])
        self.assertEqual(d["languages"], ["английский B2"])
        self.assertIsNone(d["total_years"])

    def test_open_answer_needs_quote(self):
        answer = "Сначала выясню, что именно не устроило клиента, затем предложу варианты решения и зафиксирую договорённости письмом."
        with patch.object(service, "chat_json", return_value={"score": 5, "evidence": ["клиент всегда прав"], "rationale": "ok"}):
            r = service.score_open_answer("Q", "rubric", answer)
        self.assertEqual(r["evidence"], [])
        self.assertLessEqual(r["score"], 3)
        with patch.object(service, "chat_json", return_value={"score": 5, "evidence": ["предложу варианты решения"], "rationale": "ok"}):
            r = service.score_open_answer("Q", "rubric", answer)
        self.assertEqual(r["score"], 5)

    def test_criteria_weights_and_discrimination(self):
        fake = {"required_skills": ["CRM", "мужчина до 35 лет"], "nice_skills": [], "profile_targets": {"social": "high", "x": "high"},
                "criteria": [{"name": "Продажи", "weight": 30}, {"name": "Возраст до 30 лет", "weight": 40}, {"name": "CRM", "weight": 30}]}
        with patch.object(service, "is_configured", return_value=True), patch.object(service, "chat_json", return_value=fake):
            d = service.suggest_criteria("Менеджер", "продажи", "")
        self.assertEqual(d["required_skills"], ["CRM"])
        self.assertEqual([c["name"] for c in d["criteria"]], ["Продажи", "CRM"])
        self.assertEqual(sum(c["weight"] for c in d["criteria"]), 100)
        self.assertEqual(d["profile_targets"], {"social": "high"})


class ExplainCheckTest(SimpleTestCase):
    FACTS = {"language": "ru", "roles": [{"role": "Аналитик данных", "fit": 86, "components": {"cognitive": {"score": 75}}}],
             "results": {"cognitive": 75, "sjt": 80}, "cv": {"total_years": 4}}

    def good(self):
        return {
            "summary": "Кандидат подходит на роль «Аналитик данных» с результатом 86 из 100: сильная логика (75) и рабочие ситуации (80). Риск — нет подтверждённого опыта с BI.",
            "strengths": [{"text": "Логика 75 из 100 — выше большинства кандидатов кампании", "sources": ["cognitive"]},
                          {"text": "Рабочие ситуации 80: выбирает взвешенные решения", "sources": ["interview"]},
                          {"text": "Выдуманный факт: 97 баллов за тест", "sources": ["cognitive"]},
                          {"text": "Без источника, но длинный текст про опыт", "sources": []}],
            "limitations": [{"text": "Опыт 4 года, но без BI-инструментов", "sources": ["cv"]}],
            "role_fit": [{"role": "Несуществующая роль", "text": "Подходит отлично и вообще", "sources": ["experience"]}],
            "interview_questions": [{"text": "Расскажите о проекте, где вы строили отчёты для руководства", "sources": ["skills"]},
                                    {"text": "Как бы вы проверили качество данных перед анализом?", "sources": ["cognitive"]}],
        }

    def test_drops_invented_numbers_and_unsourced_points(self):
        with patch.object(service, "_facts", return_value=self.FACTS), patch.object(service, "chat_json", return_value=self.good()):
            d = service.explain(object(), "ru")
        self.assertEqual(d["source"], "ai")
        self.assertEqual(len(d["strengths"]), 2)  # «97 баллов» и пункт без источника отброшены
        self.assertEqual(d["role_fit"], [])  # роли, которой нет в данных, не бывает

    def test_retries_then_fails_on_generic_answer(self):
        bad = {"summary": "Хороший кандидат.", "strengths": [], "limitations": [], "interview_questions": []}
        calls = []

        def fake(system, user, schema, **kw):
            calls.append(user)
            return bad

        with patch.object(service, "_facts", return_value=self.FACTS), patch.object(service, "chat_json", side_effect=fake):
            with self.assertRaises(service.AIError):
                service.explain(object(), "ru")
        self.assertEqual(len(calls), 2)
        self.assertIn("не прошёл проверку", calls[1])

    def test_second_attempt_succeeds(self):
        bad = {"summary": "Хороший кандидат.", "strengths": [], "limitations": [], "interview_questions": []}
        with patch.object(service, "_facts", return_value=self.FACTS), patch.object(service, "chat_json", side_effect=[bad, self.good()]):
            d = service.explain(object(), "ru")
        self.assertTrue(d["summary"].startswith("Кандидат подходит"))
