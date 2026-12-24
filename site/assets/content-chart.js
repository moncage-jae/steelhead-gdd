// 콘텐츠 기획서: 성장 곡선(8.10)과 챕터 난이도(12.7) 그래프
(function () {
  if (!window.Chart || !window.GDD_DATA) return;
  // 구간 비용(8.10 표)의 큰 쪽을 더한 누적 소울과, 지점마다 1.4배씩 오르는 성능
  const STEPS = [['시작', 0], ['분화', 1820], ['1차 핵심', 1480], ['2차 핵심', 2200], ['3차 핵심', 2920], ['최종', 3480]];
  let soul = 0;
  const growth = STEPS.map(([name, cost], i) => ({ name, x: (soul += cost), y: 1.4 ** i }));
  const CHAPTERS = [0, 1, 2, 3, 4];
  const RATE = window.GDD_DATA.player; // 챕터 배율은 전투수치.xlsx 에서 온다
  const times = (n) => '×' + Number(n.toFixed(2));
  let charts = [];

  // 점 옆에 이름을 바로 적는다
  const labels = {
    id: 'labels',
    afterDatasetsDraw(chart, _, { color, font, text }) {
      const ctx = chart.ctx;
      ctx.save();
      ctx.font = font;
      ctx.fillStyle = color;
      chart.data.datasets.forEach((set, d) => chart.getDatasetMeta(d).data.forEach((point, i) => {
        const label = text(set, i);
        if (!label) return;
        ctx.textAlign = label.align;
        ctx.fillText(label.text, point.x + label.dx, point.y + label.dy);
      }));
      ctx.restore();
    },
  };

  function draw() {
    const css = getComputedStyle(document.documentElement);
    const c = (name) => css.getPropertyValue(name).trim();
    const family = getComputedStyle(document.body).fontFamily;
    charts.forEach((chart) => chart.destroy());
    charts = [];
    Chart.defaults.color = c('--muted');
    Chart.defaults.font.family = family;
    Chart.defaults.font.size = 13;
    const line = (color, more) => ({ borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 4.5, pointHoverRadius: 6, pointBorderColor: c('--surface'), pointBorderWidth: 2, clip: false, ...more });
    const axis = (title, more) => ({ title: { display: true, text: title }, border: { display: false }, ...more });
    const options = (text, more) => ({
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, labels: { color: c('--text'), font: `600 13px ${family}`, text }, tooltip: { displayColors: false, ...more.tooltip } },
      interaction: more.interaction, layout: { padding: more.padding }, scales: more.scales,
    });
    const add = (id, config) => {
      const canvas = document.getElementById(id);
      if (canvas) charts.push(new Chart(canvas, { type: 'line', plugins: [labels], ...config }));
    };

    add('growthChart', {
      data: { datasets: [line(c('--blue'), { data: growth, stepped: 'before' })] },
      options: options((_, i) => i ? { text: `${growth[i].name} ${times(growth[i].y)}`, ...(i === 5 ? { align: 'right', dx: -9, dy: -7 } : { align: 'left', dx: 8, dy: 19 }) } : null, {
        padding: { top: 22, right: 8 },
        interaction: { mode: 'nearest', intersect: false },
        tooltip: { callbacks: { title: ([p]) => p.raw.name, label: (p) => `성능 ${times(p.raw.y)}, 누적 ${p.raw.x.toLocaleString()} 소울` } },
        scales: {
          x: axis('누적 소울', { type: 'linear', min: 0, max: 12000, grid: { display: false }, ticks: { stepSize: 3000 } }),
          y: axis('', { min: 0, max: 6, grid: { color: c('--line-soft') }, ticks: { stepSize: 2, callback: times } }),
        },
      }),
    });

    add('chapterChart', {
      data: {
        labels: CHAPTERS.map((n) => `챕터 ${n}`),
        datasets: [
          line(c('--blue'), { label: '체력 · 공격력', data: CHAPTERS.map((n) => RATE.chhp ** n) }),
          line(c('--muted'), { label: '방어력', data: CHAPTERS.map((n) => RATE.chdef ** n), borderDash: [5, 4] }),
        ],
      },
      options: options((set, i) => i === 4 ? { text: `${set.label} ${times(set.data[i])}`, align: 'right', dx: -10, dy: -8 } : null, {
        padding: { top: 22, right: 8 },
        interaction: { mode: 'index', intersect: false },
        tooltip: { callbacks: { label: (p) => `${p.dataset.label} ${times(p.parsed.y)}` } },
        scales: {
          x: axis('', { grid: { display: false } }),
          y: axis('', { min: 0, suggestedMax: 4, grid: { color: c('--line-soft') }, ticks: { maxTicksLimit: 6, callback: times } }),
        },
      }),
    });
  }
  draw();
  addEventListener('gdd-theme', draw);
})();
