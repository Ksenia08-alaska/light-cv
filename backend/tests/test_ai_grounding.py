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
