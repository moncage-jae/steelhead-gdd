// 축복 기획서: 단계별 GIFT · PAIN 배율 그래프
(function () {
  const canvas = document.getElementById('curveChart');
  if (!canvas || !window.Chart || !window.GDD_DATA) return;
  const { gift, pain } = window.GDD_DATA.tiers; // 축복.xlsx 의 단계 배율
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
        line('GIFT 배율', gift, c('--blue')),
        line('PAIN 배율', pain, c('--red')),
      ] },
      options: {
        responsive: true, animation: false, interaction: { mode: 'index', intersect: false },
        plugins: { title: { display: true, text: 'PAIN은 GIFT와 같거나 더 가파르게 커진다' } },
        scales: { y: { beginAtZero: true, title: { display: true, text: '단계 I 대비 배율' } } },
      },
    });
  }
  draw();
  addEventListener('gdd-theme', draw);
})();
