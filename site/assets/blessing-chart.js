// 축복 기획서: 단계별 GIFT · PAIN 배율 그래프
(function () {
  const canvas = document.getElementById('curveChart');
  if (!canvas || !window.Chart) return;
  let chart;
  function draw() {
    const css = getComputedStyle(document.documentElement);
    const c = (n) => css.getPropertyValue(n).trim();
    if (chart) chart.destroy();
    Chart.defaults.color = c('--muted');
    Chart.defaults.borderColor = c('--line-soft');
    const line = (label, data, color) => ({ label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 4, tension: 0 });
    chart = new Chart(canvas, {
      type: 'line',
      data: { labels: ['I', 'II', 'III', 'IV'], datasets: [
        line('GIFT 배율', [1, 1.5, 2, 2.5], c('--blue')),
        line('PAIN 배율', [1, 1.8, 2.7, 3.6], c('--red')),
      ] },
      options: {
        responsive: true, animation: false, interaction: { mode: 'index', intersect: false },
        plugins: { title: { display: true, text: 'PAIN이 GIFT보다 항상 더 가파르게 커진다' } },
        scales: { y: { beginAtZero: true, title: { display: true, text: '단계 I 대비 배율' } } },
      },
    });
  }
  draw();
  addEventListener('gdd-theme', draw);
})();
