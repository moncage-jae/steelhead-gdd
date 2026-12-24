// 전투 기획서 11장 밸런스 계산기
(function balanceCalculator() {
  // 2026-12-24 게임 데이터 스냅샷 (몬스터 = 현재 게임 값, 무기 = 6.3 모션별 계수)
  const CONST = { minGuaranteeRatio: 0.15, bgorCoef: 0.001 };
  const PLAYER = { atk: 200, critChance: 0.05, critMult: 1.5, lifesteal: 0.05, def: 10, hp: 1000, b: 0, g: 0, o: 0, r: 0 };
  // motions = 콤보 1주기의 [모션 길이(초), 타수] 목록. 타당 계수 = mult × 길이 ÷ 타수 (6.3)
  const WEAPONS = {
    '창': { color: 'B', mult: 1, motions: [[1.0, 4], [1.0, 4], [1.0, 2]], poisonStacks: 1 },
    '도': { color: 'O', mult: 1, motions: [[0.5, 1], [1.0, 2], [0.5, 1], [0.7, 3]], poisonStacks: 0 },
    '망치': { color: 'G', mult: 1, motions: [[0.5, 1], [1.1, 1], [1.1, 1], [1.1, 1], [1.1, 1]], poisonStacks: 0 },
    '대검': { color: 'R', mult: 1, motions: [[1.0, 1], [1.1, 1], [1.5, 1]], poisonStacks: 0 },
    '스태프': { color: 'B', mult: 1.4, motions: [[0.6, 1]], poisonStacks: 0 },
    '봉': { color: 'B', mult: 1.4, motions: [[0.5, 2], [0.5, 2], [0.8, 4], [0.9, 1]], poisonStacks: 0 },
    '롱소드': { color: 'O', mult: 1.4, motions: [[0.6, 1], [0.7, 2], [0.9, 1]], poisonStacks: 0 },
    '발톱': { color: 'O', mult: 1.4, motions: [[0.4, 2]], poisonStacks: 0 },
    '에고소드': { color: 'R', mult: 1.4, motions: [[0.9, 1], [0.9, 1], [1.2, 2]], poisonStacks: 0 },
    '너클': { color: 'R', mult: 1.4, motions: [[0.6, 3], [0.6, 3], [0.8, 1]], poisonStacks: 0 },
    '모닝스타': { color: 'G', mult: 1.4, motions: [[0.5, 1], [1.0, 1], [1.0, 1], [1.2, 1]], poisonStacks: 0 },
    '방패': { color: 'G', mult: 1.4, motions: [[0.6, 1], [0.6, 1], [0.6, 1], [1.1, 1]], poisonStacks: 0 },
  };
  const MONSTERS = {
    '나무':   { hp: 480,   atk: 120, def: 30, cycle: 2 },
    '개':     { hp: 200,   atk: 75,  def: 10, cycle: 1 },
    '박쥐':   { hp: 120,   atk: 75,  def: 0,  cycle: 2.5 },
    '돌벌레': { hp: 300,   atk: 120, def: 30, cycle: 1.5 },
    '닭':     { hp: 500,   atk: 320, def: 15, cycle: 2.5 },
    '소라게': { hp: 1000,  atk: 0,   def: 0,  cycle: null },
    '보스':   { hp: 42000, atk: 300, def: 30, cycle: 1.2 },
    '램프':   { hp: 75,    atk: 60,  def: 0,  cycle: null },
  };
  const POISON = { dmgPerStack: 10, tick: 1, maxStacks: 10 };
  const colorField = { B: 'b', G: 'g', O: 'o', R: 'r' };
  const fmt = (n) => (typeof n === 'number' ? (Math.round(n * 100) / 100).toLocaleString('ko-KR') : n);

  const els = {
    weapon: document.getElementById('calcWeapon'),
    monster: document.getElementById('calcMonster'),
    color: document.getElementById('calcColor'),
    ignoreDef: document.getElementById('calcIgnoreDef'),
    poison: document.getElementById('calcPoison'),
    blind: document.getElementById('calcBlind'),
  };
  if (!els.weapon) return; // 이 문서에 계산기가 없으면 조용히 종료

  function recalc() {
    const w = WEAPONS[els.weapon.value];
    const m = MONSTERS[els.monster.value];
    const manualColor = els.color.value === '' ? null : Number(els.color.value);
    const appliedColor = manualColor !== null ? manualColor : PLAYER[colorField[w.color]];

    const cycleLen = w.motions.reduce((a, m) => a + m[0], 0);
    const hits = w.motions.reduce((a, m) => a + m[1], 0);
    const base = PLAYER.atk * w.mult * cycleLen / hits; // 1주기 평균 타당 값
    const bgor = base * (1 + appliedColor * CONST.bgorCoef);
    const defApplied = els.ignoreDef.checked ? 0 : m.def;
    // 모션마다 방어를 따로 뺀 뒤 타수로 평균낸다
    const hit1 = w.motions.reduce((a, m) => {
      const v = PLAYER.atk * w.mult * m[0] / m[1] * (1 + appliedColor * CONST.bgorCoef);
      return a + m[1] * Math.max(v - defApplied, v * CONST.minGuaranteeRatio);
    }, 0) / hits; // B31
    const hit1Crit = hit1 * PLAYER.critMult;
    const effCrit = els.blind.checked ? 0 : PLAYER.critChance;
    const hitExpected = hit1 * (1 + effCrit * (PLAYER.critMult - 1));
    const hitAll = hitExpected * hits;
    const weaponDps = hitExpected * hits / cycleLen;
    const poisonDps = (els.poison.checked && w.poisonStacks > 0)
      ? POISON.dmgPerStack * POISON.maxStacks / POISON.tick : 0;
    const totalDps = weaponDps + poisonDps;
    const hitsToKill = Math.ceil(m.hp / hitAll);
    const ttk = totalDps > 0 ? m.hp / totalDps : null;
    const lifestealPerSec = weaponDps * PLAYER.lifesteal;

    const mobHit = Math.max(m.atk - PLAYER.def, m.atk * CONST.minGuaranteeRatio); // B43
    const hitsToDie = mobHit > 0 ? Math.ceil(PLAYER.hp / mobHit) : null;
    const timeToDie = (hitsToDie !== null && m.cycle !== null) ? hitsToDie * m.cycle : null; // B45

    document.getElementById('outBase').textContent = fmt(base);
    document.getElementById('outBgor').textContent = fmt(bgor);
    document.getElementById('outDefApplied').textContent = fmt(defApplied);
    document.getElementById('outHit1').textContent = fmt(hit1);
    document.getElementById('outHit1Crit').textContent = fmt(hit1Crit);
    document.getElementById('outHitExpected').textContent = fmt(hitExpected);
    document.getElementById('outHitAll').textContent = fmt(hitAll);
    document.getElementById('outWeaponDps').textContent = fmt(weaponDps);
    document.getElementById('outPoisonDps').textContent = fmt(poisonDps);
    document.getElementById('outTotalDps').textContent = fmt(totalDps);
    document.getElementById('outHitsToKill').textContent = fmt(hitsToKill);
    document.getElementById('outTtk').textContent = ttk === null ? '—' : fmt(ttk);
    document.getElementById('outLifesteal').textContent = fmt(lifestealPerSec);

    document.getElementById('outMobHit').textContent = fmt(mobHit);
    document.getElementById('outHitsToDie').textContent = hitsToDie === null ? '공격 없음' : fmt(hitsToDie);
    document.getElementById('outTimeToDie').textContent = timeToDie === null ? '공격 없음' : fmt(timeToDie);
  }

  ['change', 'input'].forEach((evt) => {
    Object.values(els).forEach((el) => el.addEventListener(evt, recalc));
  });
  recalc();
})();
