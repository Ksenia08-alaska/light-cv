import json
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.ai import service
from apps.ai.client import AIError


class FakeResp:
    def __init__(self, content, status=200):
        self.status_code = status
        self._content = content
        self.text = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


@override_settings(OPENROUTER_API_KEY="test-key")
class AITest(SimpleTestCase):
    def test_open_answer_filters_fake_quotes(self):
        content = json.dumps({"score": 4, "evidence": ["сократил время на 30%", "цитата которой нет"], "rationale": "ok"})
        with mock.patch("httpx.Client.post", return_value=FakeResp("```json\n" + content + "\n```")) as post:
            out = service.score_open_answer("Q", "rubric", "Я сократил время на 30% за квартал")
        self.assertEqual(out["score"], 4)
        self.assertEqual(out["evidence"], ["сократил время на 30%"])
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["response_format"], {"type": "json_object"})

    def test_bad_json_raises(self):
        with mock.patch("httpx.Client.post", return_value=FakeResp("not json")):
            with self.assertRaises(AIError):
                service.score_open_answer("Q", "r", "a")

    def test_suggest_criteria_merges_flags(self):
        content = json.dumps({"required_skills": ["SQL"], "nice_skills": [], "criteria": [{"name": "SQL", "weight": 100}],
                              "profile_targets": {"organization": "high", "bogus": "x"}, "flagged": []})
        with mock.patch("httpx.Client.post", return_value=FakeResp(content)):
            out = service.suggest_criteria("Аналитик", "", "мужчина до 35 лет")
        self.assertEqual(out["profile_targets"], {"organization": "high"})
        self.assertTrue(out["flagged"])
