// Мини-графики «Пульса команды»: общие для кабинета и страницы сотрудника.

export const tone = (v?: number | null) => (v == null ? '' : v >= 70 ? 'green' : v >= 50 ? 'amber' : 'red');

export function Spark({ points, w = 120, h = 34 }: { points: (number | null)[]; w?: number; h?: number }) {
  const vals = points.map((p, i) => ({ p, i })).filter((x) => x.p != null) as { p: number; i: number }[];
  if (vals.length < 2) return <svg width={w} height={h} aria-hidden="true" />;
  const n = Math.max(points.length - 1, 1);
  const x = (i: number) => 3 + (i / n) * (w - 6);
  // масштаб по данным (с запасом), иначе изменения на 5–10 пунктов на шкале 0–100 почти не видны
  const lo = Math.max(0, Math.min(...vals.map((v) => v.p), 50) - 8);
  const hi = Math.min(100, Math.max(...vals.map((v) => v.p), 50) + 8);
  const y = (v: number) => h - 4 - ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo || 1)) * (h - 8);
  const d = vals.map((v, k) => `${k ? 'L' : 'M'}${x(v.i).toFixed(1)},${y(v.p).toFixed(1)}`).join(' ');
  const last = vals[vals.length - 1];
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true" className="spark">
      <line x1="0" x2={w} y1={y(50)} y2={y(50)} className="spark__mid" />
      <path d={d} className="spark__line" />
      <circle cx={x(last.i)} cy={y(last.p)} r="3.2" className={`spark__dot ${tone(last.p)}`} />
    </svg>
  );
}

