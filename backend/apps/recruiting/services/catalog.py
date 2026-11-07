"""
Каталог вопросов кампании.

Кампания получает общий банк вопросов (bank/v1.py) и может его настраивать по категориям:
* скрыть вопрос банка (он не попадёт к новым кандидатам);
* изменить вопрос банка — правка хранится в Campaign.bank_overrides и действует только в этой кампании;
* добавить свой вопрос в любую категорию (CustomQuestion с component = категория).

Всё, что касается вопроса (текст, варианты, баллы, шкала профиля), берётся отсюда —
и при выдаче кандидату, и при подсчёте баллов, и в карточке кандидата.
"""

from __future__ import annotations

from apps.recruiting.bank import v1 as bank

CATEGORIES = ["motivation", "profile", "cognitive", "sjt", "work", "open"]
PREFIX_CATEGORY = {"mv": "motivation", "bf": "profile", "cg": "cognitive", "sj": "sjt", "op": "open"}
CATEGORY_TYPES = {
    "motivation": ["choice"],
    "profile": ["likert"],
    "cognitive": ["choice"],
    "sjt": ["choice"],
    "work": ["choice", "open"],
    "open": ["open"],
}
# CustomQuestion.component → категория
COMPONENT_CATEGORY = {"work_sample": "work", "motivation": "motivation", "profile": "profile", "cognitive": "cognitive", "sjt": "sjt", "open": "open"}
CATEGORY_COMPONENT = {v: k for k, v in COMPONENT_CATEGORY.items()}
TRAIT_CODE = {v["key"]: k for k, v in bank.TRAITS.items()}  # organization -> C
CODE_TRAIT = {k: v["key"] for k, v in bank.TRAITS.items()}
EDITABLE = ("text", "options", "rubric", "trait", "reverse")


def _bank_item(qid: str, lang: str) -> dict:
    """Вопрос банка на языке lang. Для индонезийского — тексты из bank/v1_id.py, при отсутствии перевода — английские."""
    if lang == "id":
        return _bank_item_id(qid)
    li = 1 if lang == "en" else 0
    prefix, key = qid.split(":", 1)
    base = {"qid": qid, "category": PREFIX_CATEGORY[prefix], "source": "bank", "role": None, "rubric": "", "trait": None, "reverse": False, "tag": None}
    if prefix == "mv":
        q = bank.MV_INDEX[key]
        return {**base, "type": "choice", "text": q[1 + li], "text_alt": q[2 - li], "options": [{"text": o[li], "text_alt": o[1 - li], "score": o[2]} for o in q[3]]}
    if prefix == "bf":
        q = bank.BF_INDEX[key]
        return {**base, "type": "likert", "text": q[3 + li], "text_alt": q[4 - li], "options": [], "trait": CODE_TRAIT[q[1]], "reverse": q[2]}
    if prefix == "cg":
        q = bank.COG_INDEX[key]
        opts = [{"text": q[4 + li][i], "text_alt": q[5 - li][i], "score": 3 if i == q[6] else 0} for i in range(len(q[4]))]
        return {**base, "type": "choice", "text": q[2 + li], "text_alt": q[3 - li], "options": opts, "tag": q[1]}
    if prefix == "sj":
        q = bank.SJT_INDEX[key]
        return {**base, "type": "choice", "text": q[2 + li], "text_alt": q[3 - li], "options": [{"text": o[li], "text_alt": o[1 - li], "score": o[2]} for o in q[4]], "tag": q[1]}
    if prefix == "op":
        q = bank.OPEN_INDEX[key]
        return {**base, "type": "open", "text": q[1 + li], "text_alt": q[2 - li], "options": [], "rubric": q[3]}
    raise KeyError(qid)


def _bank_item_id(qid: str) -> dict:
    item = _bank_item(qid, "en")
    prefix, key = qid.split(":", 1)
    src = {"mv": bank.ID.MOTIVATION, "bf": bank.ID.BIGFIVE, "cg": bank.ID.COGNITIVE, "sj": bank.ID.SJT, "op": bank.ID.OPEN}[prefix]
    tr = src.get(key)
    if tr is None:
        return item
    text, opts = (tr, None) if isinstance(tr, str) else tr
    out = {**item, "text": text, "text_alt": item["text"]}
    if opts and len(opts) == len(item["options"]):
        out["options"] = [{**o, "text": opts[i], "text_alt": o["text"]} for i, o in enumerate(item["options"])]
    return out


def bank_text(qid: str, lang: str) -> dict | None:
    """Текст вопроса банка и вариантов на нужном языке (для кандидата, чей язык отличается от языка кампании)."""
    try:
        it = _bank_item(qid, lang)
    except (KeyError, ValueError):
        return None
    return {"text": it["text"], "options": [o["text"] for o in it["options"]]}


BANK_QIDS = (
    [f"mv:{q[0]}" for q in bank.MOTIVATION]
    + [f"bf:{q[0]}" for q in bank.BIGFIVE]
    + [f"cg:{q[0]}" for q in bank.COGNITIVE]
    + [f"sj:{q[0]}" for q in bank.SJT]
    + [f"op:{q[0]}" for q in bank.OPEN]
)


def apply_override(item: dict, ov: dict | None) -> dict:
    if not ov:
        return {**item, "hidden": False, "edited": False}
    out = dict(item)
    edited = False
    for k in EDITABLE:
        if k in ov:
            out[k] = ov[k]
            edited = True
    if "text" in ov:
        out["text_alt"] = None  # своя формулировка показывается на любом языке
    if "options" in ov:
        out["options"] = [{"text": o["text"], "text_alt": None, "score": o["score"]} for o in ov["options"]]
    out["hidden"] = bool(ov.get("hidden"))
    out["edited"] = edited
    return out


def custom_item(cq) -> dict:
    category = COMPONENT_CATEGORY.get(cq.component, "work")
    kind = cq.kind if cq.kind in ("choice", "open", "likert") else "choice"
    return {
        "qid": f"cq:{cq.pk}",
        "id": cq.pk,
        "category": category,
        "source": "custom",
        "type": kind,
        "text": cq.text,
        "text_alt": None,
        "options": [{"text": o.get("text", ""), "text_alt": None, "score": int(o.get("score", 0))} for o in (cq.options or [])],
        "rubric": cq.rubric,
        "trait": cq.trait or None,
        "reverse": cq.reverse,
        "role": cq.role_id,
        "tag": "custom",
        "hidden": cq.hidden,
        "edited": False,
    }


def items(campaign, lang: str | None = None, customs=None) -> list[dict]:
    """Все вопросы кампании (включая скрытые) в порядке категорий."""
    lang = lang or campaign.language or "ru"
    overrides = campaign.bank_overrides or {}
    customs = list(campaign.questions.all()) if customs is None else customs
    out = [apply_override(_bank_item(q, lang), overrides.get(q)) for q in BANK_QIDS]
    out += [custom_item(cq) for cq in customs]
    order = {c: i for i, c in enumerate(CATEGORIES)}
    return sorted(out, key=lambda x: order[x["category"]])  # sorted стабилен — порядок внутри категории сохраняется


def item_map(campaign, lang: str | None = None) -> dict[str, dict]:
    return {i["qid"]: i for i in items(campaign, lang)}


def default_items(lang: str) -> list[dict]:
    return [apply_override(_bank_item(q, lang), None) for q in BANK_QIDS]


def category_enabled(campaign, category: str) -> bool:
    return {
        "profile": campaign.include_profile,
        "cognitive": campaign.include_cognitive,
        "open": campaign.include_open,
    }.get(category, True)


def option_score(item: dict, value) -> tuple[float, float] | None:
    """(балл выбранного варианта, максимальный балл) или None, если вариант не найден."""
    opts = item.get("options") or []
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    if not 0 <= v < len(opts):
        return None
    mx = max([float(o.get("score", 0)) for o in opts] or [0])
    return float(opts[v].get("score", 0)), mx


# ---------------- проверка данных от работодателя ----------------

class ItemError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def clean(category: str, data: dict, base: dict | None = None) -> dict:
    """Нормализует поля вопроса. base — текущее состояние (для частичного обновления)."""
    if category not in CATEGORIES:
        raise ItemError("category", "Неизвестная категория")
    base = base or {}
    qtype = data.get("type") or base.get("type") or CATEGORY_TYPES[category][0]
    if qtype not in CATEGORY_TYPES[category]:
        raise ItemError("type", "Этот тип вопроса недоступен в категории")
    out: dict = {"type": qtype}

    text = str(data.get("text", base.get("text", "")) or "").strip()
    if len(text) < 3:
        raise ItemError("text", "Введите текст вопроса")
    out["text"] = text[:1500]

    if qtype == "choice":
        raw = data.get("options", base.get("options")) or []
        opts = []
        for o in raw:
            if isinstance(o, dict) and str(o.get("text", "")).strip():
                try:
                    score = int(o.get("score") or 0)
                except (TypeError, ValueError):
                    score = 0
                opts.append({"text": str(o["text"]).strip()[:300], "score": max(0, min(3, score))})
        if len(opts) < 2:
            raise ItemError("options", "Нужно минимум 2 варианта ответа")
        if len(opts) > 6:
            raise ItemError("options", "Не больше 6 вариантов ответа")
        if category == "cognitive":
            right = [o for o in opts if o["score"] > 0]
            if len(right) != 1:
                raise ItemError("options", "Отметьте один правильный ответ")
            for o in opts:
                o["score"] = 3 if o["score"] > 0 else 0
        elif not any(o["score"] > 0 for o in opts):
            raise ItemError("options", "Хотя бы один вариант должен давать баллы")
        out["options"] = opts
    else:
        out["options"] = []

    if qtype == "likert":
        trait = data.get("trait", base.get("trait"))
        if trait not in TRAIT_CODE:
            raise ItemError("trait", "Выберите качество, которое измеряет утверждение")
        out["trait"] = trait
        out["reverse"] = bool(data.get("reverse", base.get("reverse", False)))
    if qtype == "open":
        out["rubric"] = str(data.get("rubric", base.get("rubric", "")) or "").strip()[:1500]
    return out


def override_from(item: dict, cleaned: dict) -> dict:
    """Сохраняем в override только то, что отличается от оригинала банка."""
    ov = {}
    if cleaned["text"] != item["text"]:
        ov["text"] = cleaned["text"]
    if item["type"] == "choice":
        orig = [{"text": o["text"], "score": o["score"]} for o in item["options"]]
        if cleaned["options"] != orig:
            ov["options"] = cleaned["options"]
    if item["type"] == "likert":
        if cleaned["trait"] != item["trait"]:
            ov["trait"] = cleaned["trait"]
        if cleaned["reverse"] != item["reverse"]:
            ov["reverse"] = cleaned["reverse"]
    if item["type"] == "open" and cleaned.get("rubric", "") != item["rubric"]:
        ov["rubric"] = cleaned["rubric"]
    return ov


def warnings(campaign, all_items: list[dict] | None = None) -> list[dict]:
    """Предупреждения, которые помогают не сломать оценку."""
    all_items = all_items if all_items is not None else items(campaign)
    vis = [i for i in all_items if not i["hidden"]]
    out = []
    by = {c: [i for i in vis if i["category"] == c] for c in CATEGORIES}
    if campaign.include_profile:
        weak = []
        for key in TRAIT_CODE:
            if len([i for i in by["profile"] if i["trait"] == key]) < 3:
                weak.append(key)
        if weak:
            out.append({"category": "profile", "code": "profile_traits", "traits": weak})
    if campaign.include_cognitive and len(by["cognitive"]) < 4:
        out.append({"category": "cognitive", "code": "too_few", "min": 4})
    if len(by["sjt"]) < 3:
        out.append({"category": "sjt", "code": "too_few", "min": 3})
    return out
