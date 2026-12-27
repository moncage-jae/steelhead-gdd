"""경제 기획서의 표와 그래프 값을 계산한다. rules.py 의 BOOKS 가 불러 쓴다.

계산 순서는 기획서의 파생 순서와 같다: 시간 → 방 체력 → 몹 수 → 골드 · 소울 → 비용 → 판 수 → 플레이 시간.
"""
import math

from growth import growth
from sheets import SheetError, comma, escape, percent, round_half, show, table

BOSS = '에스카톤'
BASE_WEAPONS = ('창', '도', '망치', '대검')
BIG = 10_000_000


def grid(heads, rows, cls=''):
    """표 하나를 HTML 로 만든다. 칸이 <td 로 시작하면 그대로 쓴다."""
    return (f'<div class="table-wrapper"><table{cls}><thead><tr>' + ''.join(f'<th>{h}</th>' for h in heads) + '</tr></thead><tbody>\n'
            + '\n'.join('<tr>' + ''.join(c if str(c).startswith('<td') else f'<td>{c}</td>' for c in r) + '</tr>' for r in rows) + '\n</tbody></table></div>')


def heat(value, text, middle, top):
    """기준보다 크면 붉게, 작으면 푸르게 칠한 칸. 숫자를 함께 적어 색을 몰라도 읽힌다."""
    far = max(-1, min(1, (value - middle) / (top - middle)))
    color, share = ('--red-raw' if far > 0 else '--blue-raw'), round(abs(far) * 42)
    return f'<td style="background:color-mix(in srgb, var({color}) {share}%, var(--surface))">{text}</td>'


def verdict(ok, good='충족', bad='벗어남'):
    return f'<span class="ok-tag">{good}</span>' if ok else f'<span class="status status-review">{bad}</span>'


def one(value):
    return f'{round_half(value, 1):,.1f}'


def minutes(value):
    return f'{one(value / 60)}시간' if value >= 90 else f'{round_half(value):.0f}분'


def upgrade_luck(steps, low=0.1, high=0.9):
    """강화 단계 묶음에 드는 소울의 분포에서 운이 좋은 쪽과 나쁜 쪽 10% 지점. 비용은 5 단위다."""
    size = int(sum(cost / rate for cost, rate in steps) * 3 / 5) + 1
    chance = [1.0] + [0.0] * size
    for cost, rate in steps:
        jump, after = int(cost / 5), [0.0] * (size + 1)
        for i in range(jump, size + 1):  # 성공할 때까지 같은 비용을 되풀이해서 낸다
            after[i] = rate * chance[i - jump] + (1 - rate) * after[i - jump]
        chance = after
    ends, total = [], 0.0
    marks = [low, high]
    for i, p in enumerate(chance):
        total += p
        while marks and total >= marks[0] - 1e-9:
            ends.append(i * 5)
            marks.pop(0)
    return ends


def economy(path, known):
    """경제 기획서의 수입, 비용, 판 수, 난이도 표."""
    base = table(path, '기준값', {'항목': 'name', '값': ('value', 0, BIG), '단위': 'unit?', '성격': 'kind', '설명': 'note'})

    def b(name):
        if name not in base:
            raise SheetError(f'"기준값" 시트에 "{name}" 줄이 없습니다')
        if base[name]['value'] <= 0:
            raise SheetError(f'"기준값" 시트의 {name}은(는) 0보다 커야 합니다')
        return base[name]['value']
    rooms, second, map_min, points, step = b('전투방 수'), b('방 클리어 시간'), b('맵 시간'), b('방 난이도 점수'), b('핵심 지점 배율')
    atk, hp, defense, floor, chhp = (known['p.' + k] for k in ('atk', 'hp', 'def', 'floor', 'chhp'))

    # 1. 방 구성에서 평균 몹
    mix = {name: row['count'] for name, row in table(path, '방 구성', {'몬스터': 'name', '배치 수': ('count', 0, BIG)}).items()}
    lost = [name for name in mix if f'mon.{name}.hp' not in known or name == BOSS]
    if lost:
        raise SheetError(f'"방 구성" 시트의 "{lost[0]}"이(가) 전투수치.xlsx 의 몬스터 시트에 없습니다')
    count = sum(mix.values())
    if not count:
        raise SheetError('"방 구성" 시트의 배치 수가 모두 0입니다')
    mon = {name: {k: known[f'mon.{name}.{k}'] for k in ('hp', 'def', 'gold', 'soul')} for name in (*mix, BOSS)}
    for m in mon.values():
        m['score'] = max(1, round_half(m['hp'] / 100))

    def mean(key):
        return sum(mon[n][key] * c for n, c in mix.items()) / count
    survey = [r['score'] for r in table(path, '방 점수', {'방': 'id', '점수': ('score', 0, 1000)}).values()]

    # 2. 챕터 하나의 몹 수와 수입
    per_room = points / mean('score')
    mobs = per_room * rooms
    kills = {n: mobs * c / count for n, c in mix.items()}
    gold_map, soul_map = mobs * mean('gold'), mobs * mean('soul')
    gold, soul = gold_map + mon[BOSS]['gold'], soul_map + mon[BOSS]['soul']
    need = points * 100 / (atk * second)  # 방 하나를 목표 시간 안에 비우는 데 필요한 가동률
    v = {'eco.rooms': rooms, 'eco.second': second, 'eco.map': map_min, 'eco.points': points, 'eco.step': step, 'eco.limit': b('판 수 상한'),
         'eco.roomhp': points * 100, 'eco.uptime': need, 'eco.score': mean('score'), 'eco.avghp': mean('hp'), 'eco.avggold': mean('gold'),
         'eco.avgsoul': mean('soul'), 'eco.perroom': per_room, 'eco.mobs': mobs, 'eco.goldmap': gold_map, 'eco.gold': gold, 'eco.soulmap': soul_map,
         'eco.soul': soul, 'eco.kinds': len(mix), 'eco.survey': sum(survey) / len(survey), 'eco.surveyn': len(survey),
         'eco.surveylow': sum(s < 15 for s in survey), 'eco.reset': b('초기화 소울'), 'eco.quest': gold * b('의뢰 골드 비율'),
         'eco.bossgold': mon[BOSS]['gold'], 'eco.bosssoul': mon[BOSS]['soul'], 'eco.bosshp': mon[BOSS]['hp']}
    v |= {f'eco.kill.{n}': k for n, k in kills.items()}

    old = {}
    for (group, name), row in table(path, '조정 전', {'구분': 'group', '항목': 'name', '값': ('value', 0, BIG)}, keys=2).items():
        old.setdefault(group, {})[name] = row['value']
    lost = [n for n in mon if n not in old.get('소울', {})]
    if lost:
        raise SheetError(f'"조정 전" 시트에 소울 {lost[0]} 줄이 없습니다')
    v['eco.oldsoul'] = sum(kills[n] * old['소울'][n] for n in mix) + old['소울'][BOSS]

    v['eco.mobs.table'] = grid(['몬스터', '체력', '난이도 점수', '챕터당 처치', '골드', '소울', '챕터 골드', '챕터 소울'], [
        [n, comma(mon[n]['hp']), comma(mon[n]['score']), one(kills[n]), comma(mon[n]['gold']), comma(mon[n]['soul']), comma(kills[n] * mon[n]['gold']),
         comma(kills[n] * mon[n]['soul'])] for n in sorted(mix, key=lambda n: -kills[n] * mon[n]['soul'])]
        + [[BOSS, comma(mon[BOSS]['hp']), '—', '1', comma(mon[BOSS]['gold']), comma(mon[BOSS]['soul']), comma(mon[BOSS]['gold']), comma(mon[BOSS]['soul'])],
           ['<td><strong>합계</strong></td>', '—', '—', one(mobs + 1), '—', '—', f'<strong>{comma(gold)}</strong>', f'<strong>{comma(soul)}</strong>']])

    def per100(name, value):
        return value / mon[name]['hp'] * 100
    v['eco.soul.changes'] = grid(['몬스터', '체력', '소울', '체력 100당 소울'], [
        [n, comma(mon[n]['hp']), f'{comma(old["소울"][n])} → <strong>{comma(mon[n]["soul"])}</strong>',
         f'{show(per100(n, old["소울"][n]), ".2")} → {show(per100(n, mon[n]["soul"]), ".2")}'] for n in mon])

    # 3. 상점
    ranks = table(path, '아이템 등급', {'등급': 'name', '가격': ('price', 1, BIG), '설명': 'note'})
    goods = known['_goods']
    build = [g for g in goods if not {'소모품', '재화'} & set(g['tags'])]
    prices = {r['price']: r for r in ranks.values()}
    lost = [g for g in build if g['gold'] not in prices]
    if lost:
        raise SheetError(f'아이템.xlsx 의 {lost[0]["name"]} 가격 {comma(lost[0]["gold"])}이(가) "아이템 등급" 시트에 없습니다. 두 파일의 가격을 맞춰 주세요')
    for r in ranks.values():
        r['goods'] = [g['name'] for g in build if g['gold'] == r['price']]
        v[f'eco.price.{r["name"]}'] = r['price']
        v[f'eco.old.{r["name"]}'] = old['가격'][r['name']]
    v['eco.goodsprice'] = '·'.join(sorted({comma(g['gold']) for g in goods if '재화' in g['tags']}))
    whole = sum(g['gold'] for g in build)
    v['eco.whole'], v['eco.goods'] = whole, len(build)
    v['eco.wholeold'] = whole_old = sum(old['가격'][r['name']] * len(r['goods']) for r in ranks.values())
    v['eco.ranks'] = grid(['등급', '역할', '가격', '챕터 골드에서의 비율', '아이템'], [
        [r['name'], escape(r['note']), comma(r['price']), show(r['price'] / gold, '%r0'), f'{len(r["goods"])}종. ' + ' · '.join(map(escape, r['goods']))] for r in ranks.values()])
    foods = sorted((g for g in goods if g['heal']), key=lambda g: g['heal'])
    v['eco.food'] = grid(['소모품', '회복', '가격', '회복 1%당 골드'], [
        [escape(g['name']), percent(g['heal']), comma(g['gold']), one(g['gold'] / g['heal'] / 100)] for g in foods])
    v['eco.foodunit'] = sum(g['gold'] for g in foods) / sum(g['heal'] for g in foods) / 100
    paints = [g for g in goods if g['color']]
    if not paints or len({(g['gold'], g['color']) for g in paints}) != 1:
        raise SheetError('아이템.xlsx 의 물감은 가격과 색 수치가 모두 같아야 합니다')
    paint = paints[0]
    price = {k: r['price'] for k, r in ranks.items()}
    if set(price) != {'보조', '지원', '핵심'}:
        raise SheetError('"아이템 등급" 시트의 줄은 보조, 지원, 핵심이어야 합니다')
    baskets = [('핵심 1 + 지원 1', price['핵심'] + price['지원']), ('핵심 1 + 보조 1', price['핵심'] + price['보조']),
               ('지원 2 + 보조 1', price['지원'] * 2 + price['보조']), ('보조 4', price['보조'] * 4), ('핵심 2', price['핵심'] * 2)]
    v['eco.baskets'] = grid(['구매 조합', '합계', '챕터 0 상점 (남는 골드)', '챕터 1부터 (남는 골드)'], [
        [name, comma(cost)] + [f'{comma(have - cost)}' if have >= cost else f'살 수 없음 ({comma(cost - have)} 부족)' for have in (gold_map, gold)] for name, cost in baskets])
    wallet = [gold_map + gold * n for n in range(5)]  # 상점은 보스방 앞이라 그 챕터의 보스 골드는 다음 챕터에서 쓴다
    left = [gold_map - price['핵심'] - price['보조'], gold - price['핵심'] - price['지원']]
    v |= {'eco.paint': paint['color'], 'eco.paintgold': paint['gold'], 'eco.paintshare': paint['gold'] / gold, 'eco.paintleft': min(left), 'eco.paintcount': min(left) // paint['gold']}
    v['eco.wallet'], v['eco.walletshare'] = wallet[-1], wallet[-1] / whole
    v['eco.walletold'] = (old['공급']['런당 골드'] - mon[BOSS]['gold'] + old['공급']['런당 골드'] * 4) / whole_old

    # 4. 소울 비용
    stages = list(table(path, '성장 비용', {'챕터': 'name', '다음 핵심 지점': 'goal', '스킬트리 소울': ('tree', 0, BIG), '프리즘': ('prism', 0, 1000),
                                          '주색 색 수치': ('color', 0, 1000), '강화 단계': ('level', 1, 30), '강화 시작': ('from', 0, 29)}).values())
    if len(stages) != 5:
        raise SheetError('"성장 비용" 시트는 챕터 0~4의 다섯 줄이어야 합니다')
    steps = known['_steps']
    for s in stages:
        s['steps'] = steps[int(s['from']):int(s['level'])]
        s['forge'] = sum(cost / rate for cost, rate in s['steps'])
        s['luck'] = upgrade_luck(s['steps'])
        s['cost'] = s['tree'] + s['forge']

    # 5. 플레이 유형별 판 수와 시간. 앞 챕터는 매번 처음부터 다시 돈다
    fight = rooms * second / 60  # 맵 시간 가운데 전투에 쓰는 시간(분)
    walk = map_min - fight
    if walk < 0:
        raise SheetError('"기준값" 시트의 맵 시간이 전투방 수 × 방 클리어 시간보다 짧습니다')
    boss_dps = (known['dps.창독.top'] + sum(known[f'dps.{w}.top'] for w in BASE_WEAPONS[1:])) / len(BASE_WEAPONS)
    boss_min = mon[BOSS]['hp'] / (boss_dps * need) / 60
    v |= {'eco.walk': walk, 'eco.fight': fight, 'eco.bossdps': boss_dps, 'eco.bossmin': boss_min}

    def clock(chapter, growth, on_map=1.0, on_boss=1.0):
        slow = chhp ** chapter / step ** growth
        return (walk + fight * slow) * on_map + boss_min * slow * on_boss
    growth = b('챕터별 소울 배율')
    drops = [soul * growth ** n for n in range(5)]  # 챕터 하나를 깼을 때의 소울
    types = table(path, '플레이 유형', {'유형': 'name', '맵 진행': ('map', 0.01, 1), '보스전 진행': ('boss', 0, 1), '설명': 'note'})
    for t in types.values():
        t['flat'] = [soul * n + soul_map * t['map'] + (mon[BOSS]['soul'] if t['boss'] == 1 else 0) for n in range(5)]  # 배율이 없을 때
        t['soul'] = [sum(drops[:n]) + growth ** n * t['flat'][0] for n in range(5)]
        t['runs'] = [s['cost'] / got for s, got in zip(stages, t['soul'])]
        t['once'] = [sum(clock(k, n) for k in range(n)) + clock(n, n, t['map'], t['boss']) for n in range(5)]
        t['time'] = [r * m for r, m in zip(t['runs'], t['once'])]
    if list(types) != ['입문', '보통', '숙련']:
        raise SheetError('"플레이 유형" 시트의 줄은 입문, 보통, 숙련 순서여야 합니다')
    normal, limit = types['보통'], b('판 수 상한')
    v['eco.types'] = grid(['유형', '막힌 챕터에서 한 판', '첫 챕터 소울', '총 판 수', '총 플레이 시간'], [
        [t['name'], escape(t['note']), comma(t['soul'][0]), one(sum(t['runs'])), minutes(sum(t['time']))] for t in types.values()])
    v['eco.stages'] = grid(['챕터', '다음 핵심 지점', '스킬트리', '무기 강화', '합계', '막힌 판의 소울', '필요한 판 수', '한 판 시간', f'{comma(limit)}판 규칙'], [
        [s['name'], escape(s['goal']), comma(s['tree']), f'{comma(s["forge"])} <small>+{comma(s["from"])} → +{comma(s["level"])}</small>', f'<strong>{comma(s["cost"])}</strong>',
         comma(normal['soul'][n]), f'<strong>{one(normal["runs"][n])}</strong>', minutes(normal['once'][n]), verdict(normal['runs'][n] <= limit)] for n, s in enumerate(stages)])
    v['eco.runs'] = grid(['챕터'] + [f'{t} 판 수' for t in types] + [f'{t} 시간' for t in types], [
        [s['name']] + [one(t['runs'][n]) for t in types.values()] + [minutes(t['time'][n]) for t in types.values()] for n, s in enumerate(stages)]
        + [['<td><strong>합계</strong></td>'] + [f'<strong>{one(sum(t["runs"]))}</strong>' for t in types.values()] + [f'<strong>{minutes(sum(t["time"]))}</strong>' for t in types.values()]])
    v['eco.luck'] = grid(['구간', '기댓값', '운이 좋은 10%', '운이 나쁜 10%', '기댓값과의 차이를 판 수로'], [
        [f'+{comma(s["from"])} → +{comma(s["level"])}', comma(s['forge']), comma(s['luck'][0]), comma(s['luck'][1]),
         '차이 없음' if s['luck'][0] == s['luck'][1] else f'−{one((s["forge"] - s["luck"][0]) / normal["soul"][n])}판 ~ +{one((s["luck"][1] - s["forge"]) / normal["soul"][n])}판'] for n, s in enumerate(stages)])
    first = types['입문']
    v |= {'eco.runs0': normal['runs'][0], 'eco.runssum': sum(normal['runs']), 'eco.timesum': minutes(sum(normal['time'])), 'eco.run4': minutes(normal['once'][4]),
          'eco.new0': first['runs'][0], 'eco.new0tree': stages[0]['tree'] / first['soul'][0], 'eco.newsoul': first['soul'][0], 'eco.stuck0': normal['soul'][0],
          'eco.stuck4': normal['soul'][4], 'eco.incomex': normal['soul'][4] / normal['soul'][0], 'eco.costx': stages[4]['cost'] / stages[0]['cost'],
          'eco.cost0': stages[0]['cost'], 'eco.cost4': stages[4]['cost'], 'eco.back': sum(clock(k, 4) for k in range(4)),
          'eco.resetrate': b('초기화 소울') / first['soul'][0]}
    v['eco.runmax'], v['eco.runmin'] = max(normal['runs'][1:]), min(normal['runs'][1:])
    end = sum(cost / rate for cost, rate in steps[int(stages[-1]['level']):])
    v['eco.end'], v['eco.endruns'] = end, end / sum(drops)
    # 챕터 0만 되풀이할 때와 막힌 챕터까지 갈 때의 분당 소울
    farm = [soul / clock(0, n) for n in range(5)]
    deep = [got / once for got, once in zip(normal['soul'], normal['once'])]
    flat = [got / once for got, once in zip(normal['flat'], normal['once'])]
    v['eco.farm'] = grid(['막힌 챕터', '챕터 0 한 번', '챕터 0만 반복', '막힌 챕터까지 진행', '차이', '챕터마다 같은 소울이면'], [
        [s['name'], minutes(clock(0, n)), f'분당 {comma(farm[n])}', f'<strong>분당 {comma(deep[n])}</strong>', show(deep[n] / farm[n] - 1, '+%r0'), f'분당 {comma(flat[n])} <small>{show(flat[n] / farm[n] - 1, "+%r0")}</small>']
        for n, s in enumerate(stages)])
    v['eco.drops'] = grid(['챕터', '소울 배율', '일반 몹 (개 · 나무 · 돌벌레)', '보스', '챕터 하나의 소울', '막힌 판의 소울'], [
        [s['name'], show(growth ** n, 'x.2'), ' · '.join(one(mon[m]['soul'] * growth ** n) for m in ('개', '나무', '돌벌레')), comma(mon[BOSS]['soul'] * growth ** n), comma(drops[n]), comma(normal['soul'][n])]
        for n, s in enumerate(stages)])
    v |= {f'eco.drop.{n}': growth ** n for n in range(5)}
    v['eco.dropstep'], v['eco.farmflat'], v['eco.farmnow'] = growth, 1 - flat[4] / farm[4], deep[4] / farm[4] - 1
    v['eco.colorfarm'], v['eco.colordeep'] = clock(0, 4), normal['once'][4]
    node, node_cost = b('소울 노드 합계'), b('소울 노드 비용')
    v['eco.node.table'] = grid(['산 시점', '한 판에 더 버는 소울', '본전까지 걸리는 판 수', '그 뒤 남은 판 수', '판단'], [
        [s['name'], comma(normal['soul'][n] * node), one(node_cost / (normal['soul'][n] * node)), one(sum(normal['runs'][n:])),
         '이득' if sum(normal['runs'][n:]) > node_cost / (normal['soul'][n] * node) else '손해']
        for n, s in enumerate(stages)])
    v['eco.node'], v['eco.nodecost'] = node, node_cost

    # 6. 프리즘 조각. 반복 처치는 막힌 판마다 앞 챕터의 보스를 다시 잡는 것으로 센다
    got = spent = 0
    rows = []
    for n, s in enumerate(stages):
        again = n * normal['runs'][n] * b('프리즘 반복 처치')
        got, spent = got + again + b('프리즘 첫 처치'), spent + s['prism']
        rows.append([s['name'], one(again), comma(b('프리즘 첫 처치')), one(got), comma(spent), one(got - spent)])
    v['eco.prism'] = grid(['챕터', '반복 처치', '첫 처치', '누적 획득', '누적 필요', '남는 양'], rows)
    v['eco.prismgot'], v['eco.prismneed'], v['eco.prismleft'] = got, spent, got - spent

    # 7. 난이도. 압력 = 적 배율 ÷ 플레이어 배율
    def pressure(chapter, growth):
        return chhp ** chapter / step ** growth
    v['eco.heat'] = grid(['핵심 지점'] + [f'챕터 {n}' for n in range(5)], [
        [name] + [heat(math.log(pressure(n, g)), show(pressure(n, g), 'x.2'), 0, math.log(chhp ** 4)) for n in range(5)]
        for g, name in enumerate(('시작', '분화', '1차 핵심', '2차 핵심', '3차 핵심', '최종'))])
    v['eco.clear'] = grid(['챕터', '제때 성장', '한 지점 늦음', '성장 없음'], [
        [f'챕터 {n}'] + [f'{one(second * pressure(n, max(g, 0)))}초' for g in (n, n - 1, 0)] for n in range(5)])

    attack = {n: known[f'mon.{n}.atk'] for n in mon if isinstance(known[f'mon.{n}.atk'], float) and known[f'mon.{n}.atk']}
    order = sorted(attack, key=lambda n: -attack[n])
    top_hp, top_def = hp * (1 + b('체력 성장')), defense + b('방어 성장')

    def damage(name, chapter):
        """체력과 방어 노드를 챕터에 맞춰 고르게 찍어 온 플레이어가 받는 피해의 최대 체력 비율."""
        now_hp, now_def = hp + (top_hp - hp) * chapter / 4, defense + (top_def - defense) * chapter / 4
        raw = attack[name] * chhp ** chapter
        return max(raw - now_def, raw * floor) / now_hp

    v['eco.harm'] = grid(['공격'] + [f'챕터 {n}' for n in range(5)], [
        [name] + [heat(damage(name, n), f'{show(damage(name, n), "%r0")} <small>{math.ceil(1 / damage(name, n) - 1e-9)}타</small>', 0, 1.2) for n in range(5)] for name in order])
    v |= {'eco.tophp': top_hp, 'eco.topdef': top_def,
          'eco.hpgrow': b('체력 성장'), 'eco.defgrow': b('방어 성장'), 'eco.atkgrow': chhp ** 4}
    v['eco.bosstime'] = grid(['보스전 가동률', '챕터 보스와 같은 핵심 지점', '한 지점 늦음'], [
        [show(u, '%'), minutes_text(mon[BOSS]['hp'] / (boss_dps * u)), minutes_text(mon[BOSS]['hp'] * step / (boss_dps * u))] for u in (0.3, need, 0.7, 1.0)])

    parts = list(table(path, '방 예산', {'구간': 'name', '첫 방': ('first', 1, 100), '마지막 방': ('last', 1, 100), '점수': ('score', 0, 1000), '설명': 'note'}).values())
    plan = [next((p['score'] for p in parts if p['first'] <= n <= p['last']), None) for n in range(1, int(rooms) + 1)]
    if None in plan:
        raise SheetError(f'"방 예산" 시트에 {plan.index(None) + 1}번째 전투방이 들어갈 구간이 없습니다')
    if abs(sum(plan) / rooms - points) > 0.01:
        raise SheetError(f'"방 예산" 시트의 평균 {one(sum(plan) / rooms)}점이 "기준값" 시트의 방 난이도 점수 {show(points)}점과 다릅니다')
    v['eco.budget'] = grid(['구간', '전투방', '방당 점수', '방당 몹', '방 클리어 시간', '의도'], [
        [escape(p['name']), f'{comma(p["first"])}~{comma(p["last"])}', comma(p['score']), one(p['score'] / mean('score')), f'{one(p["score"] * 100 / (atk * need))}초', escape(p['note'])] for p in parts])

    # 8. 입력이 달라질 때
    now = sum(survey) / len(survey)
    boss_soul, rate = mon[BOSS]['soul'], soul_map / rooms / points
    cases = [('방 점수 15 (확정 범위의 하한)', 15 * rooms), (f'방 점수 {one(now)} (만들어 둔 방의 평균)', now * rooms), ('상점 방이 전투방 자리를 차지', points * (rooms - 1)),
             ('방 점수 25 (확정 범위의 상한)', 25 * rooms)]
    cases = [(name, total * rate + boss_soul, total * gold_map / rooms / points + mon[BOSS]['gold']) for name, total in cases] + [
        ('보스 소울을 조정 전 값으로', soul_map + old['소울'][BOSS], gold), ('소울 노드를 모두 찍음', soul * (1 + node), gold)]

    def runs0(name, value):
        """그 조건에서 챕터 0에 막힌 보통 플레이어의 판 수. 보스를 잡지 못하므로 보스 소울을 뺀다."""
        boss = old['소울'][BOSS] if name.startswith('보스 소울') else boss_soul * (1 + node) if name.startswith('소울 노드') else boss_soul
        return stages[0]['cost'] / (value - boss)
    v['eco.cases'] = grid(['달라지는 조건', '챕터 소울', '챕터 골드', '챕터 0의 판 수'], [['<td><strong>기준</strong></td>', comma(soul), comma(gold), one(normal['runs'][0])]] + [
        [name, f'{comma(s)} <small>{show(s / soul - 1, "+%r0")}</small>', f'{comma(g)} <small>{show(g / gold - 1, "+%r0") if abs(g - gold) > 0.5 else "같음"}</small>', one(runs0(name, s))] for name, s, g in cases])

    # 9. 무기마다 한 챕터를 도는 데 필요한 타격 수. 남는 피해는 버려지므로 몹마다 올림한다
    hits = {}
    for w in BASE_WEAPONS:
        dmg = known[f'wp.{w}.dmg']
        need_hits = {n: math.ceil(m['hp'] / max(dmg - m['def'], dmg * floor)) for n, m in mon.items()}
        hits[w] = sum(kills[n] * need_hits[n] for n in mix) + need_hits[BOSS]
        v[f'eco.hits.{w}'], v[f'eco.crits.{w}'] = hits[w], hits[w] * known['p.crit']
    v['eco.worst'] = min(hits, key=hits.get)

    v['eco.basis'] = grid(['항목', '값', '성격', '설명'], [
        [escape(r['name']), (percent(r['value']) if r['value'] < 1 else comma(r['value']) if r['value'] == int(r['value']) else show(r['value'])) + escape(r['unit'] or ''),
         r['kind'] if r['kind'] != '임의' else '<span class="arb">임의</span>', escape(r['note'])] for r in base.values()])
    income = known['_income']
    v['eco.cross'] = grid(['값', '이 문서의 계산', '쓰는 곳', '그 문서의 값', '대조'], [
        ['챕터 0의 소울', comma(soul), '<a class="xref" href="blacksmith.html#s3-3">대장장이 3.3</a>', comma(income), verdict(abs(income / soul - 1) <= 0.02, '일치', '차이 있음')],
        ['전투방 난이도 점수', comma(points), '<a class="xref" href="content.html#s5-8">콘텐츠 5.8</a>', '15~25', verdict(15 <= points <= 25, '일치', '차이 있음')],
        ['핵심 지점의 배율', show(step, 'x'), '<a class="xref" href="content.html#s12-7">콘텐츠 12.7</a>', show(chhp, 'x'), verdict(step == chhp, '일치', '차이 있음')]])
    v['_grow'] = {'income': {k: t['soul'] for k, t in types.items()}, 'short': soul_map * sum(plan[:int(b('보장 전투방'))]) / sum(plan), 'rooms': b('보장 전투방'),
                  'every': int(b('일찍 쓰러지는 간격')), 'stages': stages, 'steps': steps, 'first': b('프리즘 첫 처치'), 'old': old['스킬트리']}
    v['_eco'] = {'old': old, 'soul': normal['runs'], 'stages': stages, 'quest': b('의뢰 색 수치'),
                 'common': b('공통 노드 색 비용'), 'star': b('별 노드 색 조건'), 'paint': paint['color'], 'dye': b('염색공 색 수치'), 'fee': [round_half(got * b('염색공 소울 비율') / 50) * 50 for got in normal['soul']],
                 'income': normal['soul'], 'chapter': soul}
    v['_data'] = {**known['_data'], 'eco': {
        'mobs': {n: {'soul': mon[n]['soul'], 'old': old['소울'][n], 'hp': mon[n]['hp'], 'kills': kills.get(n, 1), 'gold': mon[n]['gold']} for n in mon},
        'gold': gold, 'goldMap': gold_map, 'soul': soul, 'limit': limit, 'whole': whole, 'wholeOld': whole_old, 'wallet': wallet,
        'survey': survey, 'plan': plan, 'baskets': baskets, 'second': second, 'step': step,
        'stages': [{'name': s['name'], 'goal': s['goal'], 'tree': s['tree'], 'forge': s['forge'], 'low': s['luck'][0], 'high': s['luck'][1], 'from': s['from'], 'to': s['level']} for s in stages],
        'types': {k: {'soul': t['soul'], 'runs': t['runs'], 'time': t['time'], 'once': t['once']} for k, t in types.items()},
        'harm': {n: [damage(n, k) for k in range(5)] for n in order},
        'farm': farm, 'deep': deep, 'flat': flat,
        'cases': [[name, s] for name, s, _ in cases]}}
    v['_rows'] = {}
    return v


def minutes_text(seconds):
    whole = int(round_half(seconds))
    return f'{whole // 60}분 {whole % 60:02d}초'


def lit(needs, main, paints=0, paint=0, dye=0):
    """켜지는 무기 효과의 수. 물감과 염색공을 세 색에 나누는 방법 가운데 가장 많이 켜지는 쪽."""
    best = 0
    for a in range(int(paints) + 1):
        for b in range(int(paints) - a + 1):
            for target in range(3):
                held = [main + (paints - a - b) * paint, a * paint, b * paint]
                held[target] += dye
                sub = {'—': 0, '서브 A': held[1], '서브 B': held[2]}
                best = max(best, sum(held[0] >= n['main'] and sub[n['sub']] >= n['need'] for n in needs.values()))
    return best


def color_flow(known, reward, cap):
    """경제 기획서 6장의 색 수치. 성장 노드는 챕터를 깰 때 한꺼번에 찍는다고 본다."""
    eco, needs = known['_eco'], known['_needs']
    stages, runs, quest, paint, dye, fee = (eco[k] for k in ('stages', 'soul', 'quest', 'paint', 'dye', 'fee'))
    names, costs, total = [s['name'] for s in stages], [s['color'] for s in stages], sum(s['color'] for s in stages)
    low, top = min(reward.values()), max(reward.values())
    # 의뢰는 유형 넷이 네 색에 하나씩 묶여 있다. 아무 의뢰나 받으면 주색은 넷 가운데 하나다
    ways = [('시련만', low), ('시련 + 아무 의뢰', low + quest / 4), ('시련 + 주색 의뢰', low + quest), ('최상 시련 + 주색 의뢰', top + quest)]

    def walk(gain):
        held, steps = 0, []
        for n, cost in zip(runs, costs):
            before = min(cap, held + n * gain)
            held = before - cost
            steps.append((before, held))
        return steps
    flows = {name: walk(gain) for name, gain in ways}
    base = [after for _, after in flows[ways[2][0]]]
    v = {'eco.color.total': total, 'eco.color.gain': low + quest, 'eco.color.runs': sum(runs), 'eco.color.costmin': min(costs), 'eco.color.costmax': max(costs),
         'eco.color.spare': cap - max(n['main'] for n in needs.values()), 'eco.color.back': max(costs) / (low + quest), 'eco.color.dye': dye, 
         'eco.color.low': min(base), 'eco.color.high': max(base), 'eco.color.common': eco['common'], 'eco.star': eco['star'],
         'eco.color.ring': 4 * (eco['common'] + eco['star']), 'eco.color.ringruns': 4 * (eco['common'] + eco['star']) / (low + quest),
         'eco.color.any': ways[1][1], 'eco.color.capruns': cap / (low + quest)}
    rows = []
    for name, gain in ways:
        short, waste = total - sum(runs) * gain, sum(runs) * gain - total - flows[name][-1][1]
        rows.append([name, show(gain, '+'), one(total / gain) + '판', f'<strong>{comma(short)} 모자람</strong>' if short > 0 else f'{comma(flows[name][-1][1])} 남음' + (f' <small>상한을 넘어 버린 양 {comma(waste)}</small>' if waste > 0.5 else ''),
                     ' / '.join(comma(max(0, after)) if after >= 0 else '부족' for _, after in flows[name])])
    v['eco.color.ways'] = grid(['얻는 방법', '한 판에 얻는 주색', f'주색 {comma(total)}까지의 판 수', f'{round_half(sum(runs)):.0f}판 뒤', '챕터마다 노드를 찍고 남는 양'], rows)

    # 챕터 n의 보스 앞. 앞 챕터까지 노드를 찍고 들어와, 상점마다 물감을 하나씩 샀다고 본다
    held = [low + quest] + base[:-1]
    plans = {'영구 색만': [lit(needs, h) for h in held],
             '물감': [lit(needs, h, n + 1, paint) for n, h in enumerate(held)],
             '물감 + 염색공': [lit(needs, h, n + 1, paint, dye) for n, h in enumerate(held)]}
    v['eco.color.lit'] = grid(['보스 앞', '영구 색', '물감', '염색공', '합계', *(f'{name}: 켜지는 칸' for name in plans)], [
        [names[n], comma(h), f'+{comma((n + 1) * paint)}', f'+{comma(dye)}', comma(min(cap, h + (n + 1) * paint + dye)), *(f'{plans[k][n]}칸' for k in plans)]
        for n, h in enumerate(held)])
    v['eco.color.now'], v['eco.color.then'], v['eco.color.mid'] = max(plans['영구 색만']), max(plans['물감 + 염색공']), max(plans['물감'])
    v['eco.color.topnow'] = max(lit(needs, after) for _, after in flows[ways[3][0]])
    v['eco.color.dyer'] = grid(['챕터', '값', '막힌 판에 버는 소울', '한 판 소울에서의 비율', '매판 이용하면 필요한 판 수'], [
        [name, f'{comma(fee[n])}소울', comma(got), show(fee[n] / got, '%r0'), f'{one(runs[n])} → {one(stages[n]["cost"] / (got - fee[n]))}']
        for n, (name, got) in enumerate(zip(names, eco['income']))])
    v['eco.color.fees'] = ' / '.join(comma(fee[n]) for n in range(len(names)))
    v['eco.color.feelow'], v['eco.color.feehigh'] = (f(fee[n] / got for n, got in enumerate(eco['income'])) for f in (min, max))
    v['eco.color.feeall'] = sum(fee)
    # 핵심 노드를 찍은 뒤 주색을 가장 높은 요구치까지, 서브 색 하나를 가장 낮은 요구치까지 채우는 판 수
    top_main, low_sub = max(n['main'] for n in needs.values()), min(n['need'] for n in needs.values() if n['need'])
    more = [(top_main - after + low_sub) / (low + quest) for after in base]
    cells = sum(n['main'] <= top_main and (n['sub'] == '—' or n['sub'] == '서브 A' and n['need'] <= low_sub) for n in needs.values())
    v['eco.full'] = grid(['챕터', '핵심 지점', '핵심 지점까지', '찍은 뒤 주색', '색을 채우는 판', '색까지 갖춘 판 수'], [
        [names[n], escape(stages[n]['goal']), f'{one(runs[n])}판', comma(base[n]), f'+{one(more[n])}판', f'<strong>{one(runs[n] + more[n])}판</strong>'] for n in range(len(names))])
    v |= {'eco.full.main': top_main, 'eco.full.sub': low_sub, 'eco.full.cells': cells, 'eco.full.low': min(r + m for r, m in zip(runs, more)), 'eco.full.high': max(r + m for r, m in zip(runs, more))}
    grown, chart = growth(known, low + quest, cap, grid, one, comma)
    v |= grown
    v['_color'] = {'full': more, 'grow': chart, 'flows': {name: [max(0, x) for pair in flows[name] for x in pair] for name in flows}, 'lit': plans, 'fees': fee, 'income': eco['income'],
                   'edges': sorted({n['main'] for n in needs.values()} - {0}), 'cap': cap}
    return v
