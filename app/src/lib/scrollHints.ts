/**
 * Таблицы и вкладки на узком экране прокручиваются вбок. Чтобы это не выглядело как «обрезанный» текст,
 * у края, где есть продолжение, показываем плавное затухание (классы more-l / more-r).
 */
const SEL = '.table-wrap, .tabs, .report__table';

function update(el: Element) {
  const e = el as HTMLElement;
  const max = e.scrollWidth - e.clientWidth;
  e.classList.toggle('more-r', max > 2 && e.scrollLeft < max - 2);
  e.classList.toggle('more-l', max > 2 && e.scrollLeft > 2);
}

export function initScrollHints() {
  let queued = false;
  const all = () => {
    queued = false;
    document.querySelectorAll(SEL).forEach(update);
  };
  const schedule = () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(all);
    }
  };
  document.addEventListener(
    'scroll',
    (ev) => {
      const t = ev.target;
      if (t instanceof Element && t.matches(SEL)) update(t);
    },
    true,
  );
  window.addEventListener('resize', schedule);
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  schedule();
}
