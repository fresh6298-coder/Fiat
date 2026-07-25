"""강의 HTML에서 질의응답용 지식베이스(data/knowledge-base.json)를 생성한다.

사용법:  python3 scripts/build-knowledge-base.py
강의 HTML을 수정한 뒤 반드시 다시 실행해야 AI 답변에 반영된다.
"""

import re, json, os

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT_PATH = os.path.join(SRC_DIR, "data", "knowledge-base.json")


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    for a, b in [("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")]:
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


def section(html, page_id):
    """Grab <section ... id="page-X"> ... </section> allowing nested markup."""
    start = html.find('id="page-%s"' % page_id)
    if start == -1:
        return ""
    start = html.find(">", start) + 1
    end = html.find("</section>", start)
    return html[start:end]


def split_cards(chunk):
    """Split a page into its top-level .card blocks by depth counting."""
    cards, i = [], 0
    while True:
        m = re.compile(r'<div class="card">').search(chunk, i)
        if not m:
            break
        depth, j = 1, m.end()
        for t in re.finditer(r"<div\b|</div>", chunk[m.end():]):
            depth += 1 if t.group().startswith("<div") else -1
            if depth == 0:
                j = m.end() + t.start()
                break
        cards.append(chunk[m.end():j])
        i = j
    return cards


def render_table(tbl):
    """Turn a <table> into readable 'caption | header / row' text."""
    cap_m = re.search(r"<caption>(.*?)</caption>", tbl, re.S)
    cap = strip_tags(cap_m.group(1)) if cap_m else ""
    lines = []
    for row in re.findall(r"<tr>(.*?)</tr>", tbl, re.S):
        cells = [strip_tags(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
        cells = [c for c in cells if c]
        if cells:
            lines.append(" | ".join(cells))
    body = "\n".join(lines)
    return (f"{cap}\n{body}" if cap else body).strip()


def render_card(card):
    """Flatten one card into plain study text, preserving tables and callouts."""
    h2_m = re.search(r"<h2>(.*?)</h2>", card, re.S)
    heading = ""
    if h2_m:
        raw = re.sub(r'<span class="num">([\d.]+)</span>', r"\1 ", h2_m.group(1))
        heading = strip_tags(raw)

    out = []
    # walk the card in document order so tables stay next to their prose
    pattern = re.compile(
        r'<table.*?</table>'
        r'|<div class="callout[^"]*">.*?</div>\s*(?=<|$)'
        r'|<h3>.*?</h3>'
        r'|<p class="lead">.*?</p>'
        r'|<p[^>]*>.*?</p>'
        r'|<li>.*?</li>',
        re.S)
    for m in pattern.finditer(card):
        frag = m.group()
        if frag.startswith("<table"):
            t = render_table(frag)
            if t:
                out.append("[표] " + t)
        elif 'class="lead"' in frag[:24]:
            continue  # English subtitle, skip
        elif frag.startswith("<h3"):
            out.append("· " + strip_tags(frag))
        elif frag.startswith("<li"):
            out.append("- " + strip_tags(frag))
        elif "callout" in frag[:32]:
            lbl_m = re.search(r'<span class="lbl">(.*?)</span>', frag, re.S)
            lbl = strip_tags(lbl_m.group(1)) if lbl_m else "참고"
            body = strip_tags(re.sub(r'<span class="lbl">.*?</span>', "", frag, flags=re.S))
            if body:
                out.append(f"[{lbl}] {body}")
        else:
            t = strip_tags(frag)
            if t:
                out.append(t)

    body = "\n".join(out).strip()
    return f"[{heading}]\n{body}" if heading else body


def flatten_page(html, page_id):
    chunk = section(html, page_id)
    if not chunk:
        return ""
    return "\n\n".join(filter(None, (render_card(c) for c in split_cards(chunk))))


def extract_lecture(path):
    html = open(path, encoding="utf-8").read()

    title_m = re.search(r"<h1>(.*?)</h1>", html, re.S)
    sub_m = re.search(r'<div class="sub">(.*?)</div>', html, re.S)

    deep = flatten_page(html, "deep")
    summary = flatten_page(html, "concepts")

    terms_chunk = section(html, "terms")
    terms = []
    for t, d in re.findall(
            r'<div class="term"><div class="t">(.*?)</div><div class="d">(.*?)</div></div>',
            terms_chunk, re.S):
        terms.append(f"- {strip_tags(t)}: {strip_tags(d)}")
    # the persons table lives in the terms page too
    for tbl in re.findall(r"<table.*?</table>", terms_chunk, re.S):
        rendered = render_table(tbl)
        if rendered:
            terms.append("[표] " + rendered)

    quiz_chunk = section(html, "quiz")
    quiz = "\n\n".join(
        f"Q: {strip_tags(q)}\nA: {strip_tags(a)}"
        for q, a in re.findall(r"<summary>(.*?)</summary>\s*<div class=\"a\">(.*?)</div>",
                               quiz_chunk, re.S))

    discuss_chunk = section(html, "discuss")
    discuss = "\n".join(f"- {strip_tags(li)}"
                        for li in re.findall(r"<li>(.*?)</li>", discuss_chunk, re.S))

    return {
        "title": strip_tags(title_m.group(1)) if title_m else "",
        "sub": strip_tags(sub_m.group(1)) if sub_m else "",
        "deep": deep,
        "concepts": summary,
        "terms": "\n".join(terms),
        "quiz": quiz,
        "discuss": discuss,
    }


lectures = []
for n in range(1, 19):
    path = os.path.join(SRC_DIR, f"lecture-{n:02d}.html")
    if not os.path.exists(path):
        continue
    data = extract_lecture(path)
    data["num"] = n
    data["file"] = f"lecture-{n:02d}.html"
    lectures.append(data)

os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(lectures, f, ensure_ascii=False, indent=2)

print(f"{len(lectures)} lectures -> {OUT_PATH}")
for l in lectures:
    print(f"  {l['num']:2d}. deep={len(l['deep']):6d}  summary={len(l['concepts']):5d} "
          f" terms={len(l['terms']):5d}  quiz={len(l['quiz']):5d}  discuss={len(l['discuss']):4d}")
print("total JSON bytes:", os.path.getsize(OUT_PATH))
