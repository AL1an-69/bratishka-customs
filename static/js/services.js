const hoverPointer = matchMedia('(hover: hover) and (pointer: fine)');

for (const button of document.querySelectorAll('.service-card-toggle')) {
  button.addEventListener('click', (event) => {
    if (hoverPointer.matches && event.detail > 0 && event.pointerType !== 'touch') return;
    button.setAttribute('aria-pressed', String(button.getAttribute('aria-pressed') !== 'true'));
  });
}

const videos = document.querySelectorAll('.service-front video');
const motion = matchMedia('(prefers-reduced-motion: reduce)');

function updateServiceVideo() {
  for (const video of videos) {
    if (motion.matches) {
      video.pause();
    } else {
      video.play().catch(() => {});
    }
  }
}

motion.addEventListener('change', updateServiceVideo);
updateServiceVideo();
