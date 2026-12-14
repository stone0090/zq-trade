(() => {
  'use strict';
  const list = document.querySelector('.wb-list');
  const current = list?.querySelector('[aria-current="true"]');
  if (current) {
    const top = list.getBoundingClientRect().top + list.clientTop;
    const bottom = top + list.clientHeight;
    const item = current.getBoundingClientRect();
    if (item.top < top) list.scrollTop += item.top - top;
    else if (item.bottom > bottom) list.scrollTop += item.bottom - bottom;
  }

  const bars = JSON.parse(document.getElementById('wb-bars')?.textContent || '[]');
  if (!bars.length) return;

  function readBand(value) {
    if (!value) return null;
    try {
      const pair = JSON.parse(value);
      if (Array.isArray(pair) && pair.length === 2 && pair.every(Number.isFinite)) {
        return pair.sort((a, b) => a - b);
      }
    } catch { /* Ignore an invalid optional overlay. */ }
    return null;
  }

  const charts = Array.from(document.querySelectorAll('canvas[data-wb-chart]'), canvas => ({
    canvas, entry: Number(canvas.dataset.entry), band: readBand(canvas.dataset.band),
  }));
  const bounds = charts.flatMap(chart => chart.band || []);
  const low = Math.min(...bars.map(b => b.Low), ...bounds);
  const high = Math.max(...bars.map(b => b.High), ...bounds);
  const pad = (high - low || Math.abs(low) || 1) * 0.05;
  const span = high - low + 2 * pad;
  const digits = Math.min(8, Math.max(2, Math.ceil(-Math.log10(span / 40))));
  let selected = bars.length - 1;

  function draw(chart) {
    const {canvas, entry, band} = chart;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.font = '11px monospace';
    const right = Math.max(1, width - ctx.measureText((high + pad).toFixed(digits)).width - 10);
    const bottom = height - 24;
    const step = right / bars.length;
    chart.step = step;
    const x = i => (i + 0.5) * step;
    const y = price => 10 + (high + pad - price) / span * (bottom - 10);
    function line(x1, y1, x2, y2, color) {
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }

    ctx.fillStyle = '#475569';
    for (let i = 0; i <= 4; i++) {
      const price = high + pad - span * i / 4;
      line(0, y(price), right, y(price), '#e2e8f0');
      ctx.fillText(price.toFixed(digits), right + 5, y(price) + 4);
    }
    const ticks = Math.min(bars.length, Math.max(1, Math.floor(right / 100)));
    for (let i = 0; i < ticks; i++) {
      const index = Math.round(i * (bars.length - 1) / Math.max(1, ticks - 1));
      const label = String(bars[index].time).replace('T', ' ').slice(0, 16);
      const left = Math.max(0, Math.min(x(index) - 48, right - 96));
      ctx.fillText(label, left, height - 6, 96);
    }
    if (band) {
      ctx.fillStyle = 'rgba(245,158,11,0.24)';
      ctx.fillRect(0, y(band[1]), right, Math.max(1, y(band[0]) - y(band[1])));
    }
    const body = Math.max(1, Math.min(12, step * 0.72));
    bars.forEach(({Open, High, Low, Close}, i) => {
      ctx.fillStyle = Close >= Open ? '#dc2626' : '#059669';
      line(x(i), y(High), x(i), y(Low), ctx.fillStyle);
      ctx.fillRect(x(i) - body / 2, y(Math.max(Open, Close)), body, Math.max(1, Math.abs(y(Open) - y(Close))));
    });
    line(x(selected), 10, x(selected), bottom, '#2563eb');
    if (Number.isInteger(entry) && entry >= 1 && entry <= bars.length) {
      ctx.setLineDash([5, 3]);
      line(x(entry - 1), 10, x(entry - 1), bottom, '#9333ea');
    }
    const b = bars[selected];
    canvas.nextElementSibling.textContent =
      `K${selected + 1} · ${b.time} · 开 ${b.Open} 高 ${b.High} 低 ${b.Low} 收 ${b.Close}`;
  }

  function select(index) {
    const next = Math.max(0, Math.min(bars.length - 1, index));
    if (next === selected) return;
    selected = next;
    charts.forEach(draw);
  }

  const observer = new ResizeObserver(() => charts.forEach(draw));
  for (const chart of charts) {
    const {canvas} = chart;
    canvas.style.touchAction = 'pan-y';
    const point = event => select(Math.floor((event.clientX - canvas.getBoundingClientRect().left) / chart.step));
    canvas.addEventListener('pointerdown', point);
    canvas.addEventListener('pointermove', point);
    canvas.addEventListener('keydown', event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      event.preventDefault();
      select(selected + (event.key === 'ArrowLeft' ? -1 : 1));
    });
    draw(chart);
    observer.observe(canvas);
  }
})();
