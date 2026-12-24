// 대장장이 기획서: 강화 단계별 누적 런 수(3.5) 그래프. 값은 3.4 표에서 읽으므로 따로 고칠 것이 없다
(function () {
  const canvas = document.getElementById('upgradeChart');
  const table = document.querySelector('[data-x="up.rows"]');
  if (!canvas || !table || !window.Chart) return;
  const num = (cell) => Number(cell.textContent.replace(/,/g, ''));
  const rows = [...table.rows].map((r) => ({ x: num(r.cells[0]), y: num(r.cells[6]), rate: r.cells[2].textContent, cost: r.cells[3].textContent }));
  const MARKS = [5, 10, 20, 30];
  let chart;

  function draw() {
    const css = getComputedStyle(document.documentElement);
    const c = (name) => css.getPropertyValue(name).trim();
    const family = getComputedStyle(document.body).fontFamily;
    if (chart) chart.destroy();
    Chart.defaults.color = c('--muted');
    Chart.defaults.font.family = family;
    Chart.defaults.font.size = 13;
    const labels = {
      id: 'labels',
      afterDatasetsDraw(plot) {
        const ctx = plot.ctx;
        ctx.save();
        ctx.font = `600 13px ${family}`;
        ctx.fillStyle = c('--text');
        ctx.textAlign = 'right';
        plot.getDatasetMeta(0).data.forEach((point, i) => {
          if (MARKS.includes(rows[i].x)) ctx.fillText(`+${rows[i].x} ${rows[i].y.toFixed(1)}런`, point.x - 8, point.y - 9);
        });
        ctx.restore();
      },
    };
    chart = new Chart(canvas, {
      type: 'line',
      plugins: [labels],
      data: { datasets: [{
        data: rows, borderColor: c('--blue'), backgroundColor: c('--blue'), borderWidth: 2, clip: false,
        pointRadius: rows.map((r) => MARKS.includes(r.x) ? 4.5 : 0), pointHoverRadius: 6, pointBorderColor: c('--surface'), pointBorderWidth: 2,
      }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        layout: { padding: { top: 26, right: 8 } },
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { displayColors: false, callbacks: { title: ([p]) => `+${p.raw.x}`, label: (p) => [`누적 ${p.raw.y.toFixed(1)}런`, `성공 확률 ${p.raw.rate}, 비용 ${p.raw.cost}소울`] } },
        },
        scales: {
          x: { type: 'linear', min: 0, max: rows.length, title: { display: true, text: '강화 단계' }, grid: { display: false }, border: { display: false }, ticks: { stepSize: 5, callback: (n) => `+${n}` } },
          y: { beginAtZero: true, title: { display: true, text: '누적 런 수' }, grid: { color: c('--line-soft') }, border: { display: false }, ticks: { maxTicksLimit: 6 } },
        },
      },
    });
  }
  draw();
  addEventListener('gdd-theme', draw);
})();
