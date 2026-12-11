(() => {
  const selector = '[data-gt-chart-view]';
  const requests = new WeakMap();
  let crosshairLink;

  function hideCrosshair() {
    crosshairLink?.removeAttribute('data-chart-crosshair');
    crosshairLink = undefined;
  }

  function moveCrosshair(event) {
    const image = event.target;
    const link = image.parentElement;
    const frame = link?.closest('[data-gt-chart-frame]');
    if (event.pointerType === 'touch' || !(image instanceof HTMLImageElement) ||
        !link?.hasAttribute('data-gt-chart-link') || !image.naturalWidth ||
        (frame && frame.dataset.chartState !== 'ready')) {
      hideCrosshair();
      return;
    }

    let {left, top, width, height} = image.getBoundingClientRect();
    const {objectFit, objectPosition} = getComputedStyle(image);
    if (objectFit === 'contain') {
      const scale = Math.min(width / image.naturalWidth, height / image.naturalHeight);
      const fittedWidth = image.naturalWidth * scale;
      const fittedHeight = image.naturalHeight * scale;
      const [x, y] = objectPosition.split(' ');
      left += (width - fittedWidth) * parseFloat(x) / 100;
      top += (height - fittedHeight) * parseFloat(y) / 100;
      width = fittedWidth;
      height = fittedHeight;
    }

    const {clientX, clientY} = event;
    if (clientX < left || clientX >= left + width || clientY < top || clientY >= top + height) {
      hideCrosshair();
      return;
    }
    if (crosshairLink !== link) hideCrosshair();
    const linkBounds = link.getBoundingClientRect();
    link.style.setProperty('--chart-image-left', (left - linkBounds.left) + 'px');
    link.style.setProperty('--chart-image-top', (top - linkBounds.top) + 'px');
    link.style.setProperty('--chart-image-width', width + 'px');
    link.style.setProperty('--chart-image-height', height + 'px');
    link.style.setProperty('--chart-crosshair-x', (clientX - linkBounds.left) + 'px');
    link.style.setProperty('--chart-crosshair-y', (clientY - linkBounds.top) + 'px');
    crosshairLink = link;
    link.setAttribute('data-chart-crosshair', '');
  }

  function setLoadState(panel, state) {
    if (crosshairLink && panel.contains(crosshairLink)) hideCrosshair();
    panel.querySelector('[data-gt-chart-frame]').dataset.chartState = state;
    panel.querySelector('[data-gt-chart-link]').setAttribute('aria-busy', String(state === 'loading'));
    panel.querySelector('[data-gt-chart-loading]').hidden = state !== 'loading';
    panel.querySelector('[data-gt-chart-error]').hidden = state !== 'error';
  }

  function loadChart(panel, url, marked) {
    if (requests.get(panel)?.url === url) return;
    const frame = panel.querySelector('[data-gt-chart-frame]');
    const link = panel.querySelector('[data-gt-chart-link]');
    const displayed = panel.querySelector('[data-gt-chart-image]');
    const existing = displayed.getAttribute('src') === url;
    const image = existing ? displayed : new Image();
    const request = { url };
    requests.set(panel, request);
    image.alt = marked ? '六维标注 K 线图' : '冻结行情裸图';

    function ready() {
      if (requests.get(panel) !== request) return;
      requests.delete(panel);
      if (!existing) displayed.replaceWith(image);
      link.href = url;
      frame.dataset.chartReady = '';
      setLoadState(panel, 'ready');
    }

    function failed() {
      if (requests.get(panel) !== request) return;
      requests.delete(panel);
      if (marked) {
        panel.dataset.view = 'blind';
        panel.querySelector('[data-gt-chart-status]').textContent = '标注图暂不可用';
        render(panel);
      } else {
        setLoadState(panel, 'error');
      }
    }

    if (existing && image.complete) {
      if (image.naturalWidth) ready();
      else failed();
      return;
    }
    setLoadState(panel, 'loading');
    image.onload = ready;
    image.onerror = failed;
    if (!existing) {
      image.dataset.gtChartImage = '';
      image.decoding = 'async';
      image.src = url;
    }
  }

  function render(panel) {
    const annotated = panel.dataset.ratingUrl;
    const marked = Boolean(annotated && panel.dataset.view === 'rating');
    const url = marked ? annotated : panel.dataset.bareUrl;
    const controls = panel.querySelector('[data-gt-chart-options]');
    controls.hidden = !annotated;
    controls.style.display = annotated ? '' : 'none';
    for (const button of controls.querySelectorAll('[data-chart-mode]')) {
      const active = button.dataset.chartMode === (marked ? 'rating' : 'blind');
      button.setAttribute('aria-pressed', String(active));
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
    }
    loadChart(panel, url, marked);
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-chart-mode]');
    const panel = button?.closest(selector);
    if (!panel) return;
    panel.dataset.view = button.dataset.chartMode;
    panel.querySelector('[data-gt-chart-status]').textContent = '';
    render(panel);
  });

  function init() {
    const chart = document.getElementById('chart-area');
    if (chart) {
      chart.addEventListener('pointermove', moveCrosshair);
      chart.addEventListener('pointerout', hideCrosshair);
      chart.addEventListener('pointercancel', hideCrosshair);
      window.addEventListener('scroll', hideCrosshair, {capture: true, passive: true});
      window.addEventListener('resize', hideCrosshair);
      window.addEventListener('blur', hideCrosshair);
    }
    for (const panel of document.querySelectorAll(selector)) render(panel);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.GtChartView = {
    setUrls(panel, bare, annotated) {
      if (panel.dataset.bareUrl === bare && panel.dataset.ratingUrl === annotated) return;
      panel.dataset.bareUrl = bare;
      panel.dataset.ratingUrl = annotated;
      panel.querySelector('[data-gt-chart-status]').textContent = '';
      render(panel);
    },
  };
})();
