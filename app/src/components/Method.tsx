import { useState } from 'react';
import { useI18n } from '../lib/i18n';
import { legalUrl } from '../lib/api';
import { Modal } from './ui';

type Block = { title: string; text: string; refs: string[] };

const RU: { link: string; title: string; intro: string; blocks: Block[]; note: string; docs: string } = {
  link: 'Методика и источники',
  title: 'На чём основаны анкеты и опросы',
  intro: 'Коротко о научной базе, на которую опираются анкета кандидата и «Пульс команды».',
  blocks: [
    {
      title: 'Анкета кандидата',
      text: 'Анкета сочетает вопросы о навыках, рабочие ситуации и короткую шкалу рабочих черт. Мета-анализы показывают, что структурированная оценка и ситуационные задания предсказывают успешность в работе заметно лучше, чем просмотр резюме. Черты оцениваются по открытой шкале Mini-IPIP (международный пул пунктов IPIP находится в общественном достоянии).',
      refs: [
        'Schmidt F. L., Hunter J. E. (1998). The validity and utility of selection methods in personnel psychology. Psychological Bulletin, 124(2).',
        'Sackett P. R. и др. (2022). Revisiting meta-analytic estimates of validity in personnel selection. Journal of Applied Psychology, 107(11).',
        'McDaniel M. A. и др. (2007). Situational judgment tests, response instructions, and validity. Personnel Psychology, 60(1).',
        'Donnellan M. B. и др. (2006). The Mini-IPIP scales. Psychological Assessment, 18(2).',
      ],
    },
    {
      title: 'Пульс команды',
      text: 'Измерения опроса — нагрузка, ясность задач, поддержка руководителя и коллег, контроль над работой, изменения, психологическая безопасность, благополучие — взяты из признанных моделей психосоциальных рисков на работе. Ответы показываются только по группам от заданного порога, чтобы сохранить честность и анонимность.',
      refs: [
        'HSE Management Standards Indicator Tool (Health and Safety Executive, Великобритания).',
        'COPSOQ III — Copenhagen Psychosocial Questionnaire (Burr H. и др., 2019).',
        'Edmondson A. (1999). Psychological safety and learning behavior in work teams. Administrative Science Quarterly, 44(2).',
        'ISO 45003:2021. Психологическое здоровье и безопасность на работе — руководство по управлению психосоциальными рисками.',
      ],
    },
  ],
  note: 'Формулировки вопросов «Пульса» составлены нами на основе этих моделей и не являются клинической или психодиагностической методикой. Пороги сигналов — настройки сервиса, а итоговые решения о людях всегда принимает человек.',
  docs: 'Политика обработки персональных данных',
};

const EN: typeof RU = {
  link: 'Methodology & sources',
  title: 'What our questionnaires are based on',
  intro: 'A short note on the research behind the candidate questionnaire and Team Pulse.',
  blocks: [
    {
      title: 'Candidate questionnaire',
      text: 'The questionnaire combines skill questions, work scenarios and a short work-traits scale. Meta-analyses show that structured assessment and situational judgement predict job performance noticeably better than résumé screening. Traits are measured with the open Mini-IPIP scale (the International Personality Item Pool is in the public domain).',
      refs: RU.blocks[0].refs.map((r) => r.replace(' и др.', ' et al.')),
    },
    {
      title: 'Team Pulse',
      text: 'The survey dimensions — workload, role clarity, manager and peer support, control, change, psychological safety, wellbeing — come from established models of psychosocial risk at work. Results are shown only for groups above a set threshold to keep answers honest and anonymous.',
      refs: [
        'HSE Management Standards Indicator Tool (Health and Safety Executive, UK).',
        'COPSOQ III — Copenhagen Psychosocial Questionnaire (Burr H. et al., 2019).',
        'Edmondson A. (1999). Psychological safety and learning behavior in work teams. Administrative Science Quarterly, 44(2).',
        'ISO 45003:2021. Psychological health and safety at work — guidelines for managing psychosocial risks.',
      ],
    },
  ],
  note: 'Pulse items are our own wording based on these models; they are not a clinical or psychodiagnostic instrument. Signal thresholds are product settings, and decisions about people are always made by a human.',
  docs: 'Personal data policy',
};

export function MethodLink() {
  const { lang } = useI18n();
  const [open, setOpen] = useState(false);
  const c = lang === 'en' ? EN : RU;
  return (
    <>
      <div className="method-foot">
        <button type="button" className="method-foot__link" onClick={() => setOpen(true)}>
          {c.link}
        </button>
        <span aria-hidden>·</span>
        <a className="method-foot__link" href={legalUrl('privacy')} target="_blank" rel="noreferrer">
          {c.docs}
        </a>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title={c.title} width={680}>
        <p className="small muted" style={{ marginTop: 0 }}>{c.intro}</p>
        {c.blocks.map((b) => (
          <div key={b.title} style={{ marginBottom: 16 }}>
            <h4 style={{ margin: '0 0 6px' }}>{b.title}</h4>
            <p className="small" style={{ margin: '0 0 8px' }}>{b.text}</p>
            <ul className="method-refs">
              {b.refs.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        ))}
        <p className="tiny muted" style={{ marginBottom: 0 }}>{c.note}</p>
      </Modal>
    </>
  );
}
