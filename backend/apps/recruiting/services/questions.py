"""Сборка плана прохождения и выдача вопросов кандидату (без ключей ответов)."""

import random

from apps.recruiting.bank import v1 as bank
from apps.recruiting.models import Campaign

from apps.recruiting.services import catalog

SECTIONS = {
    "mv": "motivation",
    "cv": "cv",
    "bf": "profile",
    "cg": "cognitive",
    "sj": "sjt",
    "cq": "work",
    "op": "open",
}


def _sample(rnd: random.Random, pool: list[dict], n: int) -> list[str]:
    """Свои вопросы работодателя идут всегда, вопросы банка добирают до n случайно."""
    own = [i["qid"] for i in pool if i["source"] == "custom"]
    bank_q = [i["qid"] for i in pool if i["source"] == "bank"]
    k = max(0, min(len(bank_q), n - len(own)))
    picked = own + rnd.sample(bank_q, k)
    rnd.shuffle(picked)
    return picked


def build_plan(campaign: Campaign, seed: int) -> list[str]:
    rnd = random.Random(seed)
    vis = [i for i in catalog.items(campaign) if not i["hidden"]]
    by = {c: [i for i in vis if i["category"] == c] for c in catalog.CATEGORIES}
    plan: list[str] = []

    plan += [i["qid"] for i in by["motivation"]]
    plan.append("cv:upload")
    if campaign.include_profile:
        bf = [i["qid"] for i in by["profile"]]
        rnd.shuffle(bf)
        plan += bf
    if campaign.include_cognitive:
        plan += _sample(rnd, by["cognitive"], bank.COGNITIVE_PER_ATTEMPT)
    plan += _sample(rnd, by["sjt"], bank.SJT_PER_ATTEMPT)
    plan += [i["qid"] for i in by["work"] if i["type"] == "choice"]
    plan += [i["qid"] for i in by["work"] if i["type"] == "open"]
    if campaign.include_open:
        plan += [i["qid"] for i in by["open"]]
    return plan


def _shuffled_options(labels: list[str], seed: int, qid: str, shuffle: bool = True):
    idx = list(range(len(labels)))
    if shuffle:
        random.Random(f"{seed}:{qid}").shuffle(idx)
    return [{"value": i, "label": labels[i]} for i in idx]


def section_of(qid: str, items: dict | None = None) -> str:
    if items and qid in items:
        return items[qid]["category"]
    return SECTIONS.get(qid.split(":")[0], "other")


def question_payload(qid: str, lang: str, campaign: Campaign, seed: int, items: dict | None = None) -> dict:
    """Вопрос для экрана кандидата. Баллы и верные ответы не передаются."""
    lang = lang if lang in ("ru", "en", "id") else "ru"
    if qid.startswith("cv:"):
        return {"qid": qid, "section": "cv", "type": "cv", "required": campaign.require_cv}
    items = items if items is not None else catalog.item_map(campaign, campaign.language)
    it = items.get(qid)
    if it is None:
        raise KeyError(qid)
    same = lang == (campaign.language or "ru")
    # для вопросов банка показываем перевод на языке кандидата; своя формулировка (text_alt = None) — как есть
    alt = None if same or it.get("source") != "bank" else catalog.bank_text(qid, lang)

    payload = {"qid": qid, "section": it["category"], "text": alt["text"] if alt and it.get("text_alt") else it["text"]}
    if it["role"]:
        role = next((r for r in campaign.roles.all() if r.pk == it["role"]), None)
        payload["role"] = role.title if role else None
    if it["type"] == "likert":
        payload.update(type="likert", options=[{"value": i + 1, "label": lbl} for i, lbl in enumerate(bank.LIKERT[lang])])
    elif it["type"] == "choice":
        labels = [alt["options"][i] if alt and o.get("text_alt") and i < len(alt["options"]) else o["text"] for i, o in enumerate(it["options"])]
        payload.update(type="choice", options=_shuffled_options(labels, seed, qid, it["category"] != "motivation"))
    else:
        payload.update(type="open", max_length=4000)
    return payload


def validate_answer(payload: dict, value):
    """Проверка формата ответа. Возвращает нормализованное значение или бросает ValueError."""
    t = payload["type"]
    if t == "likert":
        v = int(value)
        if not 1 <= v <= 5:
            raise ValueError("bad likert")
        return v
    if t == "choice":
        v = int(value)
        if v not in {o["value"] for o in payload["options"]}:
            raise ValueError("bad option")
        return v
    if t == "open":
        s = str(value or "").strip()
        if not s:
            raise ValueError("empty")
        return s[: payload.get("max_length", 4000)]
    raise ValueError("unsupported")
