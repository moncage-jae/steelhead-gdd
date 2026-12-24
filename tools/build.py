#!/usr/bin/env python3
"""스틸헤드 기획서 사이트 만들기와 검사.

하는 일
  1. data/qa.json 으로 문답 대조 페이지(site/qa.html)를 만든다.
     각 문답이 어느 기획서 어느 절에 쓰였는지는 본문의 Q번호 링크를 읽어 자동으로 채운다.
  2. 검색용 목록(site/assets/search-index.js)을 만든다.
  3. 깨진 링크, 빠진 문답, 중복된 주소(id)를 찾는다. 하나라도 있으면 실패로 끝난다.

쓰는 법 (추가 설치 필요 없음)
  python tools/build.py          만들고 검사
  python tools/build.py --check  검사만. 다시 만들어야 하는 파일이 있어도 실패
"""
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
DOCS = [('content', '콘텐츠'), ('combat', '전투'), ('skill', '스킬'), ('blacksmith', '대장장이'), ('blessing', '축복')]
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


def clean(text):
    text = re.sub(r'\s+', ' ', text).strip()
    return re.sub(r'\s*\[(TBD|WIP|검토필요|삭제예정)\]', '', text)


class Doc(HTMLParser):
    """한 페이지에서 제목별 본문, id, 링크, 문답 참조를 모은다."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.sections, self.qrefs, self.errors = [], [], [], [], []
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
        m = re.match(r'qa\.html#q(\d+)$', a.get('href') or '')
        if m and self.sections:
            self.qrefs.append((int(m[1]), self.sections[-1]))
        if tag in ('script', 'style', 'svg') or a.get('class') in ('mermaid', 'qrefs'):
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


def answer_html(text):
    out, items = [], []

    def flush():
        if items:
            out.append('<ul>' + ''.join(f'<li>{i}</li>' for i in items) + '</ul>')
            items.clear()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('- '):
            items.append(html.escape(line[2:]))
        elif line:
            flush()
            out.append(f'<p>{html.escape(line)}</p>')
    flush()
    return ''.join(out)


def build_qa(qa, docs):
    where = {}
    for key, name in DOCS:
        for no, sec in docs[key].qrefs:
            entry = (key, name, sec['id'], clean(sec['title']))
            if entry not in where.setdefault(no, []):
                where[no].append(entry)
    parts, section = [], None
    for item in qa['items']:
        if item['section'] != section:
            if section is not None:
                parts.append('</section>')
            section = item['section']
            sid = 'sec-' + re.sub(r'[^0-9A-Za-z가-힣]+', '-', section).strip('-')
            parts.append(f'<section><h2 id="{sid}">{html.escape(section)}</h2>')
        links = ''.join(f'<a href="{k}.html#{i}">{n}: {html.escape(t)}</a>' for k, n, i, t in where.get(item['no'], []))
        group = html.escape(item['group'] + ' · ') if item['group'] else ''
        parts.append(f'<article class="qa-item" id="q{item["no"]}"><h3><span>Q{item["no"]}</span>{group}{html.escape(item["title"])}</h3>'
                     f'{answer_html(item["answer"])}<p class="qa-to">반영한 곳: {links}</p></article>')
    parts.append('</section>')
    template = (ROOT / 'tools' / 'qa-template.html').read_text(encoding='utf-8')
    page = template.replace('{{COUNT}}', str(len(qa['items']))).replace('{{DATE}}', qa['date']).replace('{{BODY}}', '\n'.join(parts))
    return page, [i['no'] for i in qa['items'] if i['no'] not in where]


def build_index(docs, qa):
    rows = []
    for key, name in DOCS:
        for s in docs[key].sections:
            rows.append({'u': f'{key}.html#{s["id"]}', 'd': name, 'h': clean(s['title']), 't': clean(s['text'])})
    for i in qa['items']:
        rows.append({'u': f'qa.html#q{i["no"]}', 'd': '문답', 'h': f'Q{i["no"]} {i["title"]}', 't': clean(i['answer'])})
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


def main():
    check_only = '--check' in sys.argv
    qa = json.loads((ROOT / 'data' / 'qa.json').read_text(encoding='utf-8'))
    docs = {k: Doc((SITE / f'{k}.html').read_text(encoding='utf-8')) for k, _ in DOCS}
    qa_page, unused = build_qa(qa, docs)
    made = {
        SITE / 'qa.html': qa_page,
        SITE / 'assets' / 'search-index.js': build_index(docs, qa),
        SITE / 'index.html': build_home((SITE / 'index.html').read_text(encoding='utf-8'), docs),
    }
    problems = []
    for path, text in made.items():
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            continue
        if check_only:
            problems.append(f'{path.relative_to(ROOT)}: 다시 만들어야 함 (python tools/build.py 실행)')
        else:
            path.write_text(text, encoding='utf-8', newline='\n')
    pages = {p: Doc(p.read_text(encoding='utf-8')) for p in sorted(SITE.rglob('*.html'))}
    problems += check(pages)
    if unused:
        problems.append(f'기획서에 연결되지 않은 문답: {unused}')
    known = {i['no'] for i in qa['items']}
    problems += [f'{k}.html: 없는 문답 번호 Q{n}' for k in docs for n, _ in docs[k].qrefs if n not in known]
    for p in problems:
        print('문제:', p)
    links = sum(len(d.links) for d in pages.values())
    print(f'페이지 {len(pages)}개, 링크 {links}개, 문답 {len(known) - len(unused)}/{len(known)}개 연결, 문제 {len(problems)}건')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
