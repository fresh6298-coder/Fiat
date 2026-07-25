"""18개 강의 HTML을 하나의 인쇄용 문서(print.html)로 합친다.

사용법:
    python3 scripts/build-print-html.py     # print.html 생성
    node scripts/render-pdf.mjs             # print.html -> PDF

강의 HTML을 수정한 뒤 두 명령을 순서대로 실행하면 PDF가 갱신된다.
"""

import re, os, html as htmllib

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(SRC, "print.html")

TAB_LABELS = {
    "deep": "심화 강의",
    "concepts": "요약 정리",
    "terms": "용어집",
    "quiz": "퀴즈",
    "discuss": "생각해보기",
}
TAB_ICONS = {
    "deep": "📖", "concepts": "🧩", "terms": "📚", "quiz": "✅", "discuss": "💬",
}
ORDER = ["deep", "concepts", "terms", "quiz", "discuss"]


def strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def get_section(html, page_id):
    """id="page-X" 섹션 본문을 중첩을 고려해 잘라낸다."""
    m = re.search(r'<section class="page[^"]*" id="page-%s">' % page_id, html)
    if not m:
        return ""
    depth, start = 1, m.end()
    for t in re.finditer(r"<section\b|</section>", html[m.end():]):
        depth += 1 if t.group().startswith("<section") else -1
        if depth == 0:
            return html[start:m.end() + t.start()]
    return html[start:]


def lecture_block(n):
    path = os.path.join(SRC, f"lecture-{n:02d}.html")
    src = open(path, encoding="utf-8").read()

    title = strip_tags(re.search(r"<h1>(.*?)</h1>", src, re.S).group(1))
    title = title.replace("📘", "").strip()
    sub_m = re.search(r'<div class="sub">(.*?)</div>', src, re.S)
    sub = strip_tags(sub_m.group(1)) if sub_m else ""

    src_m = re.search(r'<div class="src">(.*?)</div>', src, re.S)
    src_note = ""
    if src_m:
        raw = src_m.group(1)
        url_m = re.search(r'href="(https://www\.youtube\.com/[^"]+)"', raw)
        url = url_m.group(1) if url_m else ""
        src_note = ('출처: 경제학 원론 온라인 강좌를 바탕으로 핵심 개념을 재구성한 학습노트입니다. '
                    '원 강의를 그대로 옮긴 것이 아닙니다.'
                    + (f'<br><span class="url">{htmllib.escape(url)}</span>' if url else ''))

    parts = [
        f'<section class="lec" id="lec{n}">',
        '  <div class="lec-head">',
        f'    <div class="lec-no">{n}강</div>',
        f'    <h1>{htmllib.escape(title.split("·", 1)[-1].strip())}</h1>',
        f'    <div class="lec-sub">{htmllib.escape(sub)}</div>',
        f'    <div class="lec-src">{src_note}</div>',
        '  </div>',
    ]

    for key in ORDER:
        body = get_section(src, key)
        if not body.strip():
            continue
        # PDF에는 접힘이 없으므로 퀴즈 답을 모두 펼친다
        body = body.replace("<details class=\"q\">", "<details class=\"q\" open>")
        parts.append(
            f'  <div class="tab-band">{TAB_ICONS[key]} {TAB_LABELS[key]}</div>\n'
            f'  <div class="page" id="lec{n}-{key}">\n{body}\n  </div>'
        )

    parts.append("</section>")
    return "\n".join(parts), title, sub


blocks, toc = [], []
for n in range(1, 19):
    blk, title, sub = lecture_block(n)
    blocks.append(blk)
    name = title.split("·", 1)[-1].strip()
    toc.append(
        f'<li><a href="#lec{n}"><span class="t-no">{n}강</span>'
        f'<span class="t-name">{htmllib.escape(name)}</span></a>'
        f'<div class="t-sub">{htmllib.escape(sub)}</div></li>'
    )

base_css = open(os.path.join(SRC, "lecture.css"), encoding="utf-8").read()
# 인쇄본은 항상 밝은 배경 — 다크모드 블록 제거
base_css = re.sub(r"@media \(prefers-color-scheme: dark\) \{.*?\n\}\n", "", base_css, flags=re.S)

doc = f"""<meta charset="utf-8" />
<title>경제학 원론 학습노트 · 전체 18강</title>
<style>
{base_css}

/* ===== 인쇄 전용 재정의 ===== */
@page {{ size: A4; margin: 16mm 14mm 18mm; }}
body {{ background: #fff; font-size: 10.5pt; }}
.wrap {{ max-width: none; padding: 0; margin: 0; }}

/* 화면용 장치 제거 */
.tabs {{ display: none !important; }}
section.page {{ display: block !important; }}

/* 카드: 인쇄에서는 그림자 없이 얇은 구분선만.
   카드 하나가 페이지보다 긴 경우가 많아 분리를 허용한다.
   대신 표·퀴즈·용어처럼 잘리면 곤란한 작은 단위만 보호한다. */
.card {{
  box-shadow: none; border: 1px solid #dcdcd6; border-radius: 8px;
  padding: 12px 14px; margin-bottom: 10px;
}}
.card h2, .card h3 {{ break-after: avoid-page; page-break-after: avoid; }}
.card h2 {{ font-size: 12.5pt; }}
.card h3 {{ font-size: 11pt; margin: 12px 0 5px; }}
.card p, .card li {{ font-size: 10.5pt; }}
.card .lead {{ font-size: 9pt; }}

/* 표: 화면에서는 가로 스크롤이지만 인쇄에서는 페이지 폭에 맞춘다.
   짧은 표는 통째로 유지하고, 긴 표는 나뉘되 머리행을 다시 인쇄한다. */
.tbl-wrap {{ overflow: visible; margin: 8px 0; }}
thead {{ display: table-header-group; }}
tr {{ break-inside: avoid-page; page-break-inside: avoid; }}
caption {{ break-after: avoid-page; page-break-after: avoid; }}
table {{ min-width: 0; width: 100%; font-size: 9pt; table-layout: fixed; }}
th, td {{ padding: 5px 6px; word-break: keep-all; overflow-wrap: anywhere; }}
th {{ font-size: 8.8pt; }}
table caption {{ font-size: 8.8pt; padding-bottom: 4px; }}

.callout {{ font-size: 9.8pt; padding: 8px 10px; margin: 8px 0;
            break-inside: avoid-page; page-break-inside: avoid; }}
.quote {{ font-size: 10pt; }}
.term-grid {{ grid-template-columns: 1fr 1fr; gap: 7px; }}
.term {{ padding: 7px 9px; break-inside: avoid-page; }}
.term .t {{ font-size: 9.8pt; }}
.term .d {{ font-size: 9pt; }}

/* 퀴즈: 펼친 상태로 인쇄 */
details.q {{ padding: 8px 10px; margin-bottom: 7px;
             break-inside: avoid-page; page-break-inside: avoid; }}
details.q summary {{ font-size: 10pt; list-style: none; }}
details.q summary::-webkit-details-marker {{ display: none; }}
details.q .a {{ font-size: 9.5pt; }}
.steps li {{ font-size: 10.5pt; }}

/* ===== 표지 ===== */
.cover {{ height: 247mm; display: flex; flex-direction: column;
          justify-content: center; text-align: center;
          break-after: page; page-break-after: always; }}
.cover .badge {{ font-size: 46pt; margin-bottom: 6mm; }}
.cover h1 {{ font-size: 30pt; margin: 0 0 4mm; letter-spacing: -0.02em; }}
.cover .cover-sub {{ font-size: 13pt; color: var(--text-secondary); margin-bottom: 14mm; }}
.cover .meta {{ font-size: 10pt; color: var(--muted); line-height: 2; }}
.cover .note {{ margin: 14mm auto 0; max-width: 125mm; font-size: 9pt;
                color: var(--text-secondary); border: 1px solid var(--border);
                border-radius: 8px; padding: 10px 14px; text-align: left; line-height: 1.7; }}

/* ===== 목차 ===== */
.toc {{ break-after: page; page-break-after: always; }}
.toc h2 {{ font-size: 17pt; margin: 0 0 6mm; letter-spacing: -0.02em; }}
.toc ol {{ list-style: none; padding: 0; margin: 0; }}
.toc li {{ padding: 7px 0; border-bottom: 1px solid var(--border);
           break-inside: avoid-page; }}
.toc a {{ text-decoration: none; color: var(--text-primary);
          display: flex; gap: 10px; align-items: baseline; }}
.toc .t-no {{ color: var(--accent); font-weight: 700; font-size: 10.5pt;
              min-width: 13mm; }}
.toc .t-name {{ font-size: 11.5pt; font-weight: 600; }}
.toc .t-sub {{ font-size: 8.6pt; color: var(--muted); margin: 2px 0 0 13mm;
               line-height: 1.5; }}

/* ===== 강의 시작 ===== */
.lec {{ break-before: page; page-break-before: always; }}
.lec-head {{ border-bottom: 2.5px solid var(--accent); padding-bottom: 7px;
             margin-bottom: 12px; break-after: avoid-page; }}
.lec-no {{ font-size: 10pt; font-weight: 700; color: var(--accent); }}
.lec-head h1 {{ font-size: 21pt; margin: 2px 0 4px; letter-spacing: -0.02em; }}
.lec-sub {{ font-size: 9.5pt; color: var(--text-secondary); }}
.lec-src {{ font-size: 8.2pt; color: var(--muted); margin-top: 6px; line-height: 1.6; }}
.lec-src .url {{ word-break: break-all; }}

/* 탭 이름을 인쇄본에서는 구간 제목으로 */
.tab-band {{ margin: 14px 0 8px; padding: 5px 10px; border-radius: 6px;
             background: var(--accent); color: #fff;
             font-size: 10.5pt; font-weight: 700;
             break-after: avoid-page; page-break-after: avoid; }}
</style>

<div class="wrap">

<div class="cover">
  <div class="badge">📘</div>
  <h1>경제학 원론 학습노트</h1>
  <div class="cover-sub">오스트리아학파 경제학 · 전체 18강</div>
  <div class="meta">
    1강 인간행동 · 방법론 &nbsp;→&nbsp; 18강 문명과 자본주의<br>
    심화 강의 · 요약 정리 · 용어집 · 퀴즈 · 생각해보기
  </div>
  <div class="note">
    이 문서는 온라인 강좌를 바탕으로 <b>개념을 한국어로 재구성한 학습노트</b>입니다.
    원본 강의 스크립트를 그대로 옮긴 것이 아닙니다.<br><br>
    논쟁적인 주제에는 강의의 주장과 함께 <b>반론·유의점</b>을 별도 상자로 표시했습니다.
    한쪽 관점만 그대로 받아들이지 말고 비판적으로 읽어보시기를 권합니다.
  </div>
</div>

<div class="toc">
  <h2>목차</h2>
  <ol>
{chr(10).join('    ' + t for t in toc)}
  </ol>
</div>

{chr(10).join(blocks)}

</div>
"""

open(OUT, "w", encoding="utf-8").write(doc)
print(f"wrote {OUT}  ({len(doc):,} chars)")
