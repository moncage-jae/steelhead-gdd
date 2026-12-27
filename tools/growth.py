"""매판 하나는 영구 성장을 찍을 수 있는지 스킬트리의 실제 노드로 센다. economy.py 가 불러 쓴다.

한 판이 끝날 때마다 소울, 프리즘, 주색을 더하고 노드 하나를 먼저 찍는다. 남은 소울은 본선 노드와 무기 강화에 쓴다.
강화는 실패할 수 있어 찍은 수에 넣지 않고, 비용은 기대 비용으로 뺀다.
"""
import json
from collections import deque
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent / 'site/assets/skilltree-data.js'
WEAPON, BRANCH = '대검', '대검 · 에고소드'  # 줄기 비용이 가장 큰 무기
LAST = 400  # 끝나지 않는 조건에서 멈추는 판 수


def load(change=None):
    """기획서가 쓰는 배치의 노드와 이웃. change 는 조정 전 값으로 바꿀 때 쓴다."""
    text = TREE.read_text(encoding='utf-8')
    tree = json.JSONDecoder().raw_decode(text, text.index('{', text.index('\nweapon:')))[0]
    nodes, near = {n['id']: n for n in tree['nodes']}, {n['id']: [] for n in tree['nodes']}
    for e in tree['edges']:
        near[e['a']].append(e['b'])
        near[e['b']].append(e['a'])
    for n in nodes.values():
        if change and n['group'] == '공통 · 안쪽 원':
            n['cost'] = change['안쪽 원 소울']
        if change and n['group'] == '공통 · 둘째 원':
            n['cost'] = change['둘째 원 소울']
        if change and n['t'] == 's' and n['bgc'] and '·' not in n['group'] and n['cost'] <= 90:
            n['bga'] = change['줄기 1~7단계 주색']
    return nodes, near


def main_path(nodes, near):
    """시작점에서 가까운 순서로 늘어놓은 본선 노드."""
    start = next(i for i, n in nodes.items() if n['t'] == 'h')
    far, queue = {start: 0}, deque([start])
    while queue:
        at = queue.popleft()
        for i in near[at]:
            if i not in far and nodes[i]['group'] in (WEAPON, BRANCH) and nodes[i]['t'] != 'l':
                far[i] = far[at] + 1
                queue.append(i)
    return start, sorted((i for i in far if nodes[i]['cur']), key=far.get)


def play(income, short, every, gain, cap, stages, steps, first, change=None):
    """최종 노드까지 판마다 찍은 (본선, 공통) 노드 수. every 판마다 한 번은 챕터 0에서 일찍 쓰러진다."""
    nodes, near = load(change)
    start, path = main_path(nodes, near)
    cores = [i for i in path if nodes[i]['t'] in 'xcf']
    own, soul, color, prism, forge, chapter, log, ends = {start}, 0.0, 0, 0, 0, 0, [], []

    def ready(i):
        n = nodes[i]
        return n['cost'] <= (soul if n['cur'] == '소울' else prism) and (n['bga'] or 0) <= color

    def buy(i):
        nonlocal soul, color, prism
        n = nodes[i]
        own.add(i)
        color -= n['bga'] or 0
        if n['cur'] == '소울':
            soul -= n['cost']
        else:
            prism -= n['cost']
        own.update(x for x in near[i] if nodes[x]['t'] == 'e' and nodes[x]['group'] == BRANCH)

    def small():
        """이어 찍을 수 있는 가장 싼 공통 노드. 주색이 들지 않는 다른 무기의 줄기도 후보다."""
        found = [i for i, n in nodes.items() if i not in own and n['cur'] == '소울' and not n['bga'] and n['cost'] <= soul
                 and any(a in own and (not n['bgc'] or a == start or nodes[a]['group'] == n['group']) for a in near[i])]
        return min(found, key=lambda i: nodes[i]['cost'], default=None)

    while chapter < len(cores) and len(log) < LAST:
        early = (len(log) + 1) % every == 0
        soul += short if early else income[chapter]
        prism += 0 if early else chapter
        color = min(cap, color + (0 if early else gain))
        count = [0, 0]
        goal = cores[chapter]
        ahead = [i for i in path[:path.index(goal) + 1] if i not in own]
        if ahead and ready(ahead[0]):
            buy(ahead.pop(0))
            count[0] += 1
        elif (i := small()) is not None:
            buy(i)
            count[1] += 1
        while True:
            moved = False
            if ahead and ready(ahead[0]):
                buy(ahead.pop(0))
                count[0] += 1
                moved = True
            if forge < stages[chapter]['level'] and soul >= steps[forge][0] / steps[forge][1]:
                soul -= steps[forge][0] / steps[forge][1]
                forge += 1
                moved = True
            if not moved:
                break
        log.append(tuple(count))
        # 챕터 0의 분화 노드는 첫 보스가 주는 프리즘 조각이 있어야 찍는다
        if forge >= stages[chapter]['level'] and (not ahead or chapter == 0 and ahead == [goal]):
            prism += first
            chapter += 1
            ends.append(len(log))
            if ahead:
                buy(goal)
                forge = 0  # 분화 무기는 강화가 +0에서 시작한다
    left = sum(n['cur'] == '소울' and not n['bgc'] and i not in own for i, n in nodes.items())
    return {'log': log, 'ends': ends, 'left': left, 'done': chapter == len(cores)}


def growth(known, gain, cap, grid, one, comma):
    g = known['_grow']
    args = (g['short'], g['every'], gain, cap, g['stages'], g['steps'], g['first'])
    old, rows, now = g['old'], [], {}

    def empty(run):
        return sum(sum(c) == 0 for c in run['log'])

    def show(run):
        return f'{comma(len(run["log"]))}판 가운데 {comma(empty(run))}판'
    for name, income in g['income'].items():
        now[name], before = play(income, *args), play(income, *args, old)
        rows.append([name, show(before), f'<strong>{show(now[name])}</strong>', one(sum(map(sum, now[name]['log'])) / len(now[name]['log']))])
    none = [play(g['income']['보통'], *args[:2], 0, *args[3:], c)['log'] for c in (old, None)]
    streak = [next((i for i, c in enumerate(log) if sum(c) == 0), len(log)) for log in none]
    run = now['보통']
    v = {'eco.grow': grid(['유형', '조정 전: 하나도 못 찍은 판', '지금: 하나도 못 찍은 판', '한 판에 찍는 노드 (평균)'], rows),
         'eco.grow.short': g['short'], 'eco.grow.rooms': g['rooms'], 'eco.grow.every': g['every'], 'eco.grow.left': run['left'],
         'eco.grow.none0': streak[0], 'eco.grow.none': streak[1], 'eco.grow.worst': max(map(empty, now.values()))}
    return v, {'main': [c[0] for c in run['log']], 'side': [c[1] for c in run['log']], 'ends': run['ends']}
