"""Индонезийский язык: банк вопросов, анкета кандидата, Пульс, адаптация, письма."""

from django.core import mail
from django.test import TestCase
from rest_framework.test import APIClient

from apps.health import adaptation, playbook, questions
from apps.recruiting.bank import v1 as bank
from apps.recruiting.models import Campaign
from apps.recruiting.services import catalog, insights
from apps.recruiting.services.mail import render

from . import test_flow


class BankIndonesianTest(TestCase):
    def test_every_bank_item_translated(self):
        for qid in catalog.BANK_QIDS:
            en, id_ = catalog._bank_item(qid, "en"), catalog._bank_item(qid, "id")
            self.assertNotEqual(en["text"], id_["text"], qid)
            self.assertEqual(len(en["options"]), len(id_["options"]), qid)
            # баллы и правильные ответы не меняются от языка
            self.assertEqual([o["score"] for o in en["options"]], [o["score"] for o in id_["options"]], qid)
        self.assertEqual(len(bank.LIKERT["id"]), 5)
        self.assertTrue(all("id" in t for t in bank.TRAITS.values()))

    def test_pulse_adaptation_playbook_translated(self):
        s = questions.survey("C", "id")
        self.assertEqual(s["scale"][0], "Sangat tidak setuju")
        self.assertTrue(all(i["text"] for i in s["core"] + s["block"]["items"]))
        self.assertNotIn("Over the last", s["core"][0]["text"])
        for day in adaptation.DAYS:
            f = adaptation.form(day, "id")
            self.assertTrue(f["title"] and f["open"])
            self.assertEqual({i["code"] for i in f["items"]}, set(adaptation.ITEM_ID) & {i["code"] for i in f["items"]})
        m = playbook._measure("W1", "id")
        self.assertIn("beban kerja", m["title"].lower())
        self.assertEqual(insights.trait_labels("id")["organization"], "Keteraturan")

    def test_email_footer(self):
        text, html = render("Judul", ["Baris"], lang="id")
        self.assertIn("email otomatis", text)


class CandidateIndonesianTest(test_flow.FullFlowTest):
    # тесты базового класса уже запускаются в test_flow
    test_end_to_end = test_trial_limits_and_close = test_strict_mode_annuls_attempt = test_roles_and_permissions = None
    test_password_reset_and_suspend = test_criteria_guard_and_leads = test_pool_campaign = test_demo = None
    test_demo_blocked_on_production_and_removed = None

    def test_candidate_takes_ru_campaign_in_indonesian(self):
        self.signup()
        c = self.make_campaign(kind="single")
        self.publish(c)
        camp = Campaign.objects.get(pk=c["id"])
        items = catalog.item_map(camp)
        cand = APIClient()
        r = cand.post(f"/api/public/c/{camp.public_token}/start", {"language": "id", "full_name": "Budi Santoso", "phone": "+6281234567890",
                                                                  "email": "budi@cand.test", "no_telegram": True, "consent_processing": True},
                      format="json")
        self.assertEqual(r.status_code, 201, r.content)
        st = r.json()
        cand.credentials(HTTP_X_CANDIDATE_TOKEN=st["token"])
        seen_bank = 0
        while "question" in st:
            q = st["question"]
            if q["type"] == "cv":
                r = cand.post("/api/public/session/cv", {"skip": True}, format="json")
            else:
                if q["qid"].split(":")[0] in ("bf", "cg", "sj", "mv", "op") and not items[q["qid"]].get("edited"):
                    self.assertEqual(q["text"], catalog._bank_item(q["qid"], "id")["text"])
                    seen_bank += 1
                if q["type"] == "likert":
                    self.assertEqual(q["options"][0]["label"], bank.LIKERT["id"][0])
                    v = 4
                elif q["type"] == "choice":
                    v = q["options"][0]["value"]
                else:
                    v = "Saya mengambil langkah konkret dan mendapatkan hasil yang terukur."
                r = cand.post("/api/public/session/answer", {"qid": q["qid"], "value": v, "time_ms": 4000}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            st = r.json()
        self.assertGreater(seen_bank, 5)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(cand.post("/api/public/session/submit").status_code, 200)
        to_cand = [m for m in mail.outbox if "budi@cand.test" in m.to]
        self.assertTrue(to_cand)
        self.assertIn("Terima kasih", to_cand[0].body)
        self.assertIn("melalui Light CV", to_cand[0].from_email)
