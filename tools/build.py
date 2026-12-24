#!/usr/bin/env python3
"""스틸헤드 기획서 사이트 만들기와 검사.

하는 일
  1. data/sheets 의 엑셀을 읽어 기획서의 연결된 수치를 채운다(tools/sheets.py, tools/rules.py).
  2. data/assets.json 으로 에셋 리스트 페이지(site/assets.html)를 만든다.
  3. 검색용 목록(site/assets/search-index.js)을 만든다.
  4. 깨진 링크, 없는 그림, 중복된 주소(id), 잘못 적은 제작 상태를 찾는다.
     제목 번호가 건너뛰거나, 링크에 적은 번호가 도착하는 제목의 번호와 다른 곳도 찾는다. 하나라도 있으면 실패로 끝난다.

쓰는 법 (추가 설치 필요 없음)
  python tools/build.py          만들고 검사
  python tools/build.py --check  검사만. 다시 만들어야 하는 파일이 있어도 실패
"""
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import rules
import sheets

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
DOCS = [('content', '콘텐츠'), ('combat', '전투'), ('skill', '스킬'), ('blacksmith', '대장장이'), ('blessing', '축복'), ('economy', '경제')]
# 제작 상태: 이름 -> (표시 색, 표의 줄 색, 설명)
STATES = {
    '적용 완료': ('st-done', '', '게임에서 불러 쓰고 있다'),
    '제작 완료 · 미적용': ('st-wait', '', '파일은 있지만 게임에서 쓰지 않는다'),
    '대체 에셋 사용 중': ('st-sub', 'sub', '전용 에셋이 없어 다른 에셋을 빌려 쓴다'),
    '미제작': ('st-none', 'none', '파일이 없다'),
    '참고 · 이전 버전': ('st-ref', '', '시안이거나 더는 쓰지 않는 파일이다'),
}
MISSING = ('미제작', '대체 에셋 사용 중')
SHOWN = 15  # 실행 화면에 보여 줄 확인할 문장 수
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


def clean(text):
    text = re.sub(r'\s+', ' ', text).strip()
    return re.sub(r'\s*\[(TBD|WIP|검토필요|삭제예정)\]', '', text)


class Doc(HTMLParser):
    """한 페이지에서 제목별 본문, id, 링크, 문답 참조를 모은다."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.sections, self.errors = [], [], [], []
        self.version = ''
        self._stack, self._skip, self._main, self._head = [], 0, False, None
        self._ver = False
        self.feed(source)
        self.close()
        if self._stack:
            self.errors.append('닫히지 않은 태그: ' + ', '.join(self._stack[-3:]))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])
        for key in ('href', 'src'):
            if a.get(key):
                self.links.append(a[key])
        if tag == 'main':
            self._main = True
        if a.get('class') == 'version':
            self._ver = True
        if self._main and tag in ('h2', 'h3', 'h4') and a.get('id'):
            self.sections.append({'id': a['id'], 'title': '', 'text': ''})
            self._head = tag
        if tag in ('script', 'style', 'svg') or a.get('class') == 'mermaid':
            self._skip += 1
            self._stack.append(tag + '!')
        elif tag not in VOID:
            self._stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == self._head:
            self._head = None
        if tag == 'main':
            self._main = False
        if not self._stack or self._stack[-1].rstrip('!') != tag:
            self.errors.append(f'{self.getpos()[0]}행: 짝이 맞지 않는 </{tag}>')
            names = [t.rstrip('!') for t in self._stack]
            if tag not in names:
                return
            while self._stack[-1].rstrip('!') != tag:
                self._pop()
        self._pop()

    def _pop(self):
        if self._stack.pop().endswith('!'):
            self._skip -= 1

    def handle_data(self, data):
        if self._ver and data.strip():
            self.version, self._ver = data.strip(), False
        if self._skip or not self.sections or not self._main:
            return
        self.sections[-1]['title' if self._head else 'text'] += data if self._head else data + ' '


def badge(state, count=None):
    return f'<span class="st {STATES[state][0]}">{state}{"" if count is None else f" {count}"}</span>'


def build_assets(data, home):
    """폴더마다 펼치는 목록과 표를 만든다. 위쪽 메뉴는 첫 화면의 것을 그대로 쓴다."""
    problems, total, body = [], dict.fromkeys(STATES, 0), []
    for group in data['groups']:
        body.append(f'<section><h2 id="{group["id"]}">{html.escape(group["title"])}</h2>')
        for folder in group['folders']:
            count, rows = dict.fromkeys(STATES, 0), []
            for number, (file, what, state, *note) in enumerate(folder['files'], 1):
                if state not in STATES:
                    problems.append(f'assets.json: {folder["path"]}/{file}의 제작 상태 "{state}"는 없는 이름')
                    continue
                count[state] += 1
                total[state] += 1
                cls = f' class="{STATES[state][1]}"' if STATES[state][1] else ''
                memo = f' <small>{html.escape(note[0])}</small>' if note else ''
                rows.append(f'<tr{cls} data-state="{state}"><td>{number}</td><td><code>{html.escape(file)}</code></td><td>{html.escape(what)}</td><td>{badge(state)}{memo}</td></tr>')
            marks = ''.join(badge(s, count[s]) for s in MISSING if count[s])
            body.append(f'<details class="asset-dir" id="{folder["path"].replace("/", "-")}"><summary><code>{html.escape(folder["path"])}</code><small>{html.escape(folder["name"])} · {len(rows)}개</small>{marks}</summary>'
                        '<div class="table-wrapper"><table><thead><tr><th>번호</th><th>파일명</th><th>내용</th><th>제작 상태</th></tr></thead><tbody>'
                        + '\n'.join(rows) + '</tbody></table></div></details>')
        body.append('</section>')
    top = home[:home.index('<main')]
    top = top.replace('<title>스틸헤드 기획서</title>', '<title>스틸헤드 에셋 리스트</title>').replace('data-page="home"', 'data-page="assets"')
    top = re.sub(r'(<meta name="description" content=")[^"]*', r'\1스틸헤드의 그림, 소리, 글꼴 파일명과 제작 상태입니다.', top)
    top = top.replace('<a href="assets.html">', '<a href="assets.html" aria-current=page>')
    legend = ''.join(f'<tr><td>{badge(s)}</td><td>{STATES[s][2]}</td><td>{total[s]}</td></tr>' for s in STATES)
    page = (top + '<div class="layout"><nav id="toc" class="toc" aria-label="이 문서의 목차"></nav>\n<main id="main"><header class="doc-head"><h1>에셋 리스트</h1>'
            '<p class="lede">개발 폴더의 순서대로 정리했다. 폴더를 누르면 파일 표가 펼쳐진다. 아직 없는 파일의 이름은 임시로 정한 것이다.</p>'
            f'<div class="doc-meta"><span>{data["date"]}</span></div></header>\n'
            f'<section><h2 id="state">제작 상태</h2><div class="table-wrapper"><table><thead><tr><th>표시</th><th>뜻</th><th>항목 수</th></tr></thead><tbody>{legend}</tbody></table></div>'
            '<div class="asset-tools"><button type="button" data-assets="open">모두 펼치기</button><button type="button" data-assets="close">모두 접기</button>'
            '<button type="button" data-assets="missing" aria-pressed="false">만들어야 할 것만 보기</button></div></section>\n'
            + '\n'.join(body) + '\n</main></div>\n<script src="assets/search-index.js" defer></script>\n<script src="assets/site.js" defer></script>\n</body>\n</html>\n')
    return page, problems


def build_index(docs, assets):
    rows = []
    for key, name in DOCS:
        for s in docs[key].sections:
            rows.append({'u': f'{key}.html#{s["id"]}', 'd': name, 'h': clean(s['title']), 't': clean(s['text'])})
    for group in assets['groups']:
        for f in group['folders']:
            text = ' · '.join(f'{r[0]} {r[1]} ({r[2]})' for r in f['files'])
            rows.append({'u': f'assets.html#{f["path"].replace("/", "-")}', 'd': '에셋', 'h': f'{f["name"]} {f["path"]}', 't': text})
    body = ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows)
    return '// tools/build.py 가 만든 파일이다. 직접 고치지 않는다.\nwindow.GDD_INDEX = [\n' + body + '\n];\n'


def build_home(source, docs):
    """첫 화면 문서 목록의 버전 표시를 각 문서에서 읽어 채운다."""
    for key, _ in DOCS:
        source = re.sub(rf'(data-doc="{key}".*?<small>)[^<]*(</small>)', rf'\g<1>{docs[key].version}\g<2>', source)
    return source


def check(pages):
    problems = []
    ids = {}
    for path, doc in pages.items():
        dup = sorted({i for i in doc.ids if doc.ids.count(i) > 1})
        if dup:
            problems.append(f'{path.name}: 같은 id가 여러 번 있음 {dup[:5]}')
        ids[path.resolve()] = set(doc.ids)
        if path.parent == SITE:
            problems += [f'{path.name}: {e}' for e in doc.errors[:5]]
    for path, doc in pages.items():
        for link in doc.links:
            u = urlsplit(link)
            if u.scheme or link.startswith('//'):
                continue
            if u.path.startswith('/'):
                if path.name != '404.html':
                    problems.append(f'{path.name}: /로 시작하는 주소는 GitHub Pages에서 깨진다 {link}')
                continue
            target = (path.parent / unquote(u.path)).resolve() if u.path else path.resolve()
            if not target.is_file():
                problems.append(f'{path.name}: 없는 파일 {link}')
            elif u.fragment and target in ids and unquote(u.fragment) not in ids[target]:
                problems.append(f'{path.name}: 없는 위치 {link}')
    return problems


def check_numbers():
    """제목 번호가 1씩 이어지는지, 링크 글자의 번호가 도착하는 제목과 같은지 본다."""
    problems, titles = [], {}
    pages = {f'{k}.html': (SITE / f'{k}.html').read_text(encoding='utf-8') for k, _ in DOCS}
    for name, text in pages.items():
        chapter, section = -1, 0
        for tag, anchor, title in re.findall(r'<(h[23])[^>]*\bid="(s\d[^"]*)"[^>]*>(.*?)</h[23]>', text, re.S):
            number = re.match(r'\d+(?:\.\d+)?', re.sub(r'<[^>]+>', '', title).strip())
            number = number[0] if number else ''
            titles[name, anchor] = number
            if tag == 'h2':
                chapter, section = chapter + 1, 0
                expected = str(chapter)
            else:
                section += 1
                expected = f'{chapter}.{section}'
            if number != expected:
                problems.append(f'{name}: 제목 번호 {number or "없음"} 자리는 {expected}이어야 함 (#{anchor})')
                chapter, section = [int(n) for n in (number + '.0').split('.')[:2]] if number else (chapter, section)
    for name, text in pages.items():
        for page, anchor, label in re.findall(r'<a [^>]*href="([a-z]*(?:\.html)?)#(s\d[^"]*)"[^>]*>(.*?)</a>', text, re.S):
            written = re.search(r'(\d+(?:\.\d+)?)장?$', re.sub(r'<[^>]+>', '', label).strip())
            real = titles.get((page or name, anchor))
            if written and real and written[1] != real:
                problems.append(f'{name}: 링크에는 {written[1]}, 도착한 제목은 {real} ({page}#{anchor})')
    return problems


def report(problems, changes, lines_to_check):
    """GitHub Actions 실행 화면에 결과를 적는다. 내 컴퓨터에서는 아무 일도 하지 않는다."""
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if not path:
        return
    lines = ['## 배포하지 않았습니다', '사이트는 이전 상태 그대로입니다. 아래를 고쳐서 다시 올려 주세요.', ''] if problems else ['## 검사를 통과했습니다', '']
    lines += [f'- {p}' for p in problems]
    if changes and not problems:
        lines += ['엑셀에서 바뀐 값', ''] + [f'- {c}' for c in changes]
    if lines_to_check and not problems:
        lines += ['', '## 직접 확인할 문장', '엑셀과 연결되지 않은 문장에 예전 숫자가 남아 있습니다. 우연히 같은 숫자일 수도 있습니다.', '']
        lines += [f'- {c}' for c in lines_to_check[:SHOWN]]
        if len(lines_to_check) > SHOWN:
            lines.append(f'- 그 밖에 {len(lines_to_check) - SHOWN}곳')
    with open(path, 'a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    check_only = '--check' in sys.argv
    assets = json.loads((ROOT / 'data' / 'assets.json').read_text(encoding='utf-8'))
    sources = {k: (SITE / f'{k}.html').read_text(encoding='utf-8') for k, _ in DOCS}
    filled, values, sheet_problems, changes, check_lines = sheets.apply(ROOT / 'data' / 'sheets', sources, rules.BOOKS)
    docs = {k: Doc(text) for k, text in filled.items()}
    home = build_home((SITE / 'index.html').read_text(encoding='utf-8'), docs)
    assets_page, problems = build_assets(assets, home)
    problems += sheet_problems
    made = {
        **{SITE / f'{k}.html': text for k, text in filled.items()},
        SITE / 'assets.html': assets_page,
        SITE / 'assets' / 'search-index.js': build_index(docs, assets),
        SITE / 'index.html': home,
    }
    if values:
        made[SITE / 'assets' / 'game-data.js'] = rules.game_data(values)
    for path, text in made.items():
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            continue
        if check_only:
            problems.append(f'{path.relative_to(ROOT)}: 다시 만들어야 함 (python tools/build.py 실행)')
        else:
            path.write_text(text, encoding='utf-8', newline='\n')
    pages = {p: Doc(p.read_text(encoding='utf-8')) for p in sorted(SITE.rglob('*.html'))}
    problems += check(pages) + check_numbers()
    for c in changes:
        print('바뀐 값:', c)
    for c in check_lines:
        print('확인할 문장:', c)
    for p in problems:
        print('문제:', p)
    report(problems, changes, check_lines)
    links = sum(len(d.links) for d in pages.values())
    print(f'페이지 {len(pages)}개, 링크와 그림 {links}개, 문제 {len(problems)}건')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
