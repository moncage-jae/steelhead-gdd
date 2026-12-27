// 경제 기획서의 그래프. 값은 모두 경제.xlsx 등에서 계산한 GDD_DATA.eco 를 읽는다
(function () {
  if (!window.Chart || !window.GDD_DATA || !window.GDD_DATA.eco) return;
  const E = window.GDD_DATA.eco;
  const CHAPTERS = E.stages.map((s) => s.name);
  const TYPES = Object.keys(E.types);
  const won = (n) => Math.round(n).toLocaleString();
  const one = (n) => n.toFixed(1);
  const pct = (n) => Math.round(n * 100) + '%';
  const sum = (list) => list.reduce((a, b) => a + b, 0);
  let charts = [];

  // 데이터 묶음에 mark(i) 가 있으면 그 글자를 점이나 막대 끝에 적는다
  const marks = {
    id: 'marks',
    afterDatasetsDraw(chart, _, { color, font }) {
      const ctx = chart.ctx, side = chart.options.indexAxis === 'y';
      ctx.save();
      ctx.font = font;
      ctx.fillStyle = color;
      chart.data.datasets.forEach((set, d) => {
        if (!set.mark || !chart.isDatasetVisible(d)) return;
        chart.getDatasetMeta(d).data.forEach((point, i) => {
          const text = set.mark(i);
          if (!text) return;
          const down = side && set.data[i] < 0;
          ctx.textAlign = side ? (down ? 'right' : 'left') : set.markAlign || 'center';
          ctx.textBaseline = side ? 'middle' : 'alphabetic';
          ctx.fillText(text, point.x + (side ? (down ? -6 : 6) : set.markX || 0), point.y + (side ? 0 : set.markY || -8));
        });
      });
      ctx.restore();
    },
  };
  // 기준선: [{ value, text }]. 가로 막대에서는 세로선이 된다
  const limits = {
    id: 'limits',
    afterDatasetsDraw(chart, _, { list, color, text, font }) {
      if (!list) return;
      const { ctx, chartArea: a, scales } = chart, side = chart.options.indexAxis === 'y';
      ctx.save();
      ctx.strokeStyle = color;
      ctx.fillStyle = text;
      ctx.font = font;
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 1.5;
      list.forEach((l) => {
        const at = (side ? scales.x : scales.y).getPixelForValue(l.value);
        ctx.beginPath();
        if (side) { ctx.moveTo(at, a.top); ctx.lineTo(at, a.bottom); } else { ctx.moveTo(a.left, at); ctx.lineTo(a.right, at); }
        ctx.stroke();
        ctx.textAlign = side ? l.align || 'left' : 'left';
        ctx.fillText(l.text, side ? at + (l.align === 'right' ? -5 : 5) : l.out ? a.right + 6 : a.left + 6, side ? a.top - 7 : l.out ? at + 5 : at - 6);
      });
      ctx.restore();
    },
  };

  function draw() {
    const css = getComputedStyle(document.documentElement);
    const c = (name) => css.getPropertyValue(name).trim();
    const theme = document.documentElement.dataset.theme;
    const dark = theme ? theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    // 색약에서도 구분되는 세 색. 이웃한 계열끼리만 쓰고, 글자 색으로는 쓰지 않는다
    const [A, B, C] = dark ? ['#338ced', '#e76624', '#00a888'] : ['#257de0', '#f47230', '#00b894'];
    const family = getComputedStyle(document.body).fontFamily, bold = `600 13px ${family}`;
    const narrow = innerWidth <= 700; // 휴대폰에서는 겹치는 글자를 줄인다. 값은 아래 표에 있다
    charts.forEach((chart) => chart.destroy());
    charts = [];
    Chart.defaults.color = c('--muted');
    Chart.defaults.font.family = family;
    Chart.defaults.font.size = 13;

    const bar = (label, data, color, more) => ({ label, data, backgroundColor: color, borderColor: c('--surface'), borderWidth: 1, borderRadius: 4, maxBarThickness: 34, ...more });
    const line = (label, data, color, more) => ({ type: 'line', label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 4.5, pointHoverRadius: 6, pointBorderColor: c('--surface'), pointBorderWidth: 2, clip: false, ...more });
    const add = (id, labels, datasets, { side, legend, tip, value = won, title, max, min, stacked, list, padding, heading } = {}) => {
      const canvas = document.getElementById(id);
      if (!canvas) return;
      const amount = { beginAtZero: true, max, min, stacked, title: { display: !!title, text: title }, border: { display: false }, grid: { color: c('--line-soft') }, ticks: { maxTicksLimit: 6, callback: (v) => value(v) } };
      const names = { stacked, border: { display: false }, grid: { display: false }, ticks: { autoSkip: false, maxRotation: 0 } };
      charts.push(new Chart(canvas, {
        type: 'bar', data: { labels, datasets }, plugins: [marks, limits],
        options: {
          responsive: true, maintainAspectRatio: false, animation: false, indexAxis: side ? 'y' : 'x',
          interaction: { mode: 'index', intersect: false, axis: side ? 'y' : 'x' }, layout: { padding: { top: list && side ? 24 : 20, right: side ? 56 : 14, ...padding } },
          plugins: {
            legend: { display: !!legend, position: 'bottom', labels: { boxWidth: 12, boxHeight: 12 } },
            marks: { color: c('--text'), font: bold }, limits: { list, color: c('--muted'), text: c('--text'), font: bold },
            tooltip: { callbacks: { ...(heading && { title: heading }), label: tip || ((p) => `${p.dataset.label} ${value(side ? p.parsed.x : p.parsed.y)}`) } },
          },
          scales: side ? { x: amount, y: names } : { x: names, y: amount },
        },
      }));
    };

    // 3장: 재화를 버는 곳
    [['ecoSoulBy', 'soul', '소울', A], ['ecoGoldBy', 'gold', '골드', B]].forEach(([id, key, name, color]) => {
      const rows = Object.entries(E.mobs).map(([n, m]) => [n, m.kills * m[key]]).sort((a, b) => b[1] - a[1]);
      const all = sum(rows.map((r) => r[1]));
      add(id, rows.map((r) => r[0]), [bar(name, rows.map((r) => r[1]), color, { mark: (i) => `${won(rows[i][1])} (${pct(rows[i][1] / all)})` })], { side: true, padding: { right: 84 } });
    });
    const cost = E.stages.map((s) => s.tree + s.forge), normal = E.types['보통'];
    add('ecoGap', CHAPTERS, [
      line('다음 핵심 지점의 비용', cost, B, { mark: (i) => (i === 4 ? '비용 ' + won(cost[4]) : i ? '' : won(cost[0])), markAlign: 'right', markX: 12, markY: -12 }),
      line('한 판의 소울', normal.soul, A, { mark: (i) => (i === 4 ? '수입 ' + won(normal.soul[4]) : i ? '' : won(normal.soul[0])), markAlign: 'right', markX: 12, markY: -12 }),
    ], { legend: true, title: '소울', padding: { left: 6, right: 24 } });

    add('ecoFarm', CHAPTERS, [['막힌 챕터까지 진행', E.deep, A, []], ['챕터 0만 반복', E.farm, B, [6, 4]], ['챕터마다 같은 소울이면', E.flat, C, [2, 3]]].map(([n, data, color, dash], k) => line(n, data, color, {
      borderDash: dash, mark: (i) => (i === 4 ? won(data[4]) : ''), markAlign: 'left', markX: 10, markY: 5,
    })), { legend: true, title: '분당 소울', padding: { right: 34 } });

    // 4장: 골드
    add('ecoBaskets', E.baskets.map((b) => b[0]), [bar('합계', E.baskets.map((b) => b[1]), B, { mark: (i) => (narrow ? '' : won(E.baskets[i][1])) })], {
      side: true, title: '골드', max: 2000, list: [{ value: E.goldMap, text: narrow ? won(E.goldMap) : `챕터 0: ${won(E.goldMap)}`, align: 'right' }, { value: E.gold, text: narrow ? won(E.gold) : `챕터 1부터: ${won(E.gold)}` }],
    });
    add('ecoWallet', CHAPTERS, [line('누적 골드', E.wallet, B, { mark: (i) => won(E.wallet[i]), markY: 22 })], {
      title: '골드', max: Math.ceil(E.whole / 2000) * 2000, list: [{ value: E.whole, text: `아이템 전체 ${won(E.whole)}` }], padding: { right: 26 },
    });

    // 5장: 소울
    add('ecoCost', CHAPTERS, [
      bar('스킬트리', E.stages.map((s) => s.tree), A),
      bar('무기 강화', E.stages.map((s) => s.forge), B, { mark: (i) => won(cost[i]) }),
    ], { legend: true, stacked: true, title: '소울' });
    const colors = [A, B, C];
    add('ecoRuns', CHAPTERS, TYPES.map((t, k) => bar(t, E.types[t].runs, colors[k], { mark: (i) => (!narrow ? one(E.types[t].runs[i]) : '') })), {
      legend: true, title: '판', value: (v) => String(Math.round(v * 10) / 10), list: [{ value: E.limit, text: '' }],
    });
    const hours = (t) => E.types[t].time.map((_, i) => sum(E.types[t].time.slice(0, i + 1)) / 60);
    add('ecoTime', CHAPTERS, TYPES.map((t, k) => line(t, hours(t), colors[k], { borderDash: k === 0 ? [6, 4] : k === 2 ? [2, 3] : [] })), {
      legend: true, title: '시간', value: (v) => String(Math.round(v * 10) / 10),
    });
    const full = E.color.full, grow = E.color.grow;
    add('ecoFull', CHAPTERS, [
      bar('핵심 지점까지', E.types['보통'].runs, A),
      bar('색을 채우는 판', full, B, { mark: (i) => one(E.types['보통'].runs[i] + full[i]) }),
    ], { stacked: true, legend: true, title: '판', value: (v) => String(Math.round(v * 10) / 10), list: [{ value: E.limit, text: '' }] });
    add('ecoGrow', grow.main.map((_, i) => (i === 0 || (i + 1) % 5 === 0 ? `${i + 1}판` : '')), [
      bar('본선 노드', grow.main, A, { maxBarThickness: 16 }),
      bar('공통 노드', grow.side, B, { maxBarThickness: 16 }),
    ], { stacked: true, legend: true, title: '노드 수', heading: (list) => `${list[0].dataIndex + 1}판째`, value: (v) => (Number.isInteger(v) ? String(v) : '') });
    add('ecoLuck', E.stages.map((s) => (narrow ? `~+${s.to}` : `+${s.from} → +${s.to}`)), [
      bar('운이 좋은 10% ~ 나쁜 10%', E.stages.map((s) => [s.low, Math.max(s.high, s.low + 40)]), A),
      line('기댓값', E.stages.map((s) => s.forge), B, { showLine: false, pointStyle: 'rectRot', pointRadius: 7, mark: (i) => (narrow ? '' : won(E.stages[i].forge)), markAlign: 'left', markX: 22, markY: 4, order: -1 }),
    ], { legend: true, title: '소울', padding: { right: 30 }, tip: (p) => (Array.isArray(p.raw) ? `범위 ${won(E.stages[p.dataIndex].low)} ~ ${won(E.stages[p.dataIndex].high)}` : `기댓값 ${won(p.raw)}`) });

    // 6장: 색 수치
    const K = E.color, points = CHAPTERS.flatMap((n) => [n + ' 찍기 전', '찍은 뒤']);
    const ways = [['최상 시련 + 주색 의뢰', C, [2, 3]], ['시련 + 주색 의뢰', A, []], ['시련 + 아무 의뢰', B, [6, 4]]];
    add('ecoColorFlow', points.map((n, i) => (i % 2 ? '' : narrow ? n.replace(/챕터 (\d).*/, '$1') : n.replace(' 찍기 전', ''))), ways.map(([n, color, dash]) => line(n, K.flows[n], color, { borderDash: dash })), {
      legend: true, title: '주색 보유량', max: 120, list: K.edges.map((v) => ({ value: v, text: '조건 ' + v, out: true })), padding: { right: 62 },
      heading: (list) => points[list[0].dataIndex].replace('찍은 뒤', CHAPTERS[list[0].dataIndex >> 1] + ' 찍은 뒤'),
    });
    add('ecoColorLit', CHAPTERS, Object.keys(K.lit).map((n, k) => bar(n, K.lit[n], [B, A, C][k], { mark: (i) => K.lit[n][i] })), { legend: true, title: '켜지는 칸', max: 10 });
    add('ecoDyer', CHAPTERS, [
      bar('막힌 판에 버는 소울', K.income, A, { mark: (i) => (narrow ? '' : won(K.income[i])) }),
      bar('염색공의 값', K.fees, B, { mark: (i) => (narrow ? '' : won(K.fees[i])) }),
    ], { legend: true, title: '소울' });

    // 7장: 난이도
    const clear = (late) => CHAPTERS.map((_, n) => E.second * E.step ** Math.min(n, late));
    const sec = (v) => Math.round(v) + '초';
    add('ecoClear', CHAPTERS, [
      line('성장 없음', clear(9), B, { mark: (i) => (i === 4 ? '성장 없음 ' + sec(clear(9)[4]) : ''), markAlign: 'right' }),
      line('한 지점 늦음', clear(1), C, { mark: (i) => (i === 4 ? '한 지점 늦음 ' + sec(clear(1)[4]) : ''), markAlign: 'right', borderDash: [2, 3] }),
      line('제때 성장', clear(0), A, { mark: (i) => (i === 4 ? '제때 성장 ' + sec(clear(0)[4]) : ''), markAlign: 'right', markY: 20 }),
    ], { title: '초', value: sec });
    add('ecoPlan', E.plan.map((_, i) => String(i + 1)), [bar('난이도 점수', E.plan, A, { mark: (i) => (i && E.plan[i] === E.plan[i - 1] ? '' : E.plan[i] + '점') })], { max: 30, title: '점' });
    add('ecoHarm', CHAPTERS, [['램프', B], ['에스카톤', A], ['개', C]].map(([n, color], k) => line(n, E.harm[n], color, {
      mark: (i) => (i === 4 ? `${n} ${pct(E.harm[n][4])}` : ''), markAlign: 'right', borderDash: k === 2 ? [2, 3] : [],
    })), { value: pct, list: [{ value: 1, text: '한 번에 쓰러짐' }] });

    // 8장, 9장
    const mobs = Object.keys(E.mobs), per = (n, k) => E.mobs[n][k] / E.mobs[n].hp * 100;
    add('ecoPer', mobs, [
      bar('조정 전', mobs.map((n) => per(n, 'old')), B, { mark: (i) => per(mobs[i], 'old').toFixed(2), maxBarThickness: 14 }),
      bar('지금', mobs.map((n) => per(n, 'soul')), A, { mark: (i) => per(mobs[i], 'soul').toFixed(2), maxBarThickness: 14 }),
    ], { side: true, legend: true, value: (v) => String(Math.round(v * 100) / 100) });
    const change = E.cases.map(([, s]) => s / E.soul - 1);
    const signed = (v) => (v < 0 ? '−' : '+') + Math.abs(Math.round(v * 100)) + '%';
    // 긴 이름은 두 줄로 나눈다
    add('ecoCases', E.cases.map(([n]) => n.replace(' (', '|(').replace(narrow ? /^(상점 방이|보스 소울을|소울 노드를) / : /$^/, '$1|').split('|')), [bar('챕터 소울', change, change.map((v) => (v < 0 ? B : A)), { mark: (i) => signed(change[i]) })], {
      side: true, value: signed, min: -0.4, max: 0.4, padding: { right: 14 },
    });
    const bins = [[10, 12], [13, 14], [15, 17], [18, 20], [21, 23], [24, 25]];
    const rooms = bins.map(([a, b]) => E.survey.filter((s) => s >= a && s <= b).length);
    add('ecoSurvey', bins.map(([a, b]) => `${a}~${b}`), [bar('방 수', rooms, bins.map(([, b]) => (b < 15 ? B : A)), { mark: (i) => rooms[i] + '개' })], { value: (v) => String(v), title: '방 수' });
  }
  draw();
  addEventListener('gdd-theme', draw);
})();
