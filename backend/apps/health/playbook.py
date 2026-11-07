"""
Разбор команды: что просело и какие меры принять.

Меры берутся только из библиотеки ниже (каждая — с шагами, проверкой и источником). ИИ, если он включён,
получает лишь средние показатели команды (раскрытые от порога анонимности) и выбирает меры по кодам из
этого списка; всё, что он вернул вне списка, отбрасывается. Без ИИ меры подбираются по правилам.
"""

from __future__ import annotations

import json
import logging

from django.core.cache import cache

from .questions import INDICES
from .service import history, last_measured

log = logging.getLogger(__name__)

LOW = 60  # ниже — зона внимания
DROP = 10  # падение за опрос — зона внимания
GOOD = 75  # от этого — сильная сторона

SOURCES = {
    "hse": {"name": "HSE Management Standards", "url": "https://www.hse.gov.uk/stress/standards/"},
    "copsoq": {"name": "COPSOQ III (Burr et al., 2019)", "url": "https://doi.org/10.1016/j.shaw.2019.10.002"},
    "edmondson": {"name": "Edmondson (1999)", "url": "https://doi.org/10.2307/2666999"},
    "iso": {"name": "ISO 45003:2021", "url": "https://www.iso.org/standard/64283.html"},
}

# код: (индекс, источник, заголовок ru, en, шаги ru, en, проверка ru, en)
M = [
    ("W1", "workload", "hse",
     "Разобрать нагрузку и убрать лишнее", "Review workload and cut what isn’t needed",
     ["На ближайшей встрече выписать с командой все текущие задачи и сроки", "Отметить, что можно перенести, отменить или передать", "Зафиксировать 3 главных приоритета на 2 недели и сообщить их всем"],
     ["List all current tasks and deadlines with the team at the next meeting", "Mark what can be postponed, dropped or handed over", "Fix the top 3 priorities for 2 weeks and share them with everyone"],
     "Через 2 опроса «Посильная нагрузка» выше 60 или выросла на 10+", "In 2 surveys “Sustainable workload” is above 60 or up by 10+"),
    ("W2", "workload", "iso",
     "Защитить время на восстановление", "Protect recovery time",
     ["Договориться о часах без срочных сообщений (например, после 19:00)", "Не ставить задачи с дедлайном «на вчера» без согласования", "Следить, чтобы переработки компенсировались отгулами"],
     ["Agree on hours without urgent messages (e.g. after 7 pm)", "Don’t set “due yesterday” tasks without agreement", "Make sure overtime is compensated with time off"],
     "Через 2 опроса «Энергия» и «Нагрузка» не ниже текущих", "In 2 surveys “Energy” and “Workload” are not lower than now"),
    ("E1", "energy", "iso",
     "Снизить утомление команды", "Reduce team fatigue",
     ["Спросить на встрече, что сильнее всего выматывает", "Убрать одно регулярное совещание или отчёт, без которых можно обойтись", "Проверить, все ли берут отпуск по графику"],
     ["Ask at a meeting what drains people most", "Remove one recurring meeting or report you can do without", "Check that everyone takes leave as planned"],
     "Через 2 опроса «Энергия и восстановление» выше 60", "In 2 surveys “Energy and recovery” is above 60"),
    ("C1", "clarity", "hse",
     "Прояснить задачи и ожидания", "Clarify tasks and expectations",
     ["Для каждой роли записать 3–5 главных обязанностей и критерии «хорошо сделано»", "Обсудить их один на один с каждым сотрудником", "Закрепить, кто принимает решение по спорным задачам"],
     ["Write 3–5 key duties and “done well” criteria for each role", "Discuss them one-to-one with each employee", "Agree who decides on contested tasks"],
     "Через 2 опроса «Ясность задач» выше 60", "In 2 surveys “Role clarity” is above 60"),
    ("S1", "support", "hse",
     "Регулярные встречи один на один", "Regular one-to-ones",
     ["Назначить 20 минут один на один с каждым раз в 2 недели", "Начинать со слов «что мешает работать?»", "Фиксировать договорённости и возвращаться к ним на следующей встрече"],
     ["Schedule 20 minutes one-to-one with each person every 2 weeks", "Start with “what’s getting in your way?”", "Write down agreements and revisit them next time"],
     "Через 2 опроса «Поддержка» выше 60", "In 2 surveys “Support” is above 60"),
    ("S2", "support", "copsoq",
     "Наладить взаимопомощь в команде", "Build peer support",
     ["Закрепить за новичками и перегруженными наставника или напарника", "Ввести короткий еженедельный созвон «кому нужна помощь»", "Отмечать вслух, когда коллеги помогли друг другу"],
     ["Assign a buddy to newcomers and overloaded colleagues", "Run a short weekly “who needs help” call", "Acknowledge out loud when colleagues helped each other"],
     "Через 2 опроса «Поддержка» и «Включённость» не ниже 60", "In 2 surveys “Support” and “Belonging” are at least 60"),
    ("P1", "safety", "edmondson",
     "Сделать безопасным говорить о проблемах", "Make it safe to raise problems",
     ["Руководитель первым рассказывает о своей ошибке и что из неё вынес", "На разборах обсуждать причины, а не виноватых", "Благодарить за каждое озвученное предупреждение о риске"],
     ["The manager goes first and shares a mistake and the lesson", "In reviews discuss causes, not culprits", "Thank people for every risk they raise"],
     "Через 2 опроса «Психологическая безопасность» выше 60", "In 2 surveys “Psychological safety” is above 60"),
    ("P2", "safety", "edmondson",
     "Дать каждому слово на встречах", "Give everyone a voice in meetings",
     ["Перед решением спрашивать мнение каждого по кругу, начиная с младших", "Оставлять анонимный канал для вопросов (форма или ящик)", "Отвечать на вопросы из анонимного канала открыто для всей команды"],
     ["Before deciding, ask everyone in turn, starting with juniors", "Keep an anonymous channel for questions", "Answer questions from that channel openly to the whole team"],
     "Через 2 опроса «Психологическая безопасность» и «Уважение» не ниже текущих", "In 2 surveys “Safety” and “Respect” are not lower than now"),
    ("B1", "belonging", "copsoq",
     "Укрепить включённость в команду", "Strengthen belonging",
     ["Рассказывать команде, как её работа влияет на результат компании", "Проводить короткие общие встречи с итогами и благодарностями", "Включать удалённых и новых сотрудников в обсуждения наравне со всеми"],
     ["Show the team how its work affects company results", "Hold short all-hands with results and thanks", "Include remote and new colleagues in discussions on equal terms"],
     "Через 2 опроса «Включённость в команду» выше 60", "In 2 surveys “Belonging” is above 60"),
    ("R1", "respect", "hse",
     "Договориться о правилах общения и разборе конфликтов", "Agree communication rules and conflict handling",
     ["Сформулировать с командой 4–5 правил общения", "Назначить, к кому идти, если конфликт не решается между собой", "Разбирать напряжённые ситуации в течение недели, не откладывая"],
     ["Agree 4–5 communication rules with the team", "Name who to go to if a conflict isn’t resolved between people", "Address tense situations within a week, don’t postpone"],
     "Через 2 опроса «Уважение и разногласия» выше 60", "In 2 surveys “Respect and conflict” is above 60"),
    ("J1", "satisfaction", "copsoq",
     "Выяснить, что снижает удовлетворённость", "Find out what lowers satisfaction",
     ["Провести короткие встречи один на один: что нравится, что нет", "Выбрать 1–2 причины, на которые компания может повлиять за месяц", "Сообщить команде, что решили изменить и когда"],
     ["Hold short one-to-ones: what works, what doesn’t", "Pick 1–2 causes the company can change within a month", "Tell the team what will change and when"],
     "Через 2 опроса «Удовлетворённость работой» выше 60", "In 2 surveys “Job satisfaction” is above 60"),
    ("M1", "meaning", "copsoq",
     "Связать работу с результатом", "Connect work to impact",
     ["Показать команде отзывы клиентов и результаты её работы", "На постановке задач объяснять «зачем», а не только «что»", "Отмечать вклад конкретных людей в общий результат"],
     ["Show the team customer feedback and results of its work", "When setting tasks explain “why”, not only “what”", "Credit specific people’s contribution to the result"],
     "Через 2 опроса «Смысл работы» выше 60", "In 2 surveys “Meaning” is above 60"),
    ("G1", "growth", "copsoq",
     "План развития для каждого", "A growth plan for everyone",
     ["Обсудить с каждым, какой навык он хочет развить за полгода", "Дать задачу или обучение под этот навык", "Вернуться к плану через 2 месяца"],
     ["Ask everyone which skill they want to grow in six months", "Give a task or training for that skill", "Revisit the plan in 2 months"],
     "Через 2 замера «Развитие» выше 60", "In 2 measurements “Growth” is above 60"),
    ("L1", "leadership", "hse",
     "Объяснять изменения заранее", "Explain changes in advance",
     ["Сообщать о решениях до того, как они вступят в силу, и объяснять причины", "Давать команде возможность задать вопросы", "После изменений собирать короткую обратную связь"],
     ["Announce decisions before they take effect and explain why", "Give the team a chance to ask questions", "Collect short feedback after changes"],
     "Через 2 замера «Руководство и изменения» выше 60", "In 2 measurements “Leadership and change” is above 60"),
]
# индонезийский: код → (заголовок, шаги, проверка)
M_ID = {
    "W1": ("Tinjau beban kerja dan hilangkan yang tidak perlu",
           ["Pada rapat berikutnya, catat bersama tim semua tugas dan tenggat saat ini", "Tandai apa yang bisa ditunda, dibatalkan, atau dialihkan",
            "Tetapkan 3 prioritas utama untuk 2 minggu dan sampaikan kepada semua orang"],
           "Dalam 2 survei “Beban kerja yang wajar” di atas 60 atau naik 10+"),
    "W2": ("Lindungi waktu pemulihan",
           ["Sepakati jam tanpa pesan mendesak (misalnya setelah pukul 19.00)", "Jangan memberi tugas dengan tenggat “kemarin” tanpa kesepakatan",
            "Pastikan lembur diganti dengan cuti"],
           "Dalam 2 survei “Energi” dan “Beban kerja” tidak lebih rendah dari sekarang"),
    "E1": ("Kurangi kelelahan tim",
           ["Tanyakan dalam rapat apa yang paling menguras tenaga", "Hapus satu rapat atau laporan rutin yang sebenarnya tidak diperlukan",
            "Periksa apakah semua orang mengambil cuti sesuai jadwal"],
           "Dalam 2 survei “Energi dan pemulihan” di atas 60"),
    "C1": ("Perjelas tugas dan ekspektasi",
           ["Untuk setiap peran, tulis 3–5 tanggung jawab utama dan kriteria “dikerjakan dengan baik”", "Bahas secara empat mata dengan setiap karyawan",
            "Sepakati siapa yang memutuskan tugas yang diperdebatkan"],
           "Dalam 2 survei “Kejelasan tugas” di atas 60"),
    "S1": ("Pertemuan empat mata secara rutin",
           ["Jadwalkan 20 menit empat mata dengan setiap orang setiap 2 minggu", "Mulailah dengan “apa yang menghambat pekerjaanmu?”",
            "Catat kesepakatan dan bahas kembali pada pertemuan berikutnya"],
           "Dalam 2 survei “Dukungan” di atas 60"),
    "S2": ("Bangun saling bantu dalam tim",
           ["Tunjuk pendamping untuk karyawan baru dan rekan yang kelebihan beban", "Adakan panggilan singkat mingguan “siapa yang butuh bantuan”",
            "Akui secara terbuka ketika rekan saling membantu"],
           "Dalam 2 survei “Dukungan” dan “Rasa memiliki” minimal 60"),
    "P1": ("Buat aman untuk membicarakan masalah",
           ["Atasan lebih dulu menceritakan kesalahannya dan pelajaran yang diambil", "Dalam evaluasi, bahas penyebab, bukan siapa yang salah",
            "Berterima kasih atas setiap peringatan risiko yang disampaikan"],
           "Dalam 2 survei “Keamanan psikologis” di atas 60"),
    "P2": ("Beri setiap orang kesempatan bicara dalam rapat",
           ["Sebelum memutuskan, tanyakan pendapat semua orang secara bergiliran, mulai dari yang paling junior",
            "Sediakan saluran anonim untuk pertanyaan (formulir atau kotak)", "Jawab pertanyaan dari saluran anonim secara terbuka kepada seluruh tim"],
           "Dalam 2 survei “Keamanan psikologis” dan “Saling menghormati” tidak lebih rendah dari sekarang"),
    "B1": ("Perkuat rasa memiliki dalam tim",
           ["Tunjukkan kepada tim bagaimana pekerjaannya memengaruhi hasil perusahaan", "Adakan pertemuan bersama singkat dengan hasil dan ucapan terima kasih",
            "Libatkan karyawan jarak jauh dan karyawan baru dalam diskusi secara setara"],
           "Dalam 2 survei “Rasa memiliki dalam tim” di atas 60"),
    "R1": ("Sepakati aturan komunikasi dan penanganan konflik",
           ["Rumuskan 4–5 aturan komunikasi bersama tim", "Tentukan kepada siapa harus melapor jika konflik tidak selesai di antara mereka sendiri",
            "Tangani situasi tegang dalam satu minggu, jangan ditunda"],
           "Dalam 2 survei “Saling menghormati dan perbedaan pendapat” di atas 60"),
    "J1": ("Cari tahu apa yang menurunkan kepuasan",
           ["Adakan pertemuan empat mata singkat: apa yang disukai, apa yang tidak", "Pilih 1–2 penyebab yang dapat diubah perusahaan dalam sebulan",
            "Sampaikan kepada tim apa yang akan diubah dan kapan"],
           "Dalam 2 survei “Kepuasan kerja” di atas 60"),
    "M1": ("Hubungkan pekerjaan dengan hasilnya",
           ["Tunjukkan kepada tim umpan balik pelanggan dan hasil pekerjaannya", "Saat memberi tugas, jelaskan “mengapa”, bukan hanya “apa”",
            "Akui kontribusi orang-orang tertentu terhadap hasil bersama"],
           "Dalam 2 survei “Makna pekerjaan” di atas 60"),
    "G1": ("Rencana pengembangan untuk setiap orang",
           ["Tanyakan kepada setiap orang keterampilan apa yang ingin dikembangkan dalam enam bulan", "Berikan tugas atau pelatihan untuk keterampilan itu",
            "Tinjau kembali rencana setelah 2 bulan"],
           "Dalam 2 pengukuran “Pengembangan” di atas 60"),
    "L1": ("Jelaskan perubahan sejak awal",
           ["Umumkan keputusan sebelum berlaku dan jelaskan alasannya", "Beri tim kesempatan untuk bertanya", "Kumpulkan umpan balik singkat setelah perubahan"],
           "Dalam 2 pengukuran “Kepemimpinan dan perubahan” di atas 60"),
}
MEASURES = {m[0]: m for m in M}
BY_INDEX: dict[str, list[str]] = {}
for _m in M:
    BY_INDEX.setdefault(_m[1], []).append(_m[0])


def _measure(code: str, lang: str, why: str = "") -> dict:
    c, index, src, tru, ten, sru, sen, kru, ken = MEASURES[code]
    if lang == "id" and code in M_ID:
        title, steps, check = M_ID[code]
    elif lang == "en":
        title, steps, check = ten, sen, ken
    else:
        title, steps, check = tru, sru, kru
    return {"code": c, "index": index, "title": title, "steps": steps, "check": check, "source": SOURCES[src], "why": why}


def _label(key: str, lang: str) -> str:
    return INDICES[key][lang if lang in ("en", "id") else "ru"]


def _fmt_delta(d: float | None) -> str:
    return "" if d is None else f" ({'+' if d > 0 else '−'}{abs(round(d))})"


def analyze(org, team, lang: str = "ru", use_ai: bool = True) -> dict:
    hist = history(org, team.pk, limit=12)
    last = next((h for h in reversed(hist) if not h["suppressed"] and h["indices"]), None)
    base = {"team": {"id": team.pk, "name": team.name}, "source": "rules", "problems": [], "strengths": [], "measures": []}
    if not last:
        return {**base, "state": "no_data"}
    problems, strengths = [], []
    for key, v in last["indices"].items():
        if v is None or key not in INDICES:
            continue
        prev = last_measured(hist, key, before=last["cycle"])
        delta = round(v - prev["indices"][key], 1) if prev else None
        if v < LOW or (delta is not None and delta <= -DROP):
            problems.append({"index": key, "label": _label(key, lang), "value": round(v), "delta": delta})
        elif v >= GOOD:
            strengths.append({"index": key, "label": _label(key, lang), "value": round(v)})
    problems.sort(key=lambda p: p["value"] + (p["delta"] or 0) * 0.5)
    problems = problems[:3]
    strengths.sort(key=lambda s: -s["value"])
    out = {**base, "state": "attention" if problems else "ok", "cycle": last["cycle"], "date": last["date"], "total": last["total"],
           "problems": problems, "strengths": strengths[:3]}
    if not problems:
        return out
    picked = _ai_pick(org, team, last["cycle"], problems, lang) if use_ai else None
    if picked:
        out["measures"], out["source"] = picked, "ai"
    else:
        out["measures"] = [
            _measure(BY_INDEX[p["index"]][0], lang, {"en": f"“{p['label']}” — {p['value']} of 100{_fmt_delta(p['delta'])}",
                                                     "id": f"“{p['label']}” — {p['value']} dari 100{_fmt_delta(p['delta'])}"}.get(
                lang, f"«{p['label']}» — {p['value']} из 100{_fmt_delta(p['delta'])}"))
            for p in problems if p["index"] in BY_INDEX
        ]
    return out


def _ai_pick(org, team, cycle: int, problems: list[dict], lang: str) -> list[dict] | None:
    from apps.ai.client import AIError, chat_json, is_configured

    if not (org.ai_enabled and org.effective_plan().ai_enabled and is_configured()):
        return None
    key = f"health-plan:{team.pk}:{cycle}:{lang}:{'-'.join(p['index'] + str(p['value']) for p in problems)}"
    cached = cache.get(key)
    if cached is not None:
        return cached or None
    options = [{"code": c, "for": MEASURES[c][1], "title": MEASURES[c][4 if lang in ("en", "id") else 3]}
               for p in problems for c in BY_INDEX.get(p["index"], [])]
    allowed = {o["code"] for o in options}
    system = (
        "Ты помогаешь руководителю команды в системе Light CV. Тебе даны средние показатели команды (0–100) и список мер. "
        "Выбери от 1 до 3 мер СТРОГО из списка по коду, в порядке приоритета, и для каждой одно предложение «почему», "
        "опираясь только на переданные числа. Не придумывай новых мер, фактов и диагнозов, не делай выводов о конкретных людях. "
        "Ответ — один JSON-объект."
    )
    lang_name = {"ru": "Russian", "en": "English", "id": "Indonesian (Bahasa Indonesia)"}.get(lang, "Russian")
    user = json.dumps({"language": lang_name, "problems": [{k: p[k] for k in ("index", "label", "value", "delta")} for p in problems],
                       "options": options, "output_format": {"picks": [{"code": "код из options", "why": "1 предложение"}]}}, ensure_ascii=False)
    try:
        data = chat_json(system, user, {"picks": list}, max_tokens=500, temperature=0.1)
    except AIError as e:
        log.warning("health plan AI failed: %s", e)
        cache.set(key, [], 3600)
        return None
    res, seen = [], set()
    for p in data.get("picks", []):
        code = p.get("code") if isinstance(p, dict) else None
        if code in allowed and code not in seen:
            seen.add(code)
            res.append(_measure(code, lang, str(p.get("why") or "")[:300]))
    res = res[:3]
    cache.set(key, res, 24 * 3600)
    return res or None
