"""data/sheets 의 엑셀을 읽어 기획서의 연결된 수치를 채운다. build.py 가 불러 쓴다.

엑셀 파일마다 어떤 값을 만드는지는 rules.py 에 있고, 여기에는 읽기, 표시 형식, 채우기만 있다.

기획서에서 값이 들어가는 자리는 두 가지로 적는다.
  <td data-x="mon.개.hp">200</td>            태그 안쪽 글자가 바뀐다
  <!--x:mo.timeline-->...<!--/x-->          두 표시 사이의 HTML 이 통째로 바뀐다
이름 뒤에 | 를 붙이면 숫자의 표시 형식을 정한다. show() 참고.
"""
import html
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
    return math.copysign(math.floor(abs(value) * scale + 0.5 + 1e-9) / scale, value)


def comma(value):
    return f'{int(round_half(value)):,}'


def plain(value):
    return f'{value:.10g}'


def percent(value):
    return plain(value * 100) + '%'


FORMAT = re.compile(r'(\+?)(x?)(,?)(%?)(?:r(\d)|\.(\d))?$')


def show(value, form=''):
    """값을 기획서에 적을 글자로 바꾼다. 문자열은 그대로 둔다.

    + 부호를 붙인다   x 곱하기 기호   , 천 단위 쉼표   % 백분율   .2 소수 둘째 자리까지 항상   r2 소수 둘째 자리에서 반올림
    """
    if isinstance(value, str):
        return value
    plus, times, thousands, ratio, near, fixed = FORMAT.match(form).groups()
    value = value * 100 if ratio else value
    if thousands and near is None and fixed is None:
        near = 0
    if near is not None or fixed is not None:
        value = round_half(value, int(near or fixed or 0))
    size = f'{abs(value):{thousands}.{fixed}f}' if fixed is not None else f'{abs(value):{thousands}.10g}'
    sign = '−' if value < 0 else plus
    return ('×' if times else '') + sign + size + ratio


def escape(text):
    """엑셀에 적힌 글자를 HTML 로 바꾼다. 칸 안의 줄바꿈은 <br> 이 된다."""
    return html.escape(text.strip(), quote=False).replace('\r', '').replace('\n', '<br>')


def table(path, sheet, columns, keys=1):
    """제목 줄이 있는 시트를 읽어 {줄 이름: {열: 값}} 으로 돌려준다. 줄 이름은 앞쪽 keys 개 열이다.

    columns 는 {엑셀 제목: (이름, 최소, 최대)} 또는 글자 열이면 {엑셀 제목: 이름}. 이름이 ? 로 끝나면 빈칸이어도 된다.
    """
    grid = {}
    for ref, value in read_sheet(path, sheet).items():
        letters, row = re.fullmatch(r'([A-Z]+)(\d+)', ref).groups()
        grid.setdefault(int(row), {})[letters] = value
    heads = list(columns)
    top = next((r for r in sorted(grid) if grid[r].get('A') == heads[0] and len(grid[r]) > 1), None)  # 시트 맨 위 큰 제목은 한 칸뿐이다
    if top is None:
        raise SheetError(f'"{sheet}" 시트에서 제목 줄을 찾을 수 없습니다. A열에 "{heads[0]}"이(가) 있어야 합니다')
    where = {v.strip(): c for c, v in grid[top].items() if isinstance(v, str)}
    lost = [h for h in heads if h not in where]
    if lost:
        raise SheetError(f'"{sheet}" 시트에 "{lost[0]}" 열이 없습니다. 제목을 원래대로 되돌려 주세요')

    rows = {}
    for r in sorted(r for r in grid if r > top):
        cells = {h: grid[r].get(where[h]) for h in heads}
        cells = {h: None if isinstance(v, str) and not v.strip() else v for h, v in cells.items()}
        if all(v is None for v in cells.values()):
            continue
        label = ' '.join(show(cells[h]) if cells[h] is not None else '' for h in heads[:keys]).strip()
        row = {}
        for head, spec in columns.items():
            name, *limits = spec if isinstance(spec, tuple) else (spec,)
            value, spot = cells[head], f'"{sheet}" 시트 {where[head]}{r} 칸({label} {head})'
            if value is None:
                if not name.endswith('?'):
                    raise SheetError(f'{spot}이 비어 있거나 계산 결과가 없습니다. 값을 적고 엑셀에서 저장해 주세요')
            elif limits:
                if not isinstance(value, float):
                    raise SheetError(f'{spot}에 숫자가 아닌 값이 있습니다. 지금 값: {value}')
                if not limits[0] <= value <= limits[1]:
                    raise SheetError(f'{spot}의 값 {plain(value)}이(가) 범위를 벗어났습니다. {plain(limits[0])}~{plain(limits[1])} 사이여야 합니다')
            elif isinstance(value, float):
                value = plain(value)
            else:
                value = value.strip()
            row[name.rstrip('?')] = value
        key = tuple(row[columns[h].rstrip('?') if isinstance(columns[h], str) else columns[h][0]] for h in heads[:keys])
        key = key[0] if keys == 1 else key
        if key in rows:
            raise SheetError(f'"{sheet}" 시트에 "{label}" 줄이 두 번 있습니다')
        rows[key] = row
    return rows


SLOT = re.compile(r'(?P<open><(?P<tag>[a-z]+)\b[^>]*\bdata-x="(?P<key>[^"]+)"[^>]*>)(?P<old>.*?)(?P<close></(?P=tag)>)'
                  r'|(?P<open2><!--x:(?P<key2>\S+?)-->)(?P<old2>.*?)(?P<close2><!--/x-->)', re.S)
NUMBER = re.compile(r'(?<![\d.,])\d[\d,]*(?:\.\d+)?')


def words(text):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', text))).strip()


def leftovers(page, text, moved):
    """연결되지 않은 본문에 예전 숫자가 남은 문장을 찾는다. 우연히 같은 숫자일 수 있어 사람이 판단한다."""
    text = text.split('<section class="history">')[0].split('id="changes"')[0]
    text = re.sub(r'<(script|style|svg)\b.*?</\1>|<div class="mermaid">.*?</div>', ' ', text, flags=re.S)
    text = SLOT.sub(lambda m: '\x00', text)
    found = []
    for block in re.split(r'</(?:p|li|td|div|h\d|figcaption|pre)>|<(?:p|li|td|div|pre)\b[^>]*>', text):
        line = words(block)
        for old, new in moved.items():
            # 100은 상한이나 백분율로 자주 나와서 찾아도 도움이 되지 않는다
            if old != '100' and any(n[0] == old and line[n.end():n.end() + 1] != '%' for n in NUMBER.finditer(line)):
                found.append(f'{page}.html "{line.replace(chr(0), "…")[:90]}" (예전 값 {old}, 새 값 {new})')
                break
    return found


def apply(folder, pages, books):
    """pages(문서 이름 -> HTML)의 연결된 칸을 채운다.

    books 는 [(엑셀 이름, 값을 만드는 함수)]. 뒤의 함수는 앞에서 만든 값을 함께 받는다.
    하나라도 잘못되면 아무것도 채우지 않는다. (바뀐 pages, 값, 문제, 바뀐 값 목록, 확인할 문장)을 돌려준다.
    """
    problems, values, places = [], {}, {}
    names = [name for name, _ in books]
    found = {unicodedata.normalize('NFC', p.name): p for p in folder.glob('*') if not p.name.startswith(('~$', '.'))}
    for name in sorted(set(found) - set(names)):
        problems.append(f'data/sheets/{name}: 연결되지 않은 파일입니다. 파일 이름은 {", ".join(names)} 이어야 합니다'
                        ' (내려받을 때 붙은 "(1)" 같은 글자를 지워 주세요)')
    for name, make in books:
        try:
            if name not in found:
                raise SheetError('파일이 없습니다')
            made = make(found[name], values)
            places.update(made.pop('_rows', {}))
            values.update(made)
        except SheetError as e:
            problems.append(f'data/sheets/{name}: {e}')
            return pages, {}, problems, [], []

    filled, changes, moved, used = {}, {}, {}, set()
    for page, text in pages.items():
        def fill(m):
            start, old, end = (m['open'], m['old'], m['close']) if m['key'] else (m['open2'], m['old2'], m['close2'])
            key, _, form = (m['key'] or m['key2']).partition('|')
            used.add(key)
            if values.get(key) is None:
                row = '.'.join(key.split('.')[:-1])  # 한 줄이 통째로 없으면 한 번만 알린다
                problems.append(f'기획서가 쓰는 "{row}" 줄이 엑셀에 없습니다. 줄을 지우거나 이름을 바꿨다면 되돌려 주세요')
                return m[0]
            new = show(values[key], form)
            if new != old:
                if '<tr' in new:
                    a, b = (re.findall(r'<tr>.*?</tr>', t) for t in (old, new))
                    what = f'{key}: 표 {sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))}줄'
                elif '<div' in new:
                    what = f'{key}: 그림'
                else:
                    what = f'{key}: {words(old) or "없음"} → {words(new) or "없음"}'
                    pair = [NUMBER.findall(words(t)) for t in (old, new)]
                    if len(pair[0]) == len(pair[1]):
                        moved.update({x: y for x, y in zip(*pair) if x != y and len(re.sub(r'\D', '', x)) >= 3})
                changes.setdefault(what, {})[page] = True
            return start + new + end
        filled[page] = SLOT.sub(fill, text)
    # 엑셀에 새로 넣은 줄은 기획서에 자리가 없으면 조용히 빠지므로 알려 준다
    for prefix, label in places.items():
        if not any(k.startswith(prefix + '.') for k in used):
            problems.append(f'{label}은(는) 기획서에 자리가 없습니다. 줄을 지우거나, 기획서에 자리를 먼저 만들어 주세요')
    if problems:
        return pages, {}, list(dict.fromkeys(problems)), [], []
    check = [line for page, text in filled.items() for line in leftovers(page, text, moved)] if moved else []
    return filled, values, problems, [f'{what} ({", ".join(where)})' for what, where in changes.items()], check
