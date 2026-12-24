// 전투 기획서 10장 밸런스 계산기
(function balanceCalculator() {
  // 값은 game-data.js 에서 온다. 엑셀(전투수치.xlsx)을 바꾸면 그 파일이 다시 만들어진다
  if (!window.GDD_DATA) return;
  const { player: P, weapons: WEAPONS, monsters: MONSTERS } = window.GDD_DATA;
  const CONST = { minGuaranteeRatio: P.floor, bgorCoef: P.bgor };
  const PLAYER = { atk: P.atk, critChance: P.crit, critMult: P.critx, lifesteal: P.steal, def: P.def, hp: P.hp, b: 0, g: 0, o: 0, r: 0 };
  const POISON = { dmgPerStack: P.poison, tick: P.tick, maxStacks: P.stacks };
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
    // motions = 콤보 1주기의 [모션 길이(초), 타수, 타당 계수]. 모션마다 방어를 따로 뺀 뒤 타수로 평균낸다
    const hit1 = w.motions.reduce((a, m) => {
      const v = PLAYER.atk * m[2] * (1 + appliedColor * CONST.bgorCoef);
      return a + m[1] * Math.max(v - defApplied, v * CONST.minGuaranteeRatio);
    }, 0) / hits; // B31
    const hit1Crit = hit1 * PLAYER.critMult;
    const effCrit = els.blind.checked ? 0 : PLAYER.critChance;
    const hitExpected = hit1 * (1 + effCrit * (PLAYER.critMult - 1));
    const hitAll = hitExpected * hits;
    const weaponDps = hitExpected * hits / cycleLen;
    const poisonDps = (els.poison.checked && w.poison > 0)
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
