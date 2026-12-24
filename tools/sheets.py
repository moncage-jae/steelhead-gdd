"""data/sheets 의 엑셀을 읽어 기획서의 연결된 수치를 채운다. build.py 가 불러 쓴다.

기획서에서 data-x="이름" 이 붙은 태그의 안쪽 글자는 여기서 계산한 값으로 바뀐다.
새 엑셀을 연결하려면 값을 만드는 함수를 하나 쓰고 맨 아래 SHEETS 에 더한다.
"""
import math
import posixpath
import re
import unicodedata
import zipfile
from xml.etree import ElementTree


class SheetError(Exception):
    """엑셀을 고친 사람이 읽고 바로잡을 수 있는 문장을 담는다."""


def read_sheet(path, name):
    """시트 하나를 {'B6': 값} 으로 읽는다. 수식 칸은 엑셀이 저장해 둔 계산 결과이고, 결과가 없으면 None 이다."""
    def tag(node):
        return node.tag.rsplit('}', 1)[-1]

    def text(node):
        # 한글 엑셀이 붙이는 발음 표기(rPh)는 뺀다
        return ''.join(text(c) if tag(c) != 't' else c.text or '' for c in node if tag(c) in ('t', 'r', 'si', 'is'))

    def attr(node, key):
        return next((v for k, v in node.attrib.items() if k.rsplit('}', 1)[-1] == key and '}' in k), None)

    try:
        with zipfile.ZipFile(path) as z:
            def xml(part):
                return ElementTree.fromstring(z.read(part))
            sheets = {n.get('name'): attr(n, 'id') for n in xml('xl/workbook.xml').iter() if tag(n) == 'sheet'}
            if name not in sheets:
                raise SheetError(f'"{name}" 시트가 없습니다. 지금 있는 시트: {", ".join(sheets)}. 시트 이름을 "{name}"(으)로 되돌려 주세요')
            target = next(n.get('Target') for n in xml('xl/_rels/workbook.xml.rels') if n.get('Id') == sheets[name])
            shared = [text(n) for n in xml('xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
            root = xml(posixpath.normpath(posixpath.join('/xl', target)).lstrip('/'))
    except (zipfile.BadZipFile, KeyError, StopIteration, ElementTree.ParseError):
        raise SheetError('엑셀 파일로 열 수 없습니다. 엑셀에서 .xlsx 형식으로 다시 저장해 주세요') from None

    cells = {}
    for c in (n for n in root.iter() if tag(n) == 'c'):
        parts = {tag(n): n for n in c}
        kind, raw = c.get('t', 'n'), parts['v'].text if 'v' in parts else None
        if kind == 'inlineStr':
            value = text(parts['is'])
        elif raw is None:
            if 'f' not in parts:
                continue
            value = None
        elif kind == 's':
            value = shared[int(raw)]
        elif kind == 'n':
            value = float(raw)
        else:
            value = raw
        cells[c.get('r')] = value
    return cells


def round_half(value, digits=0):
    """엑셀의 ROUND 와 같은 반올림. 파이썬의 round 는 .5를 짝수로 보낸다."""
    scale = 10 ** digits
    return math.floor(value * scale + 0.5 + 1e-9) / scale


def comma(value):
    return f'{int(round_half(value)):,}'


def plain(value):
    return f'{value:.10g}'


def percent(value):
    return plain(value * 100) + '%'


def levels_text(levels):
    return '·'.join(str(n) for n in levels)


# 강화 구간: 이름, 첫 단계, 마지막 단계, 엑셀에서 감쇠율이 있는 칸
UPGRADE_BANDS = [('도입 — 확정 성공', 1, 5, None), ('1차 과부하', 6, 10, 'C11'), ('2차 과부하', 11, 17, 'C12'),
                 ('3차 과부하', 18, 20, 'C13'), ('4차 과부하', 21, 30, 'C14')]
UPGRADE_FIRST_ROW = 18
EFFECT_PER_LEVEL = 0.04  # 대장장이 3.6의 효과 상승률. 4장의 효과 표와 함께 움직여야 해서 엑셀에 두지 않는다


def weapon_upgrade(path):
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


# 엑셀 파일, 채울 기획서, 값을 만드는 함수
SHEETS = [('무기강화.xlsx', 'blacksmith', weapon_upgrade)]
SLOT = re.compile(r'(<([a-z]+)\b[^>]*\bdata-x="([^"]+)"[^>]*>)(.*?)(</\2>)', re.S)


def apply(folder, pages):
    """pages(문서 이름 -> HTML)의 연결된 칸을 채운다. (바뀐 pages, 문제, 바뀐 값 목록)을 돌려준다."""
    pages, problems, changes, known = dict(pages), [], [], {}
    found = {unicodedata.normalize('NFC', p.name): p for p in folder.glob('*') if not p.name.startswith(('~$', '.'))}
    for name in sorted(set(found) - {s[0] for s in SHEETS}):
        problems.append(f'data/sheets/{name}: 연결되지 않은 파일입니다. 파일 이름은 {", ".join(s[0] for s in SHEETS)} 이어야 합니다'
                        ' (내려받을 때 붙은 "(1)" 같은 글자를 지워 주세요)')
    failed = set()
    for name, page, make in SHEETS:
        try:
            if name not in found:
                raise SheetError('파일이 없습니다')
            known.setdefault(page, {}).update(make(found[name]))
        except SheetError as e:
            problems.append(f'data/sheets/{name}: {e}')
            failed.add(page)

    for page, text in pages.items():
        if page in failed:
            continue

        def fill(m):
            key = m[3]
            if key not in known.get(page, {}):
                problems.append(f'{page}.html: data-x="{key}"에 넣을 값이 엑셀에 없음')
                return m[0]
            new = known[page][key]
            if new != m[4]:
                if key.endswith('.rows'):
                    old_rows, new_rows = (re.findall(r'<tr>.*?</tr>', t) for t in (m[4], new))
                    count = sum(a != b for a, b in zip(old_rows, new_rows)) + abs(len(old_rows) - len(new_rows))
                    changes.append(f'{page}.html 표 {count}줄')
                else:
                    changes.append(f'{page}.html {key}: {m[4] or "없음"} → {new or "없음"}')
            return m[1] + new + m[5]
        pages[page] = SLOT.sub(fill, text)
    return pages, problems, list(dict.fromkeys(changes))
