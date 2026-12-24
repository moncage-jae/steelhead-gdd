"""연결된 엑셀마다 기획서에 넣을 값을 만든다. 표시와 채우기는 sheets.py 가 맡는다.

함수 하나가 엑셀 하나를 읽어 {"이름": 값} 을 돌려준다. 기획서의 data-x 가 이 이름을 쓴다.
_rows 는 {"이름의 앞부분": 설명} 이다. 기획서에 자리가 없는 줄을 찾는 데 쓴다.
"""
import json
import math
import re

from economy import color_flow, economy, grid
from sheets import SheetError, comma, escape, percent, plain, read_sheet, round_half, show, table

BIG = 10_000_000
BOSS = '에스카톤'
WEAPON_COLOR = {'창': 'B', '스태프': 'B', '봉': 'B', '도': 'O', '롱소드': 'O', '발톱': 'O',
                '망치': 'G', '모닝스타': 'G', '방패': 'G', '대검': 'R', '에고소드': 'R', '너클': 'R'}
BASE_WEAPONS = ('창', '도', '망치', '대검')
CHAPTERS = 5  # 챕터 0~4
SKIP = {'창': '공격2', '도': '공격2', '망치': '공격2', '대검': '공격3'}  # 전투 6.5 DPS 불변 검증에서 건너뛰는 모션
DASH_COST = 0.47  # 위 검증에서 건너뛰는 데 드는 시간(초). 대시 값이라 엑셀에 없다
LEVEL_MAX = 30
MOCK_LEVELS = (12, 13)  # 대장장이 목업의 강화 단계
STAMINA_GAP = 1.5  # 스태미너 회복 간격(초). 전투 3장


def levels_text(levels):
    return '·'.join(str(n) for n in levels)


# 강화 구간: 이름, 첫 단계, 마지막 단계, 엑셀에서 감쇠율이 있는 칸
UPGRADE_BANDS = [('도입 — 확정 성공', 1, 5, None), ('1차 과부하', 6, 10, 'C11'), ('2차 과부하', 11, 17, 'C12'),
                 ('3차 과부하', 18, 20, 'C13'), ('4차 과부하', 21, 30, 'C14')]
UPGRADE_FIRST_ROW = 18
EFFECT_PER_LEVEL = 0.04  # 대장장이 3.6의 효과 상승률. 무기효과.xlsx 의 단계당 증가 수식과 같다


def weapon_upgrade(path, _):
    """대장장이 기획서의 강화 확률, 비용, 예상 런 수."""
    cells = read_sheet(path, '강화단계')

    def number(cell, what, low, high, fallback=None, whole=False):
        value = cells.get(cell)
        if value is None and cell in cells and fallback is not None:
            return fallback
        if not isinstance(value, float):
            raise SheetError(f'{cell} 칸({what})에 숫자가 없습니다' + (f'. 지금 값: {value}' if value else ''))
        if not low <= value <= high or (whole and value != int(value)):
            if '확률' in what:
                raise SheetError(f'{cell} 칸({what})의 값 {plain(value)}이(가) 범위를 벗어났습니다. 0%보다 크고 100% 이하여야 합니다. 95%라면 95% 또는 0.95로 적어 주세요')
            raise SheetError(f'{cell} 칸({what})의 값 {plain(value)}이(가) 범위를 벗어났습니다. '
                             f'{plain(low)}~{plain(high)} 사이의 {"정수" if whole else "수"}여야 합니다')
        return value

    base = number('C5', '1단계 비용', 1, 1_000_000, whole=True)
    growth = number('C6', '단계당 비용 증가율', 1, 2)
    income = number('C7', '한 런에 버는 소울', 1, 1_000_000)
    decay = [number(cell, f'{name} 감쇠율', 0.5, 1) if cell else 1 for name, _, _, cell in UPGRADE_BANDS]

    rows, costs, rates, runs, total = [], {}, {}, {}, {}
    odd_costs, odd_rates, exact, spent = [], [], 1.0, 0.0
    for (band, first, last, _), factor in zip(UPGRADE_BANDS, decay):
        for level in range(first, last + 1):
            row = UPGRADE_FIRST_ROW + level - 1
            if cells.get(f'A{row}') != level:
                raise SheetError(f'A{row} 칸은 {level}단계여야 합니다. 줄을 넣거나 지우거나 순서를 바꾸지 말아 주세요')
            exact *= factor
            curve_rate = round_half(exact - 1e-6, 2)  # 95.5%는 95%로 내린다. 엑셀 수식과 같다
            curve_cost = round_half(base * growth ** (level - 1) / 5) * 5
            rate = rates[level] = number(f'C{row}', f'{level}단계 성공 확률', 0.0001, 1, curve_rate)
            cost = costs[level] = number(f'D{row}', f'{level}단계 비용', 1, 10_000_000, curve_cost, whole=True)
            if abs(rate - curve_rate) > 1e-9:
                odd_rates.append(level)
            if cost != curve_cost:
                odd_costs.append(level)
            spent += cost / rate
            total[level], runs[level] = spent, spent / income
            cols = (level, band, percent(rate), comma(cost), comma(cost / rate), comma(spent),
                    f'{round_half(runs[level], 1):.1f}', f'×{1 + EFFECT_PER_LEVEL * level:.2f}')
            rows.append('<tr>' + ''.join(f'<td>{c}</td>' for c in cols) + '</tr>')

    notes = [f'{levels_text(odd)}단계의 {what} 곡선을 따르지 않고 따로 정한 값이다.'
             for odd, what in ((odd_costs, '비용은'), (odd_rates, '성공 확률은')) if odd]
    values = {
        '_steps': [(costs[n], rates[n]) for n in sorted(costs)], '_income': income,  # 경제 기획서가 쓴다
        'up.rows': ''.join(rows), 'up.odd': ' '.join(notes),
        'up.base': comma(base), 'up.growth': plain(growth), 'up.income': comma(income),
        'up.min': comma(min(costs.values())), 'up.max': comma(max(costs.values())),
        'up.runs5': plain(round_half(runs[5])), 'up.all4': comma(total[30] * 4), 'up.allruns4': comma(runs[30] * 4),
        # 목업: +12에서 +13으로 올리는 화면이라 13단계 값을 쓴다. 보유 소울은 비용에 맞춰 함께 움직인다
        'mock.have': comma(costs[13] + 1745), 'mock.own': comma(max(costs[13] - 145, 0)),
        'mock.short': comma(min(costs[13], 145)),
        'ex.rate12': plain(rates[12]), 'ex.cost12': plain(costs[12]),
    }
    for i, factor in enumerate(decay[1:], 1):
        values[f'up.decay{i}'] = f'{factor:.3f}' if round_half(factor, 3) == factor else plain(factor)
        values[f'up.drop{i}'] = f'−{(1 - factor) * 100:.1f}%'
    for level in (5, 10, 20, 30):
        values[f'up.total{level}'] = comma(total[level])
        values[f'up.run{level}'] = f'{round_half(runs[level], 1):.1f}'
    for level in (13, 14):
        values[f'up.cost{level}'] = comma(costs[level])
        values[f'up.rate{level}'] = percent(rates[level])
    return values


def coef_text(coef):
    return show(coef, '.1' if coef == int(coef) else 'r3')


def combat(path, _):
    """전투, 콘텐츠, 스킬 기획서의 기본 스탯, 몬스터, 무기, 모션과 거기서 계산되는 DPS 표."""
    names = {'플레이어 공격력': ('atk', 1, BIG), '플레이어 체력': ('hp', 1, BIG), '플레이어 방어력': ('def', 0, BIG),
             '치명타 확률': ('crit', 0, 1), '치명타 배율': ('critx', 1, 100), '흡혈': ('steal', 0, 1),
             '최소 보장 비율': ('floor', 0, 1), 'BGOR 보정 계수': ('bgor', 0, 1), '독 중첩당 피해': ('poison', 0, BIG),
             '독 틱 주기(초)': ('tick', 0.01, 100), '독 지속(초)': ('last', 0, 1000), '독 최대 중첩': ('stacks', 1, 1000),
             '챕터 체력 · 공격력 배율': ('chhp', 1, 10), '챕터 방어력 배율': ('chdef', 1, 10)}
    base, v = table(path, '기본값', {'항목': 'name', '값': ('value', -BIG, BIG)}), {}
    for name, (key, low, high) in names.items():
        if name not in base:
            raise SheetError(f'"기본값" 시트에 "{name}" 줄이 없습니다')
        value = base[name]['value']
        if not low <= value <= high:
            raise SheetError(f'"기본값" 시트의 {name} 값 {plain(value)}이(가) 범위를 벗어났습니다. {plain(low)}~{plain(high)} 사이여야 합니다')
        v['p.' + key] = value
    atk, floor = v['p.atk'], v['p.floor']
    v['p.dot'] = v['p.poison'] * v['p.stacks'] / v['p.tick']
    v['p.bgor100'] = 1 + 100 * v['p.bgor']

    monsters = table(path, '몬스터', {'몬스터': 'name', '체력': ('hp', 1, BIG), '공격력': ('atk', 0, BIG), '방어력': ('def', 0, BIG),
                                    '공격 주기(초)': ('cycle?', 0.01, 1000), '골드': ('gold', 0, BIG), '소울': ('soul', 0, BIG)})
    places = {}
    for name, m in monsters.items():
        places[f'mon.{name}'] = f'"몬스터" 시트의 {name}'
        v |= {f'mon.{name}.{k}': m[k] for k in ('hp', 'def', 'gold', 'soul')}
        v[f'mon.{name}.atk'] = m['atk'] or '없음'
        v[f'mon.{name}.cycle'] = '—' if m['cycle'] is None else plain(m['cycle']) + '초'
        # 몬스터가 플레이어에게 한 번에 주는 피해
        hit = max(m['atk'] - v['p.def'], m['atk'] * floor)
        v[f'mon.{name}.hit'], v[f'mon.{name}.share'] = hit, hit / v['p.hp']
    if BOSS not in monsters:
        raise SheetError(f'"몬스터" 시트에 "{BOSS}" 줄이 없습니다')
    mobs = [m for name, m in monsters.items() if name != BOSS]
    defenses = sorted({m['def'] for m in monsters.values()})
    hps = sorted({m['hp'] for m in mobs if m['atk']})  # 공격하지 않는 소라게는 따로 적는다
    v['mon.hps'] = f'{plain(hps[0])}~{plain(hps[-1])}'
    scores = {}  # 콘텐츠 5.8: 난이도 점수 = 체력 ÷ 100
    for name, m in sorted(monsters.items(), key=lambda x: -x[1]['hp']):
        if name != BOSS:
            scores.setdefault(max(1, round_half(m['hp'] / 100)), []).append((name, plain(m['hp'])))
    v['mon.scores'] = ', '.join(f'{"·".join(n for n, _ in group)}({"·".join(hp for _, hp in group)}) {plain(score)}점' for score, group in scores.items())
    v['mon.defs'], v['mon.defn'], v['mon.maxdef'] = ' · '.join(map(plain, defenses)), len(defenses), defenses[-1]
    v['mon.defrange'] = f'{plain(defenses[0])}~{plain(defenses[-1])}'
    hardest = round_half(defenses[-1] * v['p.chdef'] ** (CHAPTERS - 1))
    v['mon.topdef'] = hardest
    for n in range(CHAPTERS):
        v[f'ch.{n}.hp'], v[f'ch.{n}.def'] = v['p.chhp'] ** n, v['p.chdef'] ** n

    weapons = table(path, '무기', {'무기': 'name', '콤보 순서': 'combo', 'DPS 배율': ('mult', 0.01, 100), '타격당 독 중첩': ('poison', 0, 100)})
    motions = table(path, '모션', {'무기': 'weapon', '모션': 'name', '타수': ('hits', 1, 100), '선딜': ('start', 0, 60), '판정': ('active', 0.01, 60),
                                 '후딜': ('rest', 0, 60), '이동 캔슬 지연': ('delay', 0, 60), '넉백': ('push', 0, 100), '전진': ('step', -100, 100),
                                 '피해 배율': ('times?', 0.01, 100)}, keys=2)
    for (weapon, name), m in motions.items():
        if weapon not in weapons:
            raise SheetError(f'"모션" 시트의 "{weapon}"이(가) "무기" 시트에 없습니다')
        if m['hits'] != int(m['hits']):
            raise SheetError(f'"모션" 시트의 {weapon} {name} 타수는 정수여야 합니다')
        places[f'mo.{weapon}.{name}'] = f'"모션" 시트의 {weapon} {name}'
        m['len'] = round(m['start'] + m['active'] + m['rest'], 4)
        m['cancel'] = round(m['start'] + m['active'] + m['delay'], 4)
        if m['cancel'] > m['len'] + 1e-9:
            raise SheetError(f'"모션" 시트의 {weapon} {name}: 이동 캔슬 시각 {plain(m["cancel"])}초가 모션 길이 {plain(m["len"])}초보다 늦습니다. 이동 캔슬 지연을 줄여 주세요')
        m['coef'] = weapons[weapon]['mult'] * m['len'] / m['hits']
    for (weapon, name), m in motions.items():
        if m['times'] is not None:  # 차지 공격처럼 공격1에 배율을 곱하는 모션
            if (weapon, '공격1') not in motions:
                raise SheetError(f'"모션" 시트에 {weapon} 공격1이 없습니다')
            m['coef'] = motions[weapon, '공격1']['coef'] * m['times']
        key = f'mo.{weapon}.{name}.'
        v |= {key + k: m[k] for k in ('hits', 'start', 'active', 'rest', 'delay', 'push', 'step', 'len', 'cancel', 'coef')}
        v[key + 'times'] = m['times'] or 1.0
        v[key + 'dmg'] = atk * m['coef']
        v[key + 'phase'] = ' / '.join(plain(m[k]) for k in ('start', 'active', 'rest'))
        v[key + 'at'] = ' / '.join(f'{m["start"] + k * m["active"] / m["hits"]:.2f}' for k in range(int(m['hits'])))
        v[key + 'cancels'] = f'{m["cancel"]:.2f} ({show(m["delay"], ".2") if m["delay"] else "0"})'

    chains = {}
    for name, w in weapons.items():
        places[f'wp.{name}'] = f'"무기" 시트의 {name}'
        # 숫자 뒤에 다른 이름이 붙는 모션(너클 스트레이트)은 순서대로 센 번호로 찾는다
        own = [m for m in motions if m[0] == name]
        steps = w['combo'].replace(' ', '').replace('→', '-').split('-')
        if not all(s.isdigit() and 1 <= int(s) <= len(own) for s in steps):
            raise SheetError(f'"무기" 시트의 {name} 콤보 순서 "{w["combo"]}"을(를) 읽을 수 없습니다. "모션" 시트에 있는 번호를 1-1-2처럼 적어 주세요')
        chain = chains[name] = [motions[own[int(s) - 1]] for s in steps]
        hits, length = sum(m['hits'] for m in chain), round(sum(m['len'] for m in chain), 4)
        key = f'wp.{name}.'
        v |= {key + 'chain': ' → '.join(steps), key + 'hits': hits, key + 'len': length, key + 'rate': hits / length, key + 'mult': w['mult'],
              key + 'coef': w['mult'] * length / hits, key + 'dmg': atk * w['mult'] * length / hits}
        shown = dict.fromkeys(own[int(s) - 1][1] for s in sorted(steps))
        v[key + 'motions'] = ' · '.join(f'{n} {coef_text(motions[name, n]["coef"])} ({show(atk * motions[name, n]["coef"], "r0")})' for n in shown)

    def dps(name, defense):
        chain = chains[name]
        total = sum(m['hits'] * max(atk * m['coef'] - defense, atk * m['coef'] * floor) for m in chain)
        return total / sum(m['len'] for m in chain)

    def dps_rows(group, poison):
        rows = []
        for d in defenses + [hardest]:
            if len(rows) < len(defenses):
                who = [n for n, m in monsters.items() if m['def'] == d and n != BOSS] + [BOSS] * (monsters[BOSS]['def'] == d)
                label = f'{plain(d)} ({" · ".join(who)})'
            else:
                label = f'{plain(d)} (챕터 {CHAPTERS - 1}의 방어 {plain(defenses[-1])} 적)'
            cells = [label] + [show(dps(n, d), 'r0') for n in group]
            if poison:
                cells.append(show(dps('창', d) + v['p.dot'], 'r0'))
            rows.append('<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>')
        return ''.join(rows)

    lost = [n for n in WEAPON_COLOR if n not in weapons]
    if lost:
        raise SheetError(f'"무기" 시트에 "{lost[0]}" 줄이 없습니다')
    branch = [n for n in weapons if n in WEAPON_COLOR and n not in BASE_WEAPONS]
    v['dps.base'], v['dps.branch'] = dps_rows(BASE_WEAPONS, True), dps_rows(branch, False)
    for name in weapons:
        v[f'dps.{name}.0'], v[f'dps.{name}.top'] = dps(name, 0), dps(name, defenses[-1])
    v['dps.창독.top'] = v['dps.창.top'] + v['p.dot']
    v['dps.heavy'] = v['dps.도.top'] / ((v['dps.망치.top'] + v['dps.대검.top']) / 2)
    order = sorted(BASE_WEAPONS, key=lambda n: -v[f'wp.{n}.dmg'])
    v['dps.order'] = ' &gt; '.join(f'{n} {show(v[f"wp.{n}.dmg"], "r0")}' for n in order)

    for name, skipped in SKIP.items():
        hits = v[f'wp.{name}.hits'] - motions[name, skipped]['hits']
        length = v[f'wp.{name}.len'] - motions[name, skipped]['len'] + DASH_COST
        v[f'skip.{name}'] = f'{plain(hits)}타 ÷ {length:.2f}초 = {round_half(hits / length, 2):.2f}'
        v[f'skip.{name}.result'] = '손해' if hits / length < v[f'wp.{name}.rate'] else '이득'

    # 전투 6.5의 구간 막대. 가장 긴 모션이 들어가도록 축을 0.5초 단위로 늘린다
    shown = [(k, m) for k, m in motions.items() if k[0] in BASE_WEAPONS]
    axis = max(1.5, math.ceil(max(m['len'] for _, m in shown) * 2 - 1e-9) / 2)

    def width(seconds):
        return show(seconds / axis * 100, 'r3') + '%'
    bars = [f'<div class="tl-row"><div class="tl-label">{w} {n}</div><div class="tl-track"><span class="s" style="width:{width(m["start"])}"></span>'
            f'<span class="a" style="width:{width(m["active"])}"></span><span class="r" style="width:{width(m["rest"])}"></span>'
            f'<i class="mc" style="left:{width(m["cancel"])}"></i></div></div>' for (w, n), m in shown]
    marks = [f'{i / 2:.1f}' for i in range(1, int(axis * 2) + 1)]
    v['mo.timeline'] = '\n' + '\n'.join(bars) + '\n<div class="tl-scale"><div></div><div><span>0초</span>' + ''.join(
        f'<span>{m}{"초" if m == marks[-1] else ""}</span>' for m in marks) + '</div></div>\n'

    v['_data'] = {
        'player': {k: v['p.' + k] for k in ('atk', 'hp', 'def', 'crit', 'critx', 'steal', 'floor', 'bgor', 'poison', 'tick', 'stacks', 'chhp', 'chdef')},
        'weapons': {n: {'color': WEAPON_COLOR[n], 'mult': weapons[n]['mult'], 'poison': weapons[n]['poison'],
                        'motions': [[m['len'], m['hits'], m['coef']] for m in chains[n]]} for n in WEAPON_COLOR},
        'monsters': {n: {k: m[k] for k in ('hp', 'atk', 'def', 'cycle')} for n, m in monsters.items()},
    }
    v['_rows'] = places
    return v


def weapon_effects(path, known):
    """대장장이 4장의 효과 40개와 색 요구, 3.6 예시, 목업에 보이는 효과 수치."""
    effects = table(path, '효과', {'무기': 'weapon', '슬롯': 'slot', '효과명': 'name', '설명': 'text', '대상 파라미터': 'target', '임의': 'draft?',
                                 '값 유형': 'kind', '기반값': ('base', -1000, 1000), '단계당 증가': ('step', -1000, 1000),
                                 '계단 간격': ('every?', 1, LEVEL_MAX), '계단 상한': ('cap?', 1, 100)}, keys=2)
    v, places = {}, {}
    look = {'비율': ('%.1', ''), '칸': ('.2', '칸'), '정수': ('.1', ''), '계단': ('', '')}
    for (weapon, slot), e in effects.items():
        spot = f'"효과" 시트의 {weapon} {slot}번'
        places[f'fx.{weapon}.{slot}'] = spot
        if e['kind'] not in look:
            raise SheetError(f'{spot} 값 유형 "{e["kind"]}"을(를) 알 수 없습니다. {", ".join(look)} 중 하나여야 합니다')
        steps = e['kind'] == '계단'
        if steps and not (e['every'] and e['cap']):
            raise SheetError(f'{spot}은 계단형이라 계단 간격과 계단 상한이 있어야 합니다')
        if e['kind'] == '비율' and abs(e['base']) > 1:
            raise SheetError(f'{spot} 기반값 {plain(e["base"])}은(는) {plain(e["base"] * 100)}%라는 뜻이 됩니다. 8%라면 8% 또는 0.08로 적어 주세요')
        form, unit = look[e['kind']]
        plus = '' if e['target'] == 'stamina_on_hit' else '+'  # 확률 그 자체라 부호를 붙이지 않는다

        def at(level):
            return min(e['cap'], level // int(e['every'])) if steps else e['base'] + e['step'] * level
        key = f'fx.{weapon}.{slot}.'
        v |= {key + k: escape(e[k]) for k in ('name', 'text', 'target', 'kind')}
        v[key + 'base'] = show(e['base'], plus + form) + unit
        v[key + 'basecell'] = v[key + 'base'] + (' <span class="arb">임의</span>' if e['draft'] else '')
        v[key + 'step'] = f'{plain(e["every"])}단계마다 +1 (상한 {plain(e["cap"])})' if steps else show(e['step'], '+')
        for level in (*MOCK_LEVELS, LEVEL_MAX):
            v[f'{key}{level}'] = show(at(level), plus + form) + unit
        v[key + 'raw'], v[key + 'top'] = e['base'], at(LEVEL_MAX)
        if e['target'] == 'player_defense':
            v[key + 'use'] = f'+{math.floor(at(LEVEL_MAX) + 1e-9)} ({plain(round(at(LEVEL_MAX), 4))} 내림)'
        if e['target'] == 'stamina_cooldown':
            v[key + 'gap'] = STAMINA_GAP * (1 + at(LEVEL_MAX))
        if e['target'] == 'enemy_defense':
            v[key + 'cut'], v[key + 'cuttop'] = e['base'] * known['mon.maxdef'], at(LEVEL_MAX) * known['mon.maxdef']

    needs = table(path, '색 요구', {'슬롯': 'slot', '서브 색': 'sub', '메인 요구': ('main', 0, 1000), '서브 요구': ('need', 0, 1000)})
    colors = {'창': 'BOG', '망치': 'GRB', '도': 'ORB', '대검': 'RGO'}  # 메인, 서브 A, 서브 B (대장장이 4.2)
    for slot, n in needs.items():
        places[f'need.{slot}'] = f'"색 요구" 시트의 {slot}번'
        if n['sub'] not in ('—', '서브 A', '서브 B'):
            raise SheetError(f'"색 요구" 시트 {slot}번의 서브 색 "{n["sub"]}"은(는) —, 서브 A, 서브 B 중 하나여야 합니다')
        v[f'need.{slot}.main'] = n['main']
        v[f'need.{slot}.sub'] = '—' if n['sub'] == '—' else f'서브{n["sub"][-1]} {plain(n["need"])}'
        for weapon, (main, a, b) in colors.items():
            v[f'need.{slot}.{weapon}'] = f'{main} {plain(n["main"])}' + ('' if n['sub'] == '—' else f' + {a if n["sub"][-1] == "A" else b} {plain(n["need"])}')
    v['_needs'] = needs
    v['_rows'] = places
    return v


def economy_after_blessing(known, reward, tiers, effects):
    """경제 기획서의 표 가운데 축복 수치가 있어야 나오는 것."""
    rows, got, spent, quest = [], 0, 0, known['_eco']['quest']
    for stage, runs in zip(known['_eco']['stages'], known['_eco']['soul']):
        gain = runs * (reward['중하'] + quest)
        got, spent = got + gain, spent + stage['color']
        rows.append([stage['name'], comma(gain), comma(stage['color']), comma(got), comma(spent), comma(got - spent)])
    v = {'eco.color': grid(['챕터', '얻는 양', '필요한 양', '누적 획득', '누적 소모', '남는 양'], rows)}
    gift, pain = effects['GROLM', 'GIFT']['base'], effects['GROLM', 'PAIN']['base']
    spend = known['eco.price.핵심'] + known['eco.price.지원']
    v['eco.grolm'] = grid(['무기', '챕터당 치명타'] + [f'{t["name"]}단계' for t in (tiers[0], tiers[-1])], [
        [w, show(known[f'eco.crits.{w}'], 'r0')] + [show(known[f'eco.crits.{w}'] * round_half(gift * t['gift']) - spend * pain * t['pain'], '+r0') + ' 골드' for t in (tiers[0], tiers[-1])]
        for w in BASE_WEAPONS])
    return v


def blessing(path, known):
    """축복 기획서의 단계, 은총과 대가, 시련, 상수, 화면 문구."""
    v, places = {}, {}
    const = table(path, '상수', {'key': 'key', '값': 'value', '설명': 'note'})
    numbers = {'color_cap': 1, 'reward_ratio_low_mid': 0, 'reward_ratio_mid': 0, 'reward_ratio_top': 0, 'band_low_mid_max': 0, 'band_mid_max': 0, 'low_hp_threshold': 0, 'move_speed_mult_floor': -1,
               'idle_regen_delay_sec': 0}
    c = {}
    for key, low in numbers.items():
        try:
            c[key] = float(const[key]['value'])
            if c[key] < low:
                raise ValueError
        except KeyError:
            raise SheetError(f'"상수" 시트에 "{key}" 줄이 없습니다') from None
        except ValueError:
            raise SheetError(f'"상수" 시트의 {key} 값 "{const[key]["value"]}"은(는) {low} 이상의 숫자여야 합니다') from None
        v['c.' + key] = c[key]
    # 런당 공급 4줄은 경제.xlsx 에서 계산한 값을 넣는다
    for key, name, note in (('run_combat_rooms', 'eco.rooms', '런당 전투방 수 가정'), ('run_mobs', 'eco.mobs', '런당 처치 가능 몹 수 가정'),
                            ('mob_type_count', 'eco.kinds', '등장 몹 종류 수'), ('run_gold', 'eco.gold', '런당 평균 획득 골드 가정')):
        if key in const:
            raise SheetError(f'"상수" 시트의 {key} 줄을 지워 주세요. 이 값은 경제.xlsx 에서 계산합니다')
        c[key] = v['c.' + key] = round_half(known[name])
        const[key] = {'value': plain(c[key]), 'note': note}
    cap = c['color_cap']
    levels = {'중하': 'low_mid', '중': 'mid', '최상': 'top'}
    reward = {}
    for name, key in levels.items():
        got = reward[name] = round_half(cap * c['reward_ratio_' + key])
        if got < 1:
            raise SheetError(f'"상수" 시트의 reward_ratio_{key}가 너무 작아 보상이 0이 됩니다')
        v[f'reward.{key}'], v[f'reward.{key}.runs'] = got, math.ceil(cap / got)
        const[f'reward_ratio_{key}']['note'] = const[f'reward_ratio_{key}']['note'].replace('{보상}', show(got, '+'))
    for key, row in const.items():
        places[f'const.{key}'] = f'"상수" 시트의 {key}'
        v[f'const.{key}.value'], v[f'const.{key}.note'] = escape(row['value']), escape(row['note'])
    v['supply.mobs'] = ' · '.join(f'{name} {show(known["eco.kill." + name], "r0")}' for name in ('개', '박쥐', '돌벌레'))

    tiers = table(path, '단계', {'단계': 'name', '최소 수치': ('low', 0, 100000), '최대 수치': ('high', 0, 100000),
                               'GIFT 배율': ('gift', 0, 100), 'PAIN 배율': ('pain', 0, 100)})
    if list(tiers) != ['I', 'II', 'III', 'IV']:
        raise SheetError('"단계" 시트의 줄은 I, II, III, IV 순서여야 합니다')
    steps, start = list(tiers.values()), 0
    for t in steps:
        if t['low'] != start or t['high'] < t['low']:
            raise SheetError(f'"단계" 시트의 {t["name"]}단계는 최소 수치가 {plain(start)}이고 최대 수치가 그 이상이어야 합니다. 단계 사이가 비거나 겹치면 안 됩니다')
        start = t['high'] + 1
    if steps[-1]['high'] != cap:
        raise SheetError(f'"단계" 시트의 IV단계 최대 수치는 색 수치 상한 {plain(cap)}과 같아야 합니다')
    for a, b in zip(steps, steps[1:]):
        gift, pain = round(b['gift'] - a['gift'], 6), round(b['pain'] - a['pain'], 6)
        if pain < gift:
            raise SheetError(f'"단계" 시트의 {a["name"]} → {b["name"]} 구간에서 PAIN 증가폭 {plain(pain)}이(가) GIFT 증가폭 {plain(gift)}보다 작습니다. PAIN이 같거나 커야 합니다')
        v[f'tier.{b["name"]}.dgift'], v[f'tier.{b["name"]}.dpain'] = gift, pain
    for t in steps:
        key = f'tier.{t["name"]}.'
        v |= {key + 'gift': t['gift'], key + 'pain': t['pain'], key + 'wide': f'{plain(t["low"])} ~ {plain(t["high"])}', key + 'range': f'{plain(t["low"])}~{plain(t["high"])}'}
    v['tier.gifts'], v['tier.pains'] = ('/'.join(show(t[k], '.1') for t in steps) for k in ('gift', 'pain'))
    v['tier.starts'] = '/'.join(plain(t['low']) for t in steps[1:])
    v['tier.edges'] = ' / '.join(f'{plain(t["low"] - 1)} / {plain(t["low"])}' for t in steps[1:])

    effects = table(path, '은총과 대가', {'신': 'god', '종류': 'side', '변수': 'target', '값 유형': 'kind', '기반값': ('base', -1000, 1000), '카드 문구': 'text'}, keys=2)
    digits = {'비율': 2, '소수': 2, '정수': 0}
    for (god, side), e in effects.items():
        spot = f'"은총과 대가" 시트의 {god} {side}'
        if side not in ('GIFT', 'PAIN') or e['kind'] not in digits:
            raise SheetError(f'{spot}: 종류는 GIFT나 PAIN, 값 유형은 {", ".join(digits)} 중 하나여야 합니다')
        if e['kind'] == '비율' and abs(e['base']) > 1:
            raise SheetError(f'{spot} 기반값 {plain(e["base"])}은(는) {plain(e["base"] * 100)}%라는 뜻이 됩니다. 8%라면 8% 또는 0.08로 적어 주세요')
        key = f'bless.{god}.{side}.'
        places[key[:-1]] = spot
        v[key + 'base'], v[key + 'target'] = show(e['base']), escape(e['target'])
        for t in steps:
            value = round_half(e['base'] * t[side.lower()], digits[e['kind']])
            v[key + t['name']] = value
            v[f'{key}{t["name"]}.card'] = escape(e['text']).replace('{v}', plain(round_half(value * 100) if e['kind'] == '비율' else value))

    gods = table(path, '신', {'god_id': 'id', '색': 'color', '순서': ('order', 1, 99), '이름': 'name', '칭호': 'title', '별칭': 'epithet', 'UI 색': 'ui'})
    for key, g in gods.items():
        places[f'god.{key}'] = f'"신" 시트의 {key}'
        v |= {f'god.{key}.{k}': g[k] if k == 'order' else escape(g[k]) for k in ('color', 'order', 'name', 'title', 'epithet')}
        if len(g['ui']) != 7 or g['ui'][0] != '#' or any(x not in '0123456789abcdefABCDEF' for x in g['ui'][1:]):
            raise SheetError(f'"신" 시트의 {key} UI 색 "{g["ui"]}"은(는) #FC1933 같은 모양이어야 합니다')
        v[f'god.{key}.ui'] = f'<span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:{g["ui"]};vertical-align:middle"></span> {g["ui"]}'

    kinds = table(path, '시련 유형', {'type_id': 'id', '엔진 이벤트': 'event', '쓰는 파라미터': 'uses?', '단위': 'unit', '집계': 'count', '판정 규칙': 'rule'})
    for key, k in kinds.items():
        places[f'kind.{key}'] = f'"시련 유형" 시트의 {key}'
        v |= {f'kind.{key}.{n}': escape(k[n] or '-') for n in ('event', 'uses', 'unit', 'count', 'rule')}

    trials = table(path, '시련', {'신': 'god', '난이도': 'level', '이름': 'name', '조건 문구': 'text', '유형': 'kind', '목표': ('goal', 1, BIG),
                                '보조값': ('param?', 0, BIG), '자격': 'need?', '비고': 'note?'}, keys=3)
    worst = known['eco.worst']  # 시련 5.4: 무기에 따라 갈리는 목표는 가장 불리한 기본 무기로 잰다
    supply = {'kill_any': known['eco.mobs'], 'collect_gold': known['eco.gold'], 'hold_gold_at_boss': known['eco.goldmap'],
              'hit': known[f'eco.hits.{worst}'], 'crit_hit': known[f'eco.crits.{worst}']}
    targets = {'dogs': '개', 'stone bugs': '돌벌레', 'bats': '박쥐'}  # kill_mob 의 조건 문구에 나오는 몹
    changes, before = [], known['_eco']['old'].get('시련', {})
    color, order = {g['name'].upper(): g['color'] for g in gods.values()}, {}
    for t in trials.values():
        spot = f'"시련" 시트의 {t["name"]}'
        if t['level'] not in levels:
            raise SheetError(f'{spot} 난이도 "{t["level"]}"은(는) 중하, 중, 최상 중 하나여야 합니다')
        if t['kind'] not in kinds:
            raise SheetError(f'{spot} 유형 "{t["kind"]}"이(가) "시련 유형" 시트에 없습니다')
        if '{보조값}' in t['text'] and t['param'] is None:
            raise SheetError(f'{spot} 조건 문구가 보조값을 쓰는데 보조값 칸이 비어 있습니다')
        order[t['god']] = order.get(t['god'], 0) + 1
        key = f'trial.{t["god"]}.{order[t["god"]]}.'
        places[key[:-1]] = spot
        param = '' if t['param'] is None else percent(t['param']) if 0 < t['param'] < 1 else plain(t['param'])
        have = supply.get(t['kind'])
        if t['kind'] == 'kill_mob':
            have = next((known[f'eco.kill.{mob}'] for word, mob in targets.items() if word in t['text']), None)
        load = show(t['goal'] / have, '%r0') if have else ''
        if t['name'] in before:
            low, high = {'중하': (0, c['band_low_mid_max']), '중': (c['band_low_mid_max'], c['band_mid_max']), '최상': (c['band_mid_max'], 1)}[t['level']]
            ok = low < t['goal'] / have <= high
            changes.append([f'{t["god"]} {escape(t["name"])}', t['level'], comma(before[t['name']]), show(before[t['name']] / have, '%r0'), f'<strong>{comma(t["goal"])}</strong>', load,
                            f'{show(low, "%")}~{show(high, "%")}', '<span class="ok-tag">충족</span>' if ok else '<span class="status status-review">벗어남</span>'])
        fills = {'목표': comma(t['goal']), '보조값': param, '부하': load, '불리한 무기': worst,
                 '돌벌레 방어력': plain(known['mon.돌벌레.def']), '대검 초당 타수': show(known['wp.대검.rate'], '.2')}

        def fill(text):
            for name, value in fills.items():
                text = text.replace('{' + name + '}', value)
            return escape(text)
        v |= {key + 'level': t['level'], key + 'name': escape(t['name']), key + 'text': fill(t['text']), key + 'kind': t['kind'],
              key + 'reward': f'{color.get(t["god"], "?")} {show(reward[t["level"]], "+")}',
              key + 'need': f'<code>{escape(t["need"])}</code>' if t['need'] else '—', key + 'note': fill(t['note']) if t['note'] else '—'}

    v['eco.trials'] = grid(['시련', '난이도', '조정 전', '조정 전 부하', '지금', '지금 부하', '난이도 기준', '판정'], changes)
    v |= economy_after_blessing(known, reward, steps, effects) | color_flow(known, reward, cap)

    for key, t in table(path, '화면 문구', {'text_id': 'id', '화면': 'screen', '문구': 'text', '위치': 'where'}).items():
        places[f'ui.{key}'] = f'"화면 문구" 시트의 {key}'
        v |= {f'ui.{key}.{k}': escape(t[k]) for k in ('screen', 'text', 'where')}
    v['_data'] = {**known['_data'], 'eco': {**known['_data']['eco'], 'color': v['_color']}, 'tiers': {k: [t[k] for t in steps] for k in ('gift', 'pain')}}
    v['_rows'] = places
    return v


ITEM_FORMS = {'비율': percent, '배율': percent, '배': lambda x: plain(x) + '배', '계수': lambda x: '공격력의 ' + percent(x), '초': lambda x: plain(x) + '초',
              '횟수': lambda x: plain(x) + '회', '칸': lambda x: plain(x) + '칸', '각도': lambda x: f'초당 {plain(x)}도', '수치': plain}  # 효과 유형의 값 형식


def items(path, _):
    """콘텐츠 9장의 아이템, 태그, 효과 표. 줄 수가 달라져도 되도록 표를 통째로 만든다."""
    def split(text):
        return [t.strip() for t in (text or '').split(',') if t.strip()]

    tags = table(path, '태그', {'태그': 'name', '뜻': 'text'})
    triggers = table(path, '발동', {'발동': 'id', '시점': 'when', '판정 규칙': 'rule'})
    kinds = table(path, '효과 유형', {'효과': 'id', '값 형식': 'value', '보조값 형식': 'param', '계산': 'rule'})
    const = table(path, '상수', {'key': 'key', '값': 'value', '설명': 'note'})
    goods = table(path, '아이템', {'id': 'id', 'name': 'name', 'disc': 'text', 'gold': ('gold', 0, 9999), 'tag': 'tag?', 'icon': 'icon', '임의': 'draft?'})
    if 'debuff_status' not in const:
        raise SheetError('"상수" 시트에 "debuff_status" 줄이 없습니다')
    for k in kinds.values():
        for part in ('value', 'param'):
            if k[part] not in (*ITEM_FORMS, '태그', '색', '없음'):
                raise SheetError(f'"효과 유형" 시트의 {k["id"]}: 형식 "{k[part]}"을(를) 알 수 없습니다. {", ".join(ITEM_FORMS)}, 태그, 색, 없음 중 하나여야 합니다')
    for g in goods.values():
        g['tags'], g['fx'] = split(g['tag']), []
        lost = [t for t in g['tags'] if t not in tags]
        if lost:
            raise SheetError(f'"아이템" 시트의 {g["id"]}: 태그 "{lost[0]}"이(가) "태그" 시트에 없습니다')

    # 한 아이템이 여러 줄을 가질 수 있어 id, 발동, 효과를 묶어 줄 이름으로 쓴다
    effects = table(path, '효과', {'id': 'id', '발동': 'trigger', '효과': 'kind', 'name': 'name', '조건': 'when?', '확률': ('chance?', 0, 1),
                                 '값': 'value?', '보조값': 'param?', '임의': 'draft?'}, keys=3)
    for e in effects.values():
        spot = f'"효과" 시트의 {e["id"]} {e["kind"]}'
        if e['id'] not in goods or goods[e['id']]['name'] != e['name']:
            raise SheetError(f'{spot}: id와 name이 "아이템" 시트와 맞지 않습니다')
        if e['trigger'] not in triggers or e['kind'] not in kinds:
            raise SheetError(f'{spot}: 발동과 효과는 "발동", "효과 유형" 시트에 있는 이름이어야 합니다')
        if e['when'] and not re.fullmatch(r'상태:.+|디버프 수:[1-9]', e['when']):
            raise SheetError(f'{spot}: 조건 "{e["when"]}"은(는) "상태:침묵"이나 "디버프 수:2"처럼 적어야 합니다')
        for part, label in (('value', '값'), ('param', '보조값')):
            form, raw = kinds[e['kind']][part], e[part]
            if (form == '없음') != (raw is None):
                raise SheetError(f'{spot}: {label} 칸을 {"비워 두어야" if form == "없음" else "채워야"} 합니다')
            if form == '태그' and raw not in tags:
                raise SheetError(f'{spot}: 태그 "{raw}"이(가) "태그" 시트에 없습니다')
            if form == '색' and raw not in ('B', 'G', 'O', 'R'):
                raise SheetError(f'{spot}: 색 "{raw}"은(는) B, G, O, R 중 하나여야 합니다')
            if form in ITEM_FORMS:
                try:
                    number = float(raw)
                except ValueError:
                    raise SheetError(f'{spot}: {label} "{raw}"은(는) 숫자여야 합니다') from None
                if form == '비율' and abs(number) > 1:
                    raise SheetError(f'{spot}: {label} {raw}은(는) {percent(number)}라는 뜻이 됩니다. 30%라면 30% 또는 0.3으로 적어 주세요')
                e[part + '_raw'], e[part] = number, ITEM_FORMS[form](number)
        e['chance'] = None if e['chance'] is None else percent(e['chance'])
        goods[e['id']]['fx'].append(e)

    draft = ' <span class="arb">임의</span>'
    art = path.parents[2] / 'site' / 'assets' / 'img' / 'art'
    rows = []
    for g in goods.values():
        first = g['fx'][0] if g['fx'] else {}
        text = g['text']
        for slot, value in {'확률': first.get('chance'), '값': first.get('value'), '보조값': first.get('param'), '조건': (first.get('when') or '').partition(':')[2]}.items():
            if '{' + slot + '}' in text:
                if not value:
                    raise SheetError(f'"아이템" 시트의 {g["id"]}: disc가 {{{slot}}}을(를) 쓰는데 "효과" 시트에 그 값이 없습니다')
                text = text.replace('{' + slot + '}', value)
        picture = next((f for f in (f'item_{g["icon"][:-4]}.webp', f'goods_{g["icon"][:-4]}.webp') if (art / f).is_file()), None)
        shown = f'<img src="assets/img/art/{picture}" alt="" loading="lazy">' if picture else '<span class="status status-tbd">미제작</span><br>'
        rows.append([f'<code>{escape(g["id"])}</code>', f'<td class="pic">{shown}{escape(g["name"])}</td>',
                     escape(text) + ('' if g['fx'] else ' <span class="status status-tbd">[TBD]</span>'),
                     comma(g['gold']) + (draft if 'gold' in split(g['draft']) else ''), ' · '.join(map(escape, g['tags'])) or '—'])
    v = {'item.list': grid(['id', 'name', 'disc', 'gold', 'tag'], rows)}
    v['item.tags'] = grid(['태그', '뜻', '아이템'], [[f'<strong>{escape(t["name"])}</strong>', escape(t['text']),
                          ' · '.join(escape(g['name']) for g in goods.values() if t['name'] in g['tags']) or '—'] for t in tags.values()])

    def cell(e, part, label):
        return '—' if e[part] is None else escape(e[part]) + (draft if label in split(e['draft']) else '')
    v['item.effects'] = grid(['아이템', '발동', '조건', '효과', '확률', '값', '보조값'], [
        [escape(e['name']), f'<code>{e["trigger"]}</code>', escape(e['when'] or '—'), f'<code>{e["kind"]}</code>',
         cell(e, 'chance', '확률'), cell(e, 'value', '값'), cell(e, 'param', '보조값')] for g in goods.values() for e in g['fx']])
    v['item.triggers'] = grid(['발동', '시점', '판정 규칙'], [[f'<code>{t["id"]}</code>', escape(t['when']), escape(t['rule'])] for t in triggers.values()])
    v['item.kinds'] = grid(['효과', '값', '보조값', '계산'], [[f'<code>{k["id"]}</code>', *(k[p] if k[p] != '없음' else '—' for p in ('value', 'param')), escape(k['rule'])] for k in kinds.values()])
    v['item.debuffs'] = ' · '.join(map(escape, split(const['debuff_status']['value'])))
    v['item.total'], v['item.passive'] = len(goods), sum(g['gold'] for g in goods.values() if g['fx'] and '소모품' not in g['tags'])
    v['_goods'] = [{'name': g['name'], 'tags': g['tags'], 'gold': g['gold'], 'heal': next((e['value_raw'] for e in g['fx'] if e['kind'] == 'heal_max_hp'), 0),
                    'color': next((e['value_raw'] for e in g['fx'] if e['kind'] == 'temp_color_add'), 0)}
                   for g in goods.values()]  # 경제 기획서가 쓴다
    for e in effects.values():
        if e['kind'] == 'attack_add_per_tag':
            count = sum(e['param'] in g['tags'] for g in goods.values())
            v['item.pertag.count'], v['item.pertag.max'] = count, count * e['value_raw']
    return v


def game_data(values):
    """계산기와 그래프가 읽는 자바스크립트 파일."""
    def tidy(x):
        if isinstance(x, dict):
            return {k: tidy(y) for k, y in x.items()}
        if isinstance(x, list):
            return [tidy(y) for y in x]
        return (int(x) if x == int(x) else round(x, 6)) if isinstance(x, float) else x
    parts = [f'  {json.dumps(k)}: ' + json.dumps(tidy(part), ensure_ascii=False) for k, part in values['_data'].items()]
    return '// tools/build.py 가 data/sheets 의 엑셀로 만든 파일이다. 직접 고치지 않는다.\nwindow.GDD_DATA = {\n' + ',\n'.join(parts) + '\n};\n'


# 엑셀 파일과 값을 만드는 함수. 뒤의 함수는 앞에서 만든 값을 쓸 수 있으므로 순서를 지킨다
BOOKS = [('전투수치.xlsx', combat), ('무기강화.xlsx', weapon_upgrade), ('무기효과.xlsx', weapon_effects), ('아이템.xlsx', items),
         ('경제.xlsx', economy), ('축복.xlsx', blessing)]
