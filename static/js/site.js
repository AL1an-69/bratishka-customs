const header = document.querySelector('.header');

for (const menu of header.querySelectorAll('details')) {
  menu.addEventListener('click', (event) => {
    if (event.target.closest('a')) menu.open = false;
  });
  menu.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
  document.addEventListener('click', (event) => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
}

function playIntro() {
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  if (location.hash || motion.matches) return;

  const video = document.querySelector('.intro');
  const site = document.querySelector('#site');
  let finished = false;
  let stallTimeout;
  const watchdog = setTimeout(finish, 12000);

  function finish() {
    if (finished) return;
    finished = true;
    clearTimeout(watchdog);
    clearTimeout(stallTimeout);
    video.pause();
    document.body.classList.remove('intro-active');
    site.inert = false;
    window.removeEventListener('hashchange', finish);
    motion.removeEventListener('change', onMotionChange);
    setTimeout(() => {
      video.hidden = true;
      video.removeAttribute('src');
      video.load();
    }, motion.matches ? 0 : 550);
  }

  function onMotionChange(event) {
    if (event.matches) finish();
  }

  function startStallTimer() {
    if (finished || stallTimeout !== undefined) return;
    stallTimeout = setTimeout(finish, 3000);
  }

  video.addEventListener('click', finish, { once: true });
  video.addEventListener('ended', finish, { once: true });
  video.addEventListener('error', finish, { once: true });
  video.addEventListener('waiting', startStallTimer);
  video.addEventListener('playing', () => {
    clearTimeout(stallTimeout);
    stallTimeout = undefined;
  });
  window.addEventListener('hashchange', finish);
  motion.addEventListener('change', onMotionChange);
  video.hidden = false;
  site.inert = true;
  document.body.classList.add('intro-active');
  startStallTimer();
  video.muted = true;
  video.src = video.dataset.source;
  video.play().catch(finish);
}
playIntro();

const strip = document.querySelector('.marquee');
const stripVideo = strip.querySelector('video');
const stripToggle = strip.querySelector('button');
const stripMotion = matchMedia('(prefers-reduced-motion: reduce)');
let stripVisible = false;
let stripPaused = false;

function updateStrip() {
  if (!stripVisible || stripPaused || stripMotion.matches) {
    stripVideo.pause();
    return;
  }
  if (!stripVideo.getAttribute('src')) {
    stripVideo.muted = true;
    stripVideo.src = stripVideo.dataset.source;
  }
  stripVideo.play().catch(() => {
    strip.classList.remove('is-playing');
    stripVideo.hidden = true;
    stripToggle.hidden = true;
  });
}

stripVideo.addEventListener('playing', () => {
  stripVideo.hidden = false;
  stripToggle.hidden = false;
  strip.classList.add('is-playing');
});
stripToggle.addEventListener('click', () => {
  stripPaused = !stripPaused;
  stripToggle.setAttribute('aria-label', stripPaused ? 'Продолжить видео' : 'Пауза видео');
  updateStrip();
});
stripMotion.addEventListener('change', updateStrip);
new IntersectionObserver(([entry]) => {
  stripVisible = entry.isIntersecting;
  updateStrip();
}).observe(strip);

let activeWork = null;
const workMotion = matchMedia('(prefers-reduced-motion: reduce)');

for (const card of document.querySelectorAll('.work-media')) {
  const video = card.querySelector('video');
  const button = card.querySelector('button');
  const caption = card.closest('figure').querySelector('figcaption');
  const title = caption.querySelector('img')?.alt ?? caption.textContent.trim();
  button.hidden = false;

  function stop() {
    if (activeWork !== stop) return;
    activeWork = null;
    video.pause();
    if (video.readyState) video.currentTime = 0;
    card.classList.remove('is-playing');
    button.setAttribute('aria-label', `Воспроизвести видео: ${title}`);
  }

  function start() {
    if (activeWork === stop) return;
    activeWork?.();
    activeWork = stop;
    video.muted = true;
    if (!video.getAttribute('src')) video.src = video.dataset.source;
    video.play().catch(stop);
  }

  video.addEventListener('playing', () => {
    if (activeWork !== stop) return;
    card.classList.add('is-playing');
    button.setAttribute('aria-label', `Остановить видео: ${title}`);
  });
  video.addEventListener('error', stop);
  button.addEventListener('click', () => activeWork === stop ? stop() : start());
  card.addEventListener('pointerenter', (event) => {
    if (event.pointerType === 'mouse' && !workMotion.matches) start();
  });
  card.addEventListener('pointerleave', (event) => {
    if (event.pointerType === 'mouse') stop();
  });
  button.addEventListener('blur', stop);
}

const finaleHeading = document.querySelector('.finale h2');
const finaleMarks = document.querySelector('.finale-marks');

if ('IntersectionObserver' in window) {
  finaleHeading.classList.add('reveal-pending');
  finaleMarks.classList.add('is-pending');
  const finaleObserver = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    finaleObserver.disconnect();
    finaleHeading.classList.replace('reveal-pending', 'reveal-enter');
    finaleMarks.classList.replace('is-pending', 'is-visible');
  }, { threshold: 0.5 });
  finaleObserver.observe(finaleHeading);
}

const driftCTA = document.querySelector('.drift-cta');
const driftVideo = driftCTA.querySelector('video');
const driftMotion = matchMedia('(prefers-reduced-motion: reduce)');
let driftVisible = false;

function updateDriftVideo() {
  if (!driftVisible || driftMotion.matches) {
    driftVideo.pause();
    return;
  }
  if (!driftVideo.getAttribute('src')) driftVideo.src = driftVideo.dataset.source;
  driftVideo.play().catch(() => {});
}

new IntersectionObserver(([entry]) => {
  driftVisible = entry.isIntersecting;
  updateDriftVideo();
}).observe(driftCTA);
driftMotion.addEventListener('change', updateDriftVideo);
