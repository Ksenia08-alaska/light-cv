import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';
import { initConsent } from './consent';

gsap.registerPlugin(ScrollTrigger);
// на телефоне при прокрутке прячется адресная строка — это не повод пересчитывать страницу (иначе рывки)
ScrollTrigger.config({ ignoreMobileResize: true });

const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
const $ = <T extends Element = HTMLElement>(s: string, root: ParentNode = document) => root.querySelector<T>(s);
const $$ = <T extends Element = HTMLElement>(s: string, root: ParentNode = document) =>
  Array.from(root.querySelectorAll<T>(s));

/* ---------------- Плавный скролл ---------------- */
let lenis: Lenis | null = null;
if (!reduce) {
  lenis = new Lenis({ lerp: 0.09, wheelMultiplier: 1 });
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add((time) => lenis?.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);
}

function scrollToTarget(target: HTMLElement) {
  if (lenis) lenis.scrollTo(target, { offset: -60, duration: 1.4 });
  else target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth' });
}

/* ---------------- Шапка и меню ---------------- */
const header = $('[data-header]');
const burger = $<HTMLButtonElement>('[data-burger]');
const mmenu = $('[data-mmenu]');

function setMenu(open: boolean) {
  if (!burger || !mmenu || !header) return;
  burger.setAttribute('aria-expanded', String(open));
  mmenu.hidden = !open;
  header.classList.toggle('menu-open', open);
  header.classList.remove('is-hidden');
  if (open) lenis?.stop();
  else lenis?.start();
  document.body.style.overflow = open ? 'hidden' : '';
}
burger?.addEventListener('click', () => setMenu(burger.getAttribute('aria-expanded') !== 'true'));
document.addEventListener('keydown', (e) => e.key === 'Escape' && setMenu(false));

$$<HTMLAnchorElement>('[data-scroll-link]').forEach((a) =>
  a.addEventListener('click', (e) => {
    const href = a.getAttribute('href');
    if (!href || !href.startsWith('#')) return;
    const target = $(href);
    if (!target) return;
    e.preventDefault();
    setMenu(false);
    scrollToTarget(target);
  }),
);

let lastY = 0;
window.addEventListener(
  'scroll',
  () => {
    if (!header) return;
    const y = window.scrollY;
    header.classList.toggle('is-scrolled', y > 40);
    const hide = y > 700 && y > lastY && !header.classList.contains('menu-open');
    header.classList.toggle('is-hidden', hide);
    lastY = y;
  },
  { passive: true },
);

/* ---------------- Разбивка текста на слова ---------------- */
function splitWords(el: HTMLElement) {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes: Text[] = [];
  while (walker.nextNode()) nodes.push(walker.currentNode as Text);
  for (const node of nodes) {
    const frag = document.createDocumentFragment();
    for (const p of (node.textContent || '').split(/(\s+)/)) {
      if (!p) continue;
      if (/^\s+$/.test(p)) frag.appendChild(document.createTextNode(p));
      else {
        const s = document.createElement('span');
        s.className = 'word';
        s.textContent = p;
        frag.appendChild(s);
      }
    }
    node.replaceWith(frag);
  }
  return $$('.word', el);
}
function blurIn(targets: gsap.TweenTarget, stagger = 0.07) {
  return gsap.fromTo(
    targets,
    { opacity: 0, filter: 'blur(10px)', y: 10 },
    { opacity: 1, filter: 'blur(0px)', y: 0, duration: 0.7, stagger, ease: 'power3.out' },
  );
}

/* ---------------- Заставка + появление первого экрана ---------------- */
let introDone = false;
function heroIntro() {
  if (introDone) return;
  introDone = true;
  const tl = gsap.timeline();
  tl.to('.hero__line', { y: 0, rotate: 0, duration: 1.2, stagger: 0.1, ease: 'expo.out' })
    .to('[data-hero-fade]', { opacity: 1, y: 0, duration: 0.9, stagger: 0.08, ease: 'power3.out' }, '-=0.8')
    .fromTo(
      header,
      { y: -30, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.8, ease: 'power3.out', clearProps: 'transform,opacity,translate,rotate,scale' },
      '<',
    );
}

function seenIntro() {
  try {
    const seen = sessionStorage.getItem('lcv-intro') === '1';
    sessionStorage.setItem('lcv-intro', '1');
    return seen;
  } catch {
    return false;
  }
}

function runPreloader() {
  const pre = $('[data-preloader]');
  if (!pre || reduce) {
    pre?.remove();
    gsap.set('.hero__line', { y: 0, rotate: 0 });
    gsap.set('[data-hero-fade]', { opacity: 1, y: 0 });
    return;
  }
  lenis?.stop();
  const finish = () => {
    pre.remove();
    lenis?.start();
  };

  // повторный заход в той же вкладке — короткая версия
  if (seenIntro()) {
    gsap.timeline({ onComplete: finish }).to(pre, { opacity: 0, duration: 0.5, ease: 'power2.out', delay: 0.15 }).add(heroIntro, 0.2);
    return;
  }

  const mark = $('.intro__mark', pre);
  const word = $('.intro__word', pre);
  const words = $$('.intro__w', pre);
  const check = $<SVGPolylineElement>('.mark__check', pre);
  if (check) gsap.set(check, { strokeDasharray: 1, strokeDashoffset: 1 });
  gsap.set(word, { width: 0, opacity: 0 });
  gsap.set(words, { opacity: 0 });

  const tl = gsap.timeline({ onComplete: finish });
  // 1. знак проявляется из размытия, как в референсе
  tl.fromTo(mark, { opacity: 0, scale: 0.7, filter: 'blur(12px)' }, { opacity: 1, scale: 1, filter: 'blur(0px)', duration: 0.8, ease: 'power3.out' })
    .to(check, { strokeDashoffset: 0, duration: 0.45, ease: 'power2.inOut' }, '-=0.3')
    .from($$('.mark__ray', pre), { scaleX: 0, opacity: 0, transformOrigin: '100% 50%', stagger: 0.08, duration: 0.5, ease: 'power3.out' }, '-=0.2')
    // 2. рядом выезжает название
    .to(word, { width: 'auto', opacity: 1, duration: 0.7, ease: 'expo.out' }, '-=0.15')
    // 3. фраза проявляется по словам
    .add(blurIn(words, 0.09), '-=0.2')
    // 4. всё растворяется, открывается первый экран
    .to('.intro__center', { opacity: 0, scale: 1.04, filter: 'blur(10px)', duration: 0.6, ease: 'power2.in' }, '+=0.55')
    .to(pre, { opacity: 0, duration: 0.6, ease: 'power2.out' }, '-=0.25')
    .add(heroIntro, '-=0.55');
}

/* ---------------- Прожектор в hero ---------------- */
function heroSpotlight() {
  const hero = $('[data-hero]');
  const lit = $('.layer--lit', hero ?? document);
  const glow = $('[data-glow]', hero ?? document);
  if (!hero || !lit || !glow) return;

  let tx = hero.clientWidth * 0.7;
  let ty = hero.clientHeight * 0.42;
  let cx = tx;
  let cy = ty;
  let lastMove = -1e9;
  let visible = true;
  let t = 0;

  hero.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return;
    const r = hero.getBoundingClientRect();
    tx = e.clientX - r.left;
    ty = e.clientY - r.top;
    lastMove = performance.now();
  });

  new IntersectionObserver(([entry]) => (visible = entry.isIntersecting)).observe(hero);

  const tick = () => {
    if (visible) {
      t += 0.008;
      if (performance.now() - lastMove > 2500) {
        const w = hero.clientWidth;
        const h = hero.clientHeight;
        const wide = w > 720;
        tx = w * ((wide ? 0.66 : 0.5) + (wide ? 0.22 : 0.32) * Math.sin(t * 1.1));
        ty = h * ((wide ? 0.42 : 0.3) + 0.16 * Math.sin(t * 1.7 + 1));
      }
      const k = reduce ? 1 : 0.09;
      cx += (tx - cx) * k;
      cy += (ty - cy) * k;
      const hr = hero.getBoundingClientRect();
      const lr = lit.getBoundingClientRect();
      lit.style.setProperty('--mx', `${cx + hr.left - lr.left}px`);
      lit.style.setProperty('--my', `${cy + hr.top - lr.top}px`);
      glow.style.setProperty('--gx', `${cx}px`);
      glow.style.setProperty('--gy', `${cy}px`);
    }
    if (!reduce) requestAnimationFrame(tick);
  };
  tick();

  if (!reduce) {
    gsap.to($$('.layer', hero), {
      yPercent: 14,
      ease: 'none',
      scrollTrigger: { trigger: hero, start: 'top top', end: 'bottom top', scrub: true },
    });
    gsap.to('.hero__content', {
      yPercent: -18,
      opacity: 0.2,
      ease: 'none',
      scrollTrigger: { trigger: hero, start: 'top top', end: 'bottom top', scrub: true },
    });
  }
}

/* ---------------- Манифест: слова «загораются» ---------------- */
function manifesto() {
  const words = $$('.manifesto .w');
  if (!words.length) return;
  if (reduce) return gsap.set(words, { opacity: 1 });
  gsap.to(words, {
    opacity: 1,
    stagger: 0.1,
    ease: 'none',
    scrollTrigger: { trigger: '.manifesto__text', start: 'top 82%', end: 'bottom 50%', scrub: 0.6 },
  });
}

/* ---------------- «Как это работает»: анимация продукта ---------------- */
function how() {
  const root = $('[data-how]');
  const stage = $('[data-stage]');
  if (!root || !stage) return;
  const scenes = $$('[data-scene]', stage);
  const steps = $$<HTMLButtonElement>('[data-step]', root);
  const fills = $$('[data-step-fill]', root);
  const caption = $('[data-how-title]', root)!;
  const cursor = $('[data-cursor]', stage)!;
  const DUR = 6.5;
  let sceneTl: gsap.core.Timeline | null = null;
  let progressTween: gsap.core.Tween | null = null;
  let visible = false;
  let started = false;

  const pos = (el: Element) => {
    const s = stage.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    return { x: r.left - s.left + r.width * 0.55, y: r.top - s.top + r.height * 0.55 };
  };
  const moveTo = (tl: gsap.core.Timeline, el: Element, at: string | number) =>
    tl.to(cursor, { x: () => pos(el).x, y: () => pos(el).y, opacity: 1, duration: 0.9, ease: 'power3.inOut' }, at);
  const click = (tl: gsap.core.Timeline, el: HTMLElement, at: string | number, onClick: () => void) => {
    tl.to(cursor, { scale: 0.82, duration: 0.1, transformOrigin: '20% 10%' }, at)
      .to(el, { scale: 0.96, duration: 0.1 }, '<')
      .add(onClick)
      .to([cursor, el], { scale: 1, duration: 0.2 });
  };
  const type = (tl: gsap.core.Timeline, el: HTMLElement, at: string | number, speed = 0.045) => {
    const full = el.dataset.type || '';
    const o = { n: 0 };
    const field = el.closest('.field');
    tl.add(() => field?.classList.add('is-typing'), at)
      .to(o, { n: full.length, duration: full.length * speed, ease: 'none', onUpdate: () => (el.textContent = full.slice(0, Math.round(o.n))) })
      .add(() => field?.classList.remove('is-typing'));
  };
  const resetBtn = (b: HTMLElement) => {
    if (!b.dataset.orig) b.dataset.orig = b.textContent || '';
    b.textContent = b.dataset.orig;
    b.classList.remove('is-done');
  };
  const doneBtn = (b: HTMLElement) => {
    b.textContent = b.dataset.doneText || '';
    b.classList.add('is-done');
  };

  const build: ((s: HTMLElement) => gsap.core.Timeline)[] = [
    // 1. Вакансия: печатаем роль и описание, появляются навыки, «Опубликовать»
    (s) => {
      const typers = $$('[data-type]', s);
      const chips = $$('[data-chip]', s);
      const btn = $('.fakebtn', s)!;
      typers.forEach((t) => (t.textContent = ''));
      resetBtn(btn);
      gsap.set(chips, { opacity: 0, scale: 0.6 });
      const tl = gsap.timeline();
      gsap.set(cursor, { x: pos(typers[0]).x + 40, y: pos(typers[0]).y + 60, opacity: 0 });
      moveTo(tl, typers[0], 0.2);
      type(tl, typers[0], '>');
      moveTo(tl, typers[1], '+=0.15');
      type(tl, typers[1], '>', 0.03);
      tl.to(chips, { opacity: 1, scale: 1, duration: 0.4, stagger: 0.12, ease: 'back.out(2)' }, '+=0.1');
      moveTo(tl, btn, '+=0.1');
      click(tl, btn, '>', () => doneBtn(btn));
      return tl;
    },
    // 2. Ссылка: копируем, кандидат отвечает на телефоне
    (s) => {
      const copyBtn = $('.linkcard .fakebtn', s)!;
      const phone = $('[data-hphone]', s)!;
      const opts = $$('[data-opt]', s);
      const bar = $('[data-pbar]', s)!;
      resetBtn(copyBtn);
      opts.forEach((o) => o.classList.remove('is-on'));
      gsap.set(phone, { opacity: 0, y: 40 });
      gsap.set(bar, { width: '28%' });
      const tl = gsap.timeline();
      gsap.set(cursor, { x: pos(copyBtn).x - 60, y: pos(copyBtn).y + 80, opacity: 0 });
      moveTo(tl, copyBtn, 0.2);
      click(tl, copyBtn, '>', () => doneBtn(copyBtn));
      tl.to(phone, { opacity: 1, y: 0, duration: 0.8, ease: 'power3.out' }, '+=0.2');
      moveTo(tl, opts[1], '-=0.2');
      click(tl, opts[1], '>', () => opts[1].classList.add('is-on'));
      tl.to(bar, { width: '31%', duration: 0.6 }, '+=0.2');
      tl.to(cursor, { opacity: 0, duration: 0.3 }, '+=0.3');
      return tl;
    },
    // 3. Оценка: заполняются баллы, процент досчитывается
    (s) => {
      const bars = $$('.sbar__track i', s);
      const num = $('[data-count-to]', s)!;
      const why = $('[data-why]', s)!;
      gsap.set(bars, { width: 0 });
      gsap.set(why, { opacity: 0, y: 10 });
      num.textContent = '0';
      const o = { v: 0 };
      const tl = gsap.timeline();
      tl.to(cursor, { opacity: 0, duration: 0.2 }, 0);
      bars.forEach((b, k) => tl.to(b, { width: `${b.dataset.w}%`, duration: 1, ease: 'power3.out' }, 0.3 + k * 0.25));
      tl.to(o, { v: Number(num.dataset.countTo), duration: 2, ease: 'power2.out', onUpdate: () => (num.textContent = String(Math.round(o.v))) }, 0.3);
      tl.to(why, { opacity: 1, y: 0, duration: 0.6, ease: 'power3.out' }, '>-0.2');
      return tl;
    },
    // 4. Решение: приглашаем лучшего на интервью
    (s) => {
      const rows = $$('[data-drow]', s);
      const btn = $('.fakebtn', s)!;
      const note = $('[data-note]', s)!;
      resetBtn(btn);
      gsap.set(rows, { opacity: 0, y: 12 });
      gsap.set(note, { opacity: 0 });
      const tl = gsap.timeline();
      tl.to(rows, { opacity: 1, y: 0, duration: 0.5, stagger: 0.12, ease: 'power3.out' }, 0.1);
      tl.set(cursor, { x: () => pos(btn).x - 120, y: () => pos(btn).y + 90, opacity: 0 }, 0.5);
      moveTo(tl, btn, 0.7);
      click(tl, btn, '>', () => doneBtn(btn));
      tl.to(note, { opacity: 1, duration: 0.6 }, '+=0.2');
      tl.to(cursor, { opacity: 0, duration: 0.3 }, '+=0.4');
      return tl;
    },
  ];

  function go(i: number) {
    sceneTl?.kill();
    progressTween?.kill();
    steps.forEach((s, k) => s.classList.toggle('is-on', k === i));
    fills.forEach((f, k) => gsap.set(f, { scaleX: k < i ? 1 : 0 }));
    scenes.forEach((sc, k) => {
      sc.classList.toggle('is-on', k === i);
      if (k === i && !reduce) gsap.fromTo(sc, { opacity: 0, scale: 0.98 }, { opacity: 1, scale: 1, duration: 0.5, ease: 'power2.out' });
    });
    caption.textContent = steps[i].dataset.title || '';
    if (!reduce) blurIn(splitWords(caption), 0.06);
    sceneTl = build[i](scenes[i]);
    if (reduce) {
      sceneTl.progress(1);
      gsap.set(cursor, { opacity: 0 });
      gsap.set(fills[i], { scaleX: 1 });
      return;
    }
    progressTween = gsap.fromTo(fills[i], { scaleX: 0 }, { scaleX: 1, duration: DUR, ease: 'none', onComplete: () => go((i + 1) % scenes.length) });
    if (!visible) {
      sceneTl.pause();
      progressTween.pause();
    }
  }

  steps.forEach((s, k) => s.addEventListener('click', () => go(k)));
  new IntersectionObserver(
    ([e]) => {
      visible = e.isIntersecting;
      if (visible && !started) {
        started = true;
        go(0);
        return;
      }
      if (visible) {
        sceneTl?.resume();
        progressTween?.resume();
      } else {
        sceneTl?.pause();
        progressTween?.pause();
      }
    },
    { threshold: 0.35 },
  ).observe(stage);
}

/* ---------------- Переход между блоками: блок раскрывается из скруглённой карточки ---------------- */
function curtains() {
  if (reduce) return;
  $$('main > section:not(.hero)').forEach((sec) => {
    gsap.fromTo(
      sec,
      { clipPath: 'inset(0% 6% 0% 6% round 64px)' },
      {
        clipPath: 'inset(0% 0% 0% 0% round 0px)',
        ease: 'power2.out',
        scrollTrigger: { trigger: sec, start: 'top bottom', end: 'top 30%', scrub: 0.4 },
      },
    );
  });
}

/* ---------------- «Знакомо?»: карточки наезжают друг на друга ---------------- */
function painStack() {
  const cards = $$('[data-pcard]');
  if (!cards.length) return;
  // если карточка выше экрана (маленький телефон, низкое окно) — стопку не склеиваем, иначе низ карточки не прочитать
  const stack = $('[data-pstack]');
  const fit = () => {
    if (!stack) return;
    stack.classList.remove('pstack--flat');
    const top = parseFloat(getComputedStyle(cards[0]).top) || 90;
    // на телефоне и планшете — обычные блоки друг под другом; наезд карточек — только на компьютере
    const narrow = window.innerWidth <= 860;
    const tooTall = cards.some((c) => c.offsetHeight > window.innerHeight - top - 16);
    stack.classList.toggle('pstack--flat', narrow || tooTall);
  };
  fit();
  let rt: number | undefined;
  let lastW = window.innerWidth;
  window.addEventListener('resize', () => {
    // реагируем только на смену ширины (поворот, окно), а не на прячущуюся адресную строку
    if (Math.abs(window.innerWidth - lastW) < 2) return;
    lastW = window.innerWidth;
    clearTimeout(rt);
    rt = window.setTimeout(() => {
      fit();
      ScrollTrigger.refresh();
    }, 200);
  });
  if (!reduce) {
    cards.forEach((card, i) => {
      const next = cards[i + 1];
      if (!next) return;
      gsap.to(card, {
        scale: 0.9,
        filter: 'brightness(0.7)',
        ease: 'none',
        scrollTrigger: { trigger: next, start: 'top bottom', end: 'top 30%', scrub: true },
      });
    });
  }
}

/* ---------------- «Три режима»: горизонтальная лента с защёлкиванием ---------------- */
function modesScroll() {
  const sec = $('[data-hscroll]');
  const track = $('[data-htrack]');
  if (!sec || !track || reduce) return;
  const panels = $$('[data-panel]', track);
  const counter = $('[data-hcount]', sec);
  const bar = $('[data-hbar]', sec);
  const mm = gsap.matchMedia();
  // горизонтальная лента — только там, где панель целиком помещается по высоте
  mm.add('(min-width: 1100px) and (min-height: 680px)', () => {
    sec.classList.add('is-h');
    const dist = () => track.scrollWidth - window.innerWidth;
    const steps = panels.length - 1;
    // на каждую панель — примерно экран прокрутки, чтобы успеть прочитать
    const length = () => Math.max(dist(), steps * window.innerHeight * 1.1);
    const tween = gsap.to(track, {
      x: () => -dist(),
      ease: 'none',
      scrollTrigger: {
        trigger: sec,
        start: 'top top',
        end: () => '+=' + length(),
        pin: true,
        scrub: 1.2, // лента мягко догоняет прокрутку — без рывков и защёлкиваний
        invalidateOnRefresh: true,
        onUpdate: (self) => {
          const idx = Math.round(self.progress * (panels.length - 1));
          if (counter) counter.textContent = String(idx + 1).padStart(2, '0');
          if (bar) bar.style.transform = `scaleX(${(idx + 1) / panels.length})`;
        },
      },
    });
    // панели мягко «проявляются» при въезде
    panels.slice(1).forEach((p) =>
      gsap.fromTo(
        p,
        { opacity: 0.55, scale: 0.96 },
        { opacity: 1, scale: 1, ease: 'none', scrollTrigger: { trigger: p, containerAnimation: tween, start: 'left 95%', end: 'left 45%', scrub: true } },
      ),
    );
    return () => sec.classList.remove('is-h');
  });
}

/* ---------------- Появление блоков ---------------- */
function reveals() {
  const els = $$('[data-reveal]');
  if (reduce) return gsap.set(els, { opacity: 1, y: 0 });
  // IntersectionObserver вместо ScrollTrigger: не зависит от заранее посчитанных позиций,
  // поэтому блоки не «застревают» невидимыми, если высота страницы изменилась после загрузки (шрифты, картинки, телефоны)
  let queue: Element[] = [];
  let timer = 0;
  const flush = () => {
    gsap.to(queue, { opacity: 1, y: 0, duration: 1, stagger: 0.09, ease: 'power3.out' });
    queue = [];
    timer = 0;
  };
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting && e.boundingClientRect.top > 0) return;
        io.unobserve(e.target);
        queue.push(e.target);
      });
      if (queue.length && !timer) timer = window.setTimeout(flush, 30);
    },
    { rootMargin: '0px 0px -12% 0px' },
  );
  els.forEach((el) => io.observe(el));
}

/* ---------------- Подсветка карточек за курсором ---------------- */
function glowCards() {
  $$('[data-glow-card]').forEach((card) =>
    card.addEventListener('pointermove', (e) => {
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${e.clientX - r.left}px`);
      card.style.setProperty('--my', `${e.clientY - r.top}px`);
    }),
  );
}

/* ---------------- Магнитные кнопки ---------------- */
function magnetic() {
  if (!finePointer || reduce) return;
  $$('[data-magnetic]').forEach((el) => {
    el.addEventListener('pointermove', (e) => {
      const r = el.getBoundingClientRect();
      const dx = e.clientX - (r.left + r.width / 2);
      const dy = e.clientY - (r.top + r.height / 2);
      gsap.to(el, { x: dx * 0.22, y: dy * 0.35, duration: 0.4, ease: 'power3.out' });
    });
    el.addEventListener('pointerleave', () => gsap.to(el, { x: 0, y: 0, duration: 0.8, ease: 'elastic.out(1, 0.4)' }));
  });
}

/* ---------------- Team Builder ---------------- */
function teamBuilder() {
  const root = $('[data-team]');
  if (!root) return;
  const variants: number[][] = JSON.parse(root.dataset.variants || '[]');
  const summaries: { avg: number; coverage: number; weakest: string }[] = JSON.parse(root.dataset.summaries || '[]');
  const tabs = $$<HTMLButtonElement>('[data-variant]', root);
  const cells = $$('.cell', root);
  const statAvg = $('[data-stat="avg"]', root);
  const statCov = $('[data-stat="coverage"]', root);
  const statWeak = $('[data-stat="weakest"]', root);
  let current = 0;
  let auto: number | undefined;

  const animateNumber = (el: HTMLElement | null, to: number) => {
    if (!el) return;
    const from = parseInt(el.textContent || '0', 10) || 0;
    const o = { v: from };
    gsap.to(o, { v: to, duration: 0.8, ease: 'power2.out', onUpdate: () => (el.textContent = `${Math.round(o.v)}%`) });
  };

  const apply = (i: number) => {
    current = i;
    tabs.forEach((t, k) => {
      t.classList.toggle('active', k === i);
      t.setAttribute('aria-selected', String(k === i));
    });
    cells.forEach((c) => c.classList.remove('is-picked'));
    variants[i]?.forEach((cand, role) => {
      const cell = $(`[data-cell="${cand}-${role}"]`, root);
      if (!cell) return;
      cell.classList.add('is-picked');
      if (!reduce) gsap.fromTo(cell, { scale: 0.7 }, { scale: 1, duration: 0.6, ease: 'back.out(2)', delay: role * 0.06 });
    });
    const s = summaries[i];
    if (s) {
      animateNumber(statAvg, s.avg);
      animateNumber(statCov, s.coverage);
      if (statWeak) statWeak.textContent = s.weakest;
    }
  };

  tabs.forEach((t, i) =>
    t.addEventListener('click', () => {
      window.clearInterval(auto);
      auto = undefined;
      apply(i);
    }),
  );

  if (reduce) return;
  cells.forEach((c) => c.classList.remove('is-picked'));
  gsap.set(cells, { opacity: 0, scale: 0.6 });
  ScrollTrigger.create({
    trigger: root.querySelector('.matrix') as Element,
    start: 'top 75%',
    once: true,
    onEnter: () => {
      const beam = $('[data-beam]', root);
      const matrix = $('.matrix', root)!;
      const tl = gsap.timeline();
      tl.to(beam, { x: matrix.clientWidth + 20, duration: 1.4, ease: 'power2.inOut' })
        .to(cells, { opacity: 1, scale: 1, duration: 0.5, ease: 'power3.out', stagger: { grid: 'auto', from: 'start', axis: 'x', amount: 0.9 } }, 0.1)
        .add(() => apply(0), '-=0.1');
      auto = window.setInterval(() => apply((current + 1) % variants.length), 4200);
    },
  });
}

/* ---------------- Счётчики ---------------- */
function counters() {
  $$('[data-count]').forEach((el) => {
    const to = Number(el.dataset.count);
    if (reduce || !to) return;
    const o = { v: 0 };
    el.textContent = '0';
    ScrollTrigger.create({
      trigger: el,
      start: 'top 90%',
      once: true,
      onEnter: () => gsap.to(o, { v: to, duration: 1.6, ease: 'power2.out', onUpdate: () => (el.textContent = String(Math.round(o.v))) }),
    });
  });
}

/* ---------------- Телефон с анкетой (блок «Для кандидата») ---------------- */
function phone() {
  const ph = $('[data-phone]');
  if (!ph || reduce) return;
  const opts = $$('.opt', ph);
  const next = $('[data-phone-next]', ph);
  const bar = $('[data-phone-bar]', ph);
  let n = 0;
  const tl = gsap.timeline({ repeat: -1, paused: true, repeatDelay: 0.4 });
  tl.call(() => {
    opts.forEach((o) => o.classList.remove('is-on'));
    next?.classList.remove('is-ready');
    if (bar) bar.style.width = `${29 + (n % 3) * 4}%`;
  })
    .call(() => opts[(n + 1) % opts.length].classList.add('is-on'), [], 1.1)
    .call(() => next?.classList.add('is-ready'), [], 1.6)
    .call(() => {
      if (bar) bar.style.width = `${33 + (n % 3) * 4}%`;
      n++;
    }, [], 2.6)
    .to({}, { duration: 0.6 });
  ScrollTrigger.create({ trigger: ph, start: 'top bottom', end: 'bottom top', onToggle: (s) => (s.isActive ? tl.play() : tl.pause()) });
  gsap.to(ph, { rotate: 2, y: -30, ease: 'none', scrollTrigger: { trigger: ph, start: 'top bottom', end: 'bottom top', scrub: true } });
}

/* ---------------- Форма заявки ---------------- */
function form() {
  const f = $<HTMLFormElement>('[data-form]');
  if (!f) return;
  const thanks = $('[data-thanks]', f);
  const errBox = $('[data-form-error]', f);
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    let ok = true;
    $$<HTMLInputElement>('input[required]', f).forEach((inp) => {
      const valid = inp.value.trim() !== '' && (inp.type !== 'email' || /.+@.+\..+/.test(inp.value));
      inp.classList.toggle('is-invalid', !valid);
      if (!valid) ok = false;
    });
    if (!ok) return;
    const fd = new FormData(f);
    const btn = $<HTMLButtonElement>('button[type=submit]', f);
    if (btn) btn.disabled = true;
    if (errBox) errBox.hidden = true;
    try {
      const res = await fetch(`${f.dataset.api}/api/public/leads`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: fd.get('name'), company: fd.get('company'), email: fd.get('email'), team_size: fd.get('size'), language: f.dataset.lang }),
      });
      if (!res.ok) throw new Error(String(res.status));
      f.reset();
      if (thanks) thanks.hidden = false;
    } catch {
      if (errBox) {
        errBox.textContent =
          f.dataset.lang === 'en' ? 'Could not send. Please try again later.'
          : f.dataset.lang === 'id' ? 'Gagal mengirim. Silakan coba lagi nanti.'
          : 'Не удалось отправить. Попробуйте позже.';
        errBox.hidden = false;
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });
}

/* ---------------- Фото-фоны «Light»: свет проявляет цвет, за курсором и сам по лицам; параллакс ---------------- */
function photoBgs() {
  const bgs = $$<HTMLElement>('[data-pbg]');
  if (!bgs.length || reduce) return;
  const fine = window.matchMedia('(pointer: fine)').matches;
  bgs.forEach((bg) => {
    const media = $('[data-pbg-media]', bg);
    const sec = bg.closest('section');
    if (!media || !sec) return;
    let points: [number, number][] = [];
    try {
      points = JSON.parse(bg.dataset.points || '[]');
    } catch {
      points = [[55, 30]];
    }
    const radius = () => Math.min(380, Math.max(150, bg.clientWidth * 0.2));
    // параллакс
    gsap.fromTo(media, { yPercent: -5 }, { yPercent: 5, ease: 'none', scrollTrigger: { trigger: bg, start: 'top bottom', end: 'bottom top', scrub: true } });
    // свет сам переходит от лица к лицу
    const idle = gsap.timeline({ repeat: -1, paused: true });
    points.forEach((_, i) => {
      const [nx, ny] = points[(i + 1) % points.length];
      idle.to(bg, { '--mx': `${nx}%`, '--my': `${ny}%`, duration: 3, ease: 'sine.inOut' }, '+=1.6');
    });
    let lit = false;
    let follow = false;
    new IntersectionObserver(
      (entries) => {
        const vis = entries[0].isIntersecting;
        if (vis && !lit) {
          lit = true;
          gsap.to(bg, { '--r': `${radius()}px`, duration: 1.8, ease: 'power3.out', delay: 0.2 });
        }
        if (vis && !follow) idle.play();
        if (!vis) idle.pause();
      },
      { threshold: 0.2 },
    ).observe(bg);
    window.addEventListener('resize', () => lit && gsap.set(bg, { '--r': `${radius()}px` }));
    if (!fine) return;
    // на компьютере свет следует за курсором, пока он над фото
    sec.addEventListener('pointermove', (e) => {
      const r = bg.getBoundingClientRect();
      if (e.clientY < r.top || e.clientY > r.bottom) {
        if (follow) {
          follow = false;
          idle.play();
        }
        return;
      }
      if (!follow) {
        follow = true;
        idle.pause();
      }
      gsap.to(bg, { '--mx': `${((e.clientX - r.left) / r.width) * 100}%`, '--my': `${((e.clientY - r.top) / r.height) * 100}%`, duration: 0.7, ease: 'power3.out', overwrite: 'auto' });
    });
    sec.addEventListener('pointerleave', () => {
      follow = false;
      idle.play();
    });
  });
}

/* ---------------- Запуск ---------------- */
initConsent();
runPreloader();
heroSpotlight();
manifesto();
how();
curtains();
painStack();
photoBgs();
modesScroll();
reveals();
glowCards();
magnetic();
teamBuilder();
counters();
phone();
form();

document.fonts?.ready.then(() => ScrollTrigger.refresh());
window.addEventListener('load', () => ScrollTrigger.refresh());
