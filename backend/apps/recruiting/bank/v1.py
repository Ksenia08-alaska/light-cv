"""
Банк вопросов, версия 1.

* Рабочий профиль — Mini-IPIP (Donnellan et al., 2006), 20 пунктов International Personality Item Pool.
  IPIP находится в общественном достоянии. Русский перевод — рабочий, требует профессиональной
  проверки (обратный перевод, пилот) перед использованием в реальном отборе.
* Когнитивный блок, ситуационные задания и открытые вопросы — авторские задания Light CV.
  Нормы не установлены, поэтому результат показывается как доля верных ответов, а не IQ/процентиль.
"""

VERSION = "bank-v1"

LIKERT = {
    "ru": ["Совсем не про меня", "Скорее не про меня", "Отчасти", "Скорее про меня", "Точно про меня"],
    "en": ["Very inaccurate", "Moderately inaccurate", "Neither", "Moderately accurate", "Very accurate"],
}

# trait: E — экстраверсия, A — доброжелательность, C — добросовестность, N — нейротизм, I — интеллект/воображение
BIGFIVE = [
    ("bf1", "E", False, "Я — душа компании.", "Am the life of the party."),
    ("bf2", "A", False, "Я сопереживаю чувствам других людей.", "Sympathize with others' feelings."),
    ("bf3", "C", False, "Я выполняю дела сразу, не откладывая.", "Get chores done right away."),
    ("bf4", "N", False, "У меня часто меняется настроение.", "Have frequent mood swings."),
    ("bf5", "I", False, "У меня богатое воображение.", "Have a vivid imagination."),
    ("bf6", "E", True, "Я немногословен(на).", "Don't talk a lot."),
    ("bf7", "A", True, "Меня не особо интересуют чужие проблемы.", "Am not interested in other people's problems."),
    ("bf8", "C", True, "Я часто забываю класть вещи на место.", "Often forget to put things back in their proper place."),
    ("bf9", "N", True, "Большую часть времени я спокоен(на).", "Am relaxed most of the time."),
    ("bf10", "I", True, "Меня не интересуют абстрактные идеи.", "Am not interested in abstract ideas."),
    ("bf11", "E", False, "На встречах я общаюсь со многими разными людьми.", "Talk to a lot of different people at parties."),
    ("bf12", "A", False, "Я чувствую эмоции других людей.", "Feel others' emotions."),
    ("bf13", "C", False, "Я люблю порядок.", "Like order."),
    ("bf14", "N", False, "Я легко расстраиваюсь.", "Get upset easily."),
    ("bf15", "I", True, "Мне трудно понимать абстрактные идеи.", "Have difficulty understanding abstract ideas."),
    ("bf16", "E", True, "Я предпочитаю держаться в тени.", "Keep in the background."),
    ("bf17", "A", True, "Мне не очень интересны другие люди.", "Am not really interested in others."),
    ("bf18", "C", True, "У меня бывает беспорядок в делах.", "Make a mess of things."),
    ("bf19", "N", True, "Я редко грущу.", "Seldom feel blue."),
    ("bf20", "I", True, "У меня не очень хорошее воображение.", "Do not have a good imagination."),
]

# Шкалы в рабочем контексте (N разворачивается в «эмоциональную стабильность»)
TRAITS = {
    "E": {"key": "social", "ru": "Социальная уверенность", "en": "Social confidence"},
    "A": {"key": "cooperation", "ru": "Кооперативность", "en": "Cooperativeness"},
    "C": {"key": "organization", "ru": "Организованность", "en": "Organisation"},
    "N": {"key": "stability", "ru": "Эмоциональная стабильность в работе", "en": "Emotional stability at work"},
    "I": {"key": "openness", "ru": "Открытость идеям и аналитичность", "en": "Openness to ideas"},
}

# Когнитивное рассуждение: (id, тип, вопрос ru, вопрос en, варианты ru, варианты en, индекс верного)
COGNITIVE = [
    ("cg1", "numeric", "Продолжите ряд: 2, 6, 12, 20, 30, …", "Continue the series: 2, 6, 12, 20, 30, …",
     ["40", "42", "44", "36"], ["40", "42", "44", "36"], 1),
    ("cg2", "numeric", "Продолжите ряд: 3, 5, 9, 17, 33, …", "Continue the series: 3, 5, 9, 17, 33, …",
     ["49", "57", "65", "66"], ["49", "57", "65", "66"], 2),
    ("cg3", "numeric", "Продолжите ряд: 81, 27, 9, 3, …", "Continue the series: 81, 27, 9, 3, …",
     ["0", "1", "2", "1,5"], ["0", "1", "2", "1.5"], 1),
    ("cg4", "abstract", "Продолжите ряд букв: К, М, О, Р, …", "Continue the letter series: A, C, E, G, …",
     ["С", "Т", "У", "Ф"], ["H", "I", "J", "K"], 1),
    ("cg5", "verbal", "Все менеджеры проекта прошли обучение. Ольга прошла обучение. Следует ли из этого, что Ольга — менеджер проекта?",
     "All project managers completed the training. Olga completed the training. Does it follow that Olga is a project manager?",
     ["Да", "Нет", "Нельзя определить"], ["Yes", "No", "Cannot be determined"], 2),
    ("cg6", "verbal", "Ни один отчёт не отправляется без проверки. Отчёт Б отправлен. Что верно?",
     "No report is sent without a review. Report B has been sent. What is true?",
     ["Отчёт Б проверен", "Отчёт Б не проверен", "Нельзя определить", "Отчёт Б отправлен без проверки"],
     ["Report B was reviewed", "Report B was not reviewed", "Cannot be determined", "Report B was sent without review"], 0),
    ("cg7", "numeric", "4 человека выполняют задачу за 6 дней. За сколько дней её выполнят 3 человека с той же производительностью?",
     "4 people complete a task in 6 days. How many days will 3 people with the same productivity need?",
     ["7", "8", "9", "4,5"], ["7", "8", "9", "4.5"], 1),
    ("cg8", "numeric", "Цена выросла на 20%, а затем снизилась на 20%. По сравнению с исходной цена…",
     "A price rose by 20% and then fell by 20%. Compared with the original price it is…",
     ["не изменилась", "ниже на 4%", "выше на 4%", "ниже на 2%"], ["unchanged", "4% lower", "4% higher", "2% lower"], 1),
    ("cg9", "verbal", "Книга относится к библиотеке, как картина — к…", "A book is to a library as a painting is to a…",
     ["художнику", "музею", "раме", "краскам"], ["painter", "museum", "frame", "paints"], 1),
    ("cg10", "verbal", "Термометр : температура = весы : …", "Thermometer : temperature = scales : …",
     ["длина", "масса", "давление", "время"], ["length", "mass", "pressure", "time"], 1),
    ("cg11", "abstract", "Аня выше Бориса, Борис выше Веры, Вера выше Глеба. Кто второй по росту?",
     "Anna is taller than Boris, Boris is taller than Vera, Vera is taller than Gleb. Who is the second tallest?",
     ["Аня", "Борис", "Вера", "Глеб"], ["Anna", "Boris", "Vera", "Gleb"], 1),
    ("cg12", "numeric", "Из 200 заявок 30% прошли первый этап, из них половина — второй. Сколько заявок прошли второй этап?",
     "Of 200 applications, 30% passed stage one and half of those passed stage two. How many passed stage two?",
     ["15", "30", "45", "60"], ["15", "30", "45", "60"], 1),
    ("cg13", "numeric", "Продолжите ряд: 1, 1, 2, 3, 5, 8, …", "Continue the series: 1, 1, 2, 3, 5, 8, …",
     ["11", "12", "13", "14"], ["11", "12", "13", "14"], 2),
    ("cg14", "abstract", "Какое слово лишнее?", "Which word is the odd one out?",
     ["квадрат", "треугольник", "круг", "куб", "ромб"], ["square", "triangle", "circle", "cube", "rhombus"], 3),
    ("cg15", "numeric", "В понедельник обработали 40 резюме, во вторник — на 25% больше, в среду — на 10 меньше, чем во вторник. Сколько резюме обработали в среду?",
     "40 CVs were processed on Monday, 25% more on Tuesday, and 10 fewer on Wednesday than on Tuesday. How many on Wednesday?",
     ["35", "40", "45", "50"], ["35", "40", "45", "50"], 1),
    ("cg16", "verbal", "Если идёт дождь, встреча проходит в офисе. Встреча прошла не в офисе. Что можно утверждать?",
     "If it rains, the meeting is held in the office. The meeting was not held in the office. What can be concluded?",
     ["Дождь шёл", "Дождя не было", "Нельзя определить", "Встреча была отменена"],
     ["It was raining", "It was not raining", "Cannot be determined", "The meeting was cancelled"], 1),
]
COGNITIVE_PER_ATTEMPT = 8

# Ситуационные задания: (id, компетенция, текст ru, текст en, [(вариант ru, вариант en, балл 0..3)])
SJT = [
    ("sj1", "priorities",
     "Коллега просит срочно помочь, а у вас дедлайн через час. Что вы сделаете?",
     "A colleague urgently needs help, but your deadline is in an hour. What do you do?",
     [("Помогу сразу, дедлайн подвинется", "Help right away, the deadline can move", 1),
      ("Уточню срочность и договорюсь о времени", "Check the urgency and agree on a time", 3),
      ("Предложу другого коллегу, который свободен", "Suggest another colleague who is free", 2),
      ("Скажу, что занят(а), и продолжу работу", "Say I'm busy and carry on", 0)]),
    ("sj2", "responsibility",
     "Вы заметили ошибку в отчёте, который коллега уже отправил клиенту. Ваши действия?",
     "You notice an error in a report a colleague has already sent to a client. What do you do?",
     [("Скажу коллеге лично и предложу быстро исправить", "Tell the colleague privately and offer a quick fix", 3),
      ("Тихо исправлю сам(а) в следующей версии", "Quietly fix it myself in the next version", 1),
      ("Сразу сообщу руководителю", "Report it to the manager straight away", 2),
      ("Не буду вмешиваться — это не мой отчёт", "Stay out of it — it's not my report", 0)]),
    ("sj3", "clarity",
     "Руководитель поставил нечёткую задачу с коротким сроком. Что вы сделаете в первую очередь?",
     "Your manager gives you a vague task with a tight deadline. What do you do first?",
     [("Задам уточняющие вопросы и зафиксирую ожидаемый результат", "Ask clarifying questions and confirm the expected result", 3),
      ("Сразу начну делать так, как понял(а)", "Start immediately based on my understanding", 1),
      ("Подожду, пока руководитель сам уточнит", "Wait until the manager clarifies", 0),
      ("Спрошу коллег, что имелось в виду", "Ask colleagues what was meant", 2)]),
    ("sj4", "client",
     "Клиент раздражён задержкой, к которой вы не причастны. Как вы ответите?",
     "A client is annoyed about a delay you did not cause. How do you respond?",
     [("Выслушаю, признаю проблему и назову следующие шаги и сроки", "Listen, acknowledge the issue and give next steps and timing", 3),
      ("Объясню, что это не моя вина", "Explain that it's not my fault", 0),
      ("Пообещаю всё, что угодно, лишь бы успокоить", "Promise anything to calm them down", 1),
      ("Сразу передам клиента руководителю", "Hand the client over to my manager immediately", 1)]),
    ("sj5", "teamwork",
     "Вы не согласны с решением, которое приняла команда. Что вы сделаете?",
     "You disagree with a decision your team has made. What do you do?",
     [("Приведу аргументы и данные, а после решения буду его выполнять", "Present my arguments and data, then follow the final decision", 3),
      ("Молча выполню", "Comply silently", 1),
      ("Сделаю по-своему", "Do it my own way", 0),
      ("Обсужу позже наедине с руководителем", "Discuss it later privately with the manager", 2)]),
    ("sj6", "responsibility",
     "Вы понимаете, что не успеваете к сроку. Как поступите?",
     "You realise you will miss a deadline. What do you do?",
     [("Заранее предупрежу заинтересованных, предложу новый срок и варианты", "Warn stakeholders early with a new estimate and options", 3),
      ("Буду работать ночью и никому не скажу", "Work through the night without telling anyone", 1),
      ("Сдам неполную работу в срок, не предупреждая", "Hand in incomplete work on time without saying so", 0),
      ("Сдам часть в срок с честным описанием, что осталось", "Deliver part on time with an honest note on what's left", 2)]),
    ("sj7", "learning",
     "В команде внедрили новый инструмент, которым вы не владеете. Ваши действия?",
     "Your team introduces a new tool you don't know. What do you do?",
     [("Разберусь по документации и практике, спрошу, если застряну", "Learn from docs and practice, ask if I get stuck", 3),
      ("Подожду официального обучения", "Wait for formal training", 1),
      ("Продолжу работать по-старому", "Keep working the old way", 0),
      ("Попрошу коллегу делать эту часть за меня", "Ask a colleague to handle that part for me", 1)]),
    ("sj8", "feedback",
     "Руководитель дал вам критическую обратную связь. Как вы отреагируете?",
     "Your manager gives you critical feedback. How do you react?",
     [("Попрошу конкретные примеры и договорюсь, что улучшить", "Ask for specific examples and agree on improvements", 3),
      ("Буду защищать своё решение", "Defend my decision", 0),
      ("Молча приму", "Accept it silently", 1),
      ("Спрошу коллег, справедлива ли критика", "Ask colleagues whether it's fair", 1)]),
]
SJT_PER_ATTEMPT = 5

MOTIVATION = [
    ("mv1", "Когда вы готовы приступить к работе?", "When can you start?",
     [("Сразу", "Immediately", 3), ("В течение 2 недель", "Within 2 weeks", 3),
      ("Через месяц", "In a month", 2), ("Позже, чем через месяц", "Later than a month", 1)]),
    ("mv2", "Подходят ли вам формат и график работы из описания?", "Do the work format and schedule in the description suit you?",
     [("Да, полностью", "Yes, fully", 3), ("В основном да", "Mostly", 2),
      ("Нужно обсудить", "Needs discussion", 1), ("Нет", "No", 0)]),
]

OPEN = [
    ("op1",
     "Расскажите о задаче или проекте, которым вы гордитесь: что сделали лично вы, как и к какому результату это привело?",
     "Tell us about a task or project you are proud of: what did you personally do, how, and what was the result?",
     "Конкретная ситуация; ясный личный вклад; описаны действия; измеримый или проверяемый результат; структура изложения."),
    ("op2",
     "Почему вам интересна эта роль и чего вы ожидаете от первых трёх месяцев работы?",
     "Why is this role interesting to you and what do you expect from your first three months?",
     "Связь с содержанием роли; реалистичные ожидания; конкретика; понимание задач."),
]

# Быстрые индексы
BF_INDEX = {q[0]: q for q in BIGFIVE}
COG_INDEX = {q[0]: q for q in COGNITIVE}
SJT_INDEX = {q[0]: q for q in SJT}
MV_INDEX = {q[0]: q for q in MOTIVATION}
OPEN_INDEX = {q[0]: q for q in OPEN}

# Индонезийский язык: тексты в отдельном файле, здесь подключаем шкалу и названия качеств
from . import v1_id as ID  # noqa: E402

LIKERT["id"] = ID.LIKERT
for _code, _t in TRAITS.items():
    _t["id"] = ID.TRAITS[_code]
