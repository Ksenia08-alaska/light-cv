import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardList, HeartPulse, Sprout } from 'lucide-react';
import { useAuth } from '../lib/auth';
import { useI18n } from '../lib/i18n';
import { TELEGRAM_URL } from '../lib/api';
import { Modal } from './ui';

const TXT = {
  ru: {
    title: 'Добро пожаловать в Light CV',
    who: 'Light CV — платформа найма и кадровой аналитики. Помогаем выбрать сильных кандидатов, видеть, как работается команде, и не терять новичков в первые месяцы.',
    parts: [
      { t: 'Подбор', d: 'Кандидаты проходят одну анкету по ссылке. Вы получаете рейтинг, разбор каждого и вопросы для собеседования.' },
      { t: 'Пульс команды', d: 'Короткий конфиденциальный опрос раз в 14 дней: нагрузка, поддержка, атмосфера и сигналы, если что-то просело.' },
      { t: 'Адаптация', d: 'Опросы новичков на 7, 30, 90 и 180 день — видно, как человек вливается в команду.' },
    ],
    steps: 'С чего начать',
    list: ['Создайте кампанию и отправьте ссылку кандидатам', 'Включите «Пульс команды» и загрузите сотрудников из Excel', 'Смотрите результаты — решения о людях всегда принимаете вы'],
    start: 'Создать кампанию',
    later: 'Осмотреться',
    help: 'Вопросы? Напишите нам в Telegram',
  },
  en: {
    title: 'Welcome to Light CV',
    who: 'Light CV is a hiring and people-analytics platform. We help you pick strong candidates, see how your teams are doing and keep new hires in their first months.',
    parts: [
      { t: 'Hiring', d: 'Candidates take one questionnaire by link. You get a ranking, a breakdown of each person and interview questions.' },
      { t: 'Team Pulse', d: 'A short confidential survey every 14 days: workload, support, climate and signals when something drops.' },
      { t: 'Onboarding', d: 'Check-ins on day 7, 30, 90 and 180 show how a new hire is settling in.' },
    ],
    steps: 'Where to start',
    list: ['Create a campaign and send the link to candidates', 'Turn on Team Pulse and upload employees from Excel', 'Review the results — decisions about people are always yours'],
    start: 'Create a campaign',
    later: 'Look around',
    help: 'Questions? Message us on Telegram',
  },
  id: {
    title: 'Selamat datang di Light CV',
    who: 'Light CV adalah platform rekrutmen dan analitik SDM. Kami membantu memilih kandidat yang kuat, melihat kondisi tim, dan mempertahankan karyawan baru di bulan-bulan pertama.',
    parts: [
      { t: 'Rekrutmen', d: 'Kandidat mengisi satu kuesioner melalui tautan. Anda mendapat peringkat, analisis setiap kandidat, dan pertanyaan wawancara.' },
      { t: 'Denyut tim', d: 'Survei rahasia singkat setiap 14 hari: beban kerja, dukungan, suasana, dan sinyal jika ada yang menurun.' },
      { t: 'Adaptasi', d: 'Survei karyawan baru pada hari ke-7, 30, 90, dan 180 menunjukkan bagaimana mereka menyesuaikan diri.' },
    ],
    steps: 'Mulai dari mana',
    list: ['Buat kampanye dan kirim tautan ke kandidat', 'Aktifkan Denyut tim dan unggah karyawan dari Excel', 'Tinjau hasilnya — keputusan tentang orang selalu di tangan Anda'],
    start: 'Buat kampanye',
    later: 'Lihat-lihat dulu',
    help: 'Ada pertanyaan? Hubungi kami di Telegram',
  },
};

const ICONS = [ClipboardList, HeartPulse, Sprout];

/** Приветствие при первом входе: кто мы, что умеет система, с чего начать. Показывается один раз на пользователя. */
export function Welcome() {
  const { me, can } = useAuth();
  const { lang } = useI18n();
  const key = `lcv.welcome.${me?.user.id}`;
  const [open, setOpen] = useState(false);
  useEffect(() => {
    try {
      if (me && !localStorage.getItem(key)) setOpen(true);
    } catch {
      /* хранилище недоступно — не показываем, чтобы не надоедать */
    }
  }, [me, key]);
  const close = () => {
    try {
      localStorage.setItem(key, '1');
    } catch {
      /* ignore */
    }
    setOpen(false);
  };
  const c = TXT[lang];
  return (
    <Modal
      open={open}
      onClose={close}
      title={c.title}
      width={640}
      footer={
        <>
          <a className="btn secondary" href={TELEGRAM_URL} target="_blank" rel="noreferrer" onClick={close}>
            {c.help}
          </a>
          <span className="spacer" />
          <button className="btn secondary" onClick={close}>
            {c.later}
          </button>
          {can('edit_campaigns') && (
            <Link className="btn" to="/app/campaigns/new" onClick={close}>
              {c.start}
            </Link>
          )}
        </>
      }
    >
      <p style={{ marginTop: 0 }}>{c.who}</p>
      <div className="welcome-parts">
        {c.parts.map((p, i) => {
          const I = ICONS[i];
          return (
            <div key={p.t} className="welcome-part">
              <I size={18} />
              <b>{p.t}</b>
              <span className="small muted">{p.d}</span>
            </div>
          );
        })}
      </div>
      <h4 style={{ margin: '4px 0 0' }}>{c.steps}</h4>
      <ol className="welcome-steps">
        {c.list.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
    </Modal>
  );
}
