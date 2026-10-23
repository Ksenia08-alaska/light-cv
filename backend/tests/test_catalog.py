from rest_framework.test import APIClient

from apps.recruiting.models import Application, Campaign
from apps.recruiting.services import catalog

from .test_flow import FullFlowTest


class CatalogTest(FullFlowTest):
    # тесты базового класса уже запускаются в test_flow
    test_end_to_end = None
    test_trial_limits_and_close = None
    test_strict_mode_annuls_attempt = None
    test_roles_and_permissions = None
    test_password_reset_and_suspend = None
    test_criteria_guard_and_leads = None
    test_pool_campaign = None
    test_demo = None

    def cat(self, c):
        r = self.api.get(f"/api/campaigns/{c['id']}/catalog")
        self.assertEqual(r.status_code, 200, r.content)
        return {k["key"]: k for k in r.json()["categories"]}, r.json()

    def run_by_catalog(self, campaign_id, phone, good=True):
        c = Campaign.objects.get(pk=campaign_id)
        items = catalog.item_map(c)
        cand = APIClient()
        r = cand.post(f"/api/public/c/{c.public_token}/start", {"language": "ru", "full_name": "Кандидат " + phone[-2:], "phone": phone,
                                                               "no_telegram": True, "consent_processing": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        st = r.json()
        cand.credentials(HTTP_X_CANDIDATE_TOKEN=st["token"])
        seen = []
        while "question" in st:
            q = st["question"]
            seen.append(q)
            if q["type"] == "cv":
                r = cand.post("/api/public/session/cv", {"skip": True}, format="json")
            else:
                if q["type"] == "likert":
                    v = 4
                elif q["type"] == "choice":
                    scores = [o["score"] for o in items[q["qid"]]["options"]]
                    v = scores.index(max(scores) if good else min(scores))
                else:
                    v = "Сделал(а) конкретные шаги и получил(а) измеримый результат."
                r = cand.post("/api/public/session/answer", {"qid": q["qid"], "value": v, "time_ms": 4000}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            st = r.json()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(cand.post("/api/public/session/submit").status_code, 200)
        return seen

    def test_edit_hide_add_by_category(self):
        self.signup()
        c = self.make_campaign(kind="single")
        cats, data = self.cat(c)
        self.assertEqual(len(cats["profile"]["items"]), 20)
        self.assertEqual(len(cats["sjt"]["items"]), 8)
        self.assertEqual(len(cats["work"]["items"]), 2)  # два задания из make_campaign

        # скрыть вопрос банка
        r = self.api.delete(f"/api/campaigns/{c['id']}/catalog/sj:sj1")
        self.assertEqual(r.status_code, 200, r.content)
        # изменить вопрос банка: новая формулировка и варианты
        r = self.api.patch(f"/api/campaigns/{c['id']}/catalog/sj:sj2", {"text": "Клиент просит скидку. Что сделаете?", "options": [
            {"text": "Сразу дам скидку", "score": 0}, {"text": "Уточню потребность и покажу ценность", "score": 3}]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        # своя логическая задача: ровно один правильный ответ
        bad = self.api.post(f"/api/campaigns/{c['id']}/catalog", {"category": "cognitive", "text": "2+2?", "options": [
            {"text": "4", "score": 3}, {"text": "5", "score": 3}]}, format="json")
        self.assertEqual(bad.status_code, 400)
        r = self.api.post(f"/api/campaigns/{c['id']}/catalog", {"category": "cognitive", "text": "Сколько будет 12 × 3?", "options": [
            {"text": "36", "score": 3}, {"text": "32", "score": 0}, {"text": "38", "score": 0}]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        # своё утверждение для рабочего стиля
        r = self.api.post(f"/api/campaigns/{c['id']}/catalog", {"category": "profile", "text": "Я заранее планирую неделю.", "trait": "organization"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        # свой открытый вопрос
        r = self.api.post(f"/api/campaigns/{c['id']}/catalog", {"category": "open", "text": "Как вы готовитесь к переговорам?", "rubric": "структура"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        # своя ситуация
        r = self.api.post(f"/api/campaigns/{c['id']}/catalog", {"category": "sjt", "text": "Клиент не отвечает неделю. Ваши действия?", "options": [
            {"text": "Напишу ещё раз с новой пользой", "score": 3}, {"text": "Забуду про клиента", "score": 0}]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)

        cats, data = self.cat(c)
        sj1 = next(i for i in cats["sjt"]["items"] if i["qid"] == "sj:sj1")
        sj2 = next(i for i in cats["sjt"]["items"] if i["qid"] == "sj:sj2")
        self.assertTrue(sj1["hidden"])
        self.assertTrue(sj2["edited"])
        self.assertEqual(sj2["options"][1]["score"], 3)
        custom_cog = next(i for i in cats["cognitive"]["items"] if i["source"] == "custom")
        custom_sjt = next(i for i in cats["sjt"]["items"] if i["source"] == "custom")
        custom_open = next(i for i in cats["open"]["items"] if i["source"] == "custom")

        # вернуть скрытый, затем снова скрыть
        self.assertEqual(self.api.patch(f"/api/campaigns/{c['id']}/catalog/sj:sj1", {"restore": True}, format="json").status_code, 200)
        self.assertFalse(next(i for i in self.cat(c)[0]["sjt"]["items"] if i["qid"] == "sj:sj1")["hidden"])
        self.api.delete(f"/api/campaigns/{c['id']}/catalog/sj:sj1")

        self.publish(c)
        seen = self.run_by_catalog(c["id"], "+375290000001", good=True)
        qids = [q["qid"] for q in seen]
        self.assertNotIn("sj:sj1", qids)
        self.assertIn(custom_cog["qid"], qids)  # свои вопросы попадают всегда
        self.assertIn(custom_sjt["qid"], qids)
        self.assertIn(custom_open["qid"], qids)
        edited = next((q for q in seen if q["qid"] == "sj:sj2"), None)
        if edited:
            self.assertEqual(edited["text"], "Клиент просит скидку. Что сделаете?")
            self.assertEqual(len(edited["options"]), 2)
        own_q = next(q for q in seen if q["qid"] == custom_cog["qid"])
        self.assertEqual(own_q["section"], "cognitive")
        self.assertNotIn("score", str(own_q["options"]))  # кандидату баллы не уходят

        app = Application.objects.get(campaign_id=c["id"])
        self.assertEqual(app.results["cognitive"]["score"], 100.0)
        self.assertEqual(app.results["sjt"]["score"], 100.0)
        self.assertIsNotNone(app.profile["traits"]["organization"])
        d = self.api.get(f"/api/applications/{app.pk}").json()
        own = [a for a in d["answers"] if a["qid"] == custom_cog["qid"]]
        self.assertTrue(own and own[0]["correct"])

        # вопрос, на который отвечали, не удаляется, а скрывается
        r = self.api.delete(f"/api/campaigns/{c['id']}/catalog/{custom_cog['qid']}")
        self.assertEqual(r.status_code, 200)
        item = next(i for i in self.cat(c)[0]["cognitive"]["items"] if i["qid"] == custom_cog["qid"])
        self.assertTrue(item["hidden"])

    def test_sjt_minimum_and_wizard_changes(self):
        self.signup()
        r = self.api.post("/api/campaigns", {"kind": "single", "title": "Менеджер", "roles": [{"title": "Менеджер"}], "catalog_changes": {
            "overrides": {"bf:bf1": {"hidden": True}, "bf:bf6": {"hidden": True}, "mv:mv1": {"text": "Когда сможете выйти?"}},
            "custom": [{"category": "motivation", "text": "Готовы к командировкам?", "options": [{"text": "Да", "score": 3}, {"text": "Нет", "score": 0}]}],
        }}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c = r.json()
        cats, data = self.cat(c)
        self.assertTrue(next(i for i in cats["profile"]["items"] if i["qid"] == "bf:bf1")["hidden"])
        self.assertEqual(next(i for i in cats["motivation"]["items"] if i["qid"] == "mv:mv1")["text"], "Когда сможете выйти?")
        self.assertEqual(len([i for i in cats["motivation"]["items"] if i["source"] == "custom"]), 1)
        self.assertTrue(any(w["code"] == "profile_traits" for w in data["warnings"]))

        for qid in ["sj:sj1", "sj:sj2", "sj:sj3", "sj:sj4", "sj:sj5"]:
            self.assertEqual(self.api.delete(f"/api/campaigns/{c['id']}/catalog/{qid}").status_code, 200)
        r = self.api.delete(f"/api/campaigns/{c['id']}/catalog/sj:sj6")
        self.assertEqual(r.status_code, 400)

        d = self.api.get("/api/catalog/default?lang=en").json()
        self.assertEqual({k["key"] for k in d["categories"]}, set(catalog.CATEGORIES))
