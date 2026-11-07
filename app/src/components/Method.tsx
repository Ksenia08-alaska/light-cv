import { useState } from 'react';
import { useI18n } from '../lib/i18n';
import { legalUrl, TELEGRAM_URL } from '../lib/api';
import { Modal } from './ui';

type Ref = { t: string; u: string };
type Block = { title: string; text: string; refs: Ref[] };

const RU: { link: string; title: string; intro: string; blocks: Block[]; note: string; docs: string; tg: string } = {
  link: 'Методика и источники',
  title: 'На чём основаны анкеты и опросы',
  intro: 'Коротко о научной базе, на которую опираются анкета кандидата и «Пульс команды».',
  blocks: [
    {
      title: 'Анкета кандидата',
      text: 'Анкета сочетает вопросы о навыках, рабочие ситуации и короткую шкалу рабочих черт. Мета-анализы показывают, что структурированная оценка и ситуационные задания предсказывают успешность в работе заметно лучше, чем просмотр резюме. Черты оцениваются по открытой шкале Mini-IPIP (международный пул пунктов IPIP находится в общественном достоянии).',
      refs: [
        { t: 'Schmidt F. L., Hunter J. E. (1998). The validity and utility of selection methods in personnel psychology. Psychological Bulletin, 124(2).', u: 'https://doi.org/10.1037/0033-2909.124.2.262' },
        { t: 'Sackett P. R. и др. (2022). Revisiting meta-analytic estimates of validity in personnel selection. Journal of Applied Psychology, 107(11).', u: 'https://doi.org/10.1037/apl0000994' },
        { t: 'McDaniel M. A. и др. (2007). Situational judgment tests, response instructions, and validity. Personnel Psychology, 60(1).', u: 'https://doi.org/10.1111/j.1744-6570.2007.00065.x' },
        { t: 'Donnellan M. B. и др. (2006). The Mini-IPIP scales. Psychological Assessment, 18(2).', u: 'https://doi.org/10.1037/1040-3590.18.2.192' },
      ],
    },
    {
      title: 'Пульс команды',
      text: 'Измерения опроса — нагрузка, ясность задач, поддержка руководителя и коллег, контроль над работой, изменения, психологическая безопасность, благополучие — взяты из признанных моделей психосоциальных рисков на работе. Ответы показываются только по группам от заданного порога, чтобы сохранить честность и анонимность.',
      refs: [
        { t: 'HSE Management Standards Indicator Tool (Health and Safety Executive, Великобритания).', u: 'https://www.hse.gov.uk/stress/standards/' },
        { t: 'COPSOQ III — Copenhagen Psychosocial Questionnaire (Burr H. и др., 2019).', u: 'https://doi.org/10.1016/j.shaw.2019.10.002' },
        { t: 'Edmondson A. (1999). Psychological safety and learning behavior in work teams. Administrative Science Quarterly, 44(2).', u: 'https://doi.org/10.2307/2666999' },
        { t: 'ISO 45003:2021. Психологическое здоровье и безопасность на работе — руководство по управлению психосоциальными рисками.', u: 'https://www.iso.org/standard/64283.html' },
      ],
    },
    {
      title: 'Адаптация новичков',
      text: 'Опросы на 7, 30, 90 и 180 день проверяют то, что по исследованиям сильнее всего говорит о том, приживётся ли новый сотрудник: ясность роли, уверенность в своих силах и принятие командой.',
      refs: [{ t: 'Bauer T. N. и др. (2007). Newcomer adjustment during organizational socialization: a meta-analytic review. Journal of Applied Psychology, 92(3).', u: 'https://doi.org/10.1037/0021-9010.92.3.707' }],
    },
  ],
  note: 'Формулировки вопросов «Пульса» составлены нами на основе этих моделей и не являются клинической или психодиагностической методикой. Пороги сигналов — настройки сервиса, а итоговые решения о людях всегда принимает человек.',
  docs: 'Политика обработки персональных данных',
  tg: 'Связаться в Telegram',
};

const EN: typeof RU = {
  link: 'Methodology & sources',
  title: 'What our questionnaires are based on',
  intro: 'A short note on the research behind the candidate questionnaire and Team Pulse.',
  blocks: [
    {
      title: 'Candidate questionnaire',
      text: 'The questionnaire combines skill questions, work scenarios and a short work-traits scale. Meta-analyses show that structured assessment and situational judgement predict job performance noticeably better than résumé screening. Traits are measured with the open Mini-IPIP scale (the International Personality Item Pool is in the public domain).',
      refs: RU.blocks[0].refs.map((r) => ({ ...r, t: r.t.replace(' и др.', ' et al.') })),
    },
    {
      title: 'Team Pulse',
      text: 'The survey dimensions — workload, role clarity, manager and peer support, control, change, psychological safety, wellbeing — come from established models of psychosocial risk at work. Results are shown only for groups above a set threshold to keep answers honest and anonymous.',
      refs: [
        { t: 'HSE Management Standards Indicator Tool (Health and Safety Executive, UK).', u: 'https://www.hse.gov.uk/stress/standards/' },
        { t: 'COPSOQ III — Copenhagen Psychosocial Questionnaire (Burr H. et al., 2019).', u: 'https://doi.org/10.1016/j.shaw.2019.10.002' },
        { t: 'Edmondson A. (1999). Psychological safety and learning behavior in work teams. Administrative Science Quarterly, 44(2).', u: 'https://doi.org/10.2307/2666999' },
        { t: 'ISO 45003:2021. Psychological health and safety at work — guidelines for managing psychosocial risks.', u: 'https://www.iso.org/standard/64283.html' },
      ],
    },
    {
      title: 'Onboarding',
      text: 'Check-ins on day 7, 30, 90 and 180 measure what research links most strongly to whether a new hire settles in: role clarity, self-efficacy and social acceptance.',
      refs: [{ t: 'Bauer T. N. et al. (2007). Newcomer adjustment during organizational socialization: a meta-analytic review. Journal of Applied Psychology, 92(3).', u: 'https://doi.org/10.1037/0021-9010.92.3.707' }],
    },
  ],
  note: 'Pulse items are our own wording based on these models; they are not a clinical or psychodiagnostic instrument. Signal thresholds are product settings, and decisions about people are always made by a human.',
  docs: 'Personal data policy',
  tg: 'Contact us on Telegram',
};

const ID: typeof RU = {
  link: 'Metodologi & sumber',
  title: 'Dasar kuesioner dan survei kami',
  intro: 'Ringkasan singkat tentang riset yang menjadi dasar kuesioner kandidat dan Denyut tim.',
  blocks: [
    {
      title: 'Kuesioner kandidat',
      text: 'Kuesioner menggabungkan pertanyaan keahlian, situasi kerja, dan skala singkat sifat kerja. Meta-analisis menunjukkan bahwa penilaian terstruktur dan tugas situasional memprediksi keberhasilan kerja jauh lebih baik daripada membaca CV. Sifat diukur dengan skala terbuka Mini-IPIP (International Personality Item Pool berada di domain publik).',
      refs: EN.blocks[0].refs,
    },
    {
      title: 'Denyut tim',
      text: 'Dimensi survei — beban kerja, kejelasan peran, dukungan atasan dan rekan, kendali, perubahan, keamanan psikologis, kesejahteraan — berasal dari model risiko psikososial di tempat kerja yang sudah mapan. Hasil hanya ditampilkan untuk kelompok di atas ambang tertentu agar jawaban tetap jujur dan anonim.',
      refs: EN.blocks[1].refs,
    },
    {
      title: 'Adaptasi',
      text: 'Survei pada hari ke-7, 30, 90, dan 180 mengukur hal yang menurut riset paling berkaitan dengan keberhasilan adaptasi karyawan baru: kejelasan peran, efikasi diri, dan penerimaan sosial.',
      refs: EN.blocks[2].refs,
    },
  ],
  note: 'Butir Denyut tim adalah rumusan kami berdasarkan model-model ini; bukan alat klinis atau psikodiagnostik. Ambang sinyal adalah pengaturan produk, dan keputusan tentang orang selalu dibuat oleh manusia.',
  docs: 'Kebijakan data pribadi',
  tg: 'Hubungi kami di Telegram',
};

export function MethodLink() {
  const { lang } = useI18n();
  const [open, setOpen] = useState(false);
  const c = lang === 'en' ? EN : lang === 'id' ? ID : RU;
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
        <span aria-hidden>·</span>
        <a className="method-foot__link" href={TELEGRAM_URL} target="_blank" rel="noreferrer">
          {c.tg}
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
                <li key={r.u}>
                  <a href={r.u} target="_blank" rel="noreferrer">
                    {r.t} ↗
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p className="tiny muted" style={{ marginBottom: 0 }}>{c.note}</p>
      </Modal>
    </>
  );
}
