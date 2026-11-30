if ('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  const revealTargets = document.querySelectorAll(
    'main .split > *, .work-grid > figure, .section-heading, main .tiles > section, ' +
    '.car-listing, .service-card, .service-secondary > article, .parts h2, .parts-note, .part-card'
  );
  const revealObserver = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.replace('reveal-pending', 'reveal-enter');
      revealObserver.unobserve(entry.target);
    }
  }, { rootMargin: "0px 0px -12% 0px", threshold: 0.08 });

  for (const target of revealTargets) {
    if (target.getBoundingClientRect().top < window.innerHeight) continue;
    target.classList.add('reveal-pending');
    revealObserver.observe(target);
  }
}
