// print.html을 A4 PDF로 렌더링한다.
//
// 사용법:
//   python3 scripts/build-print-html.py   # 먼저 print.html 생성
//   npm install playwright                # 최초 1회
//   node scripts/render-pdf.mjs
//
// PLAYWRIGHT_CHROMIUM 환경변수로 크로미움 경로를 지정할 수 있다.
// 지정하지 않으면 playwright가 설치한 브라우저를 사용한다.

import fs from 'fs';
import path from 'path';

let chromium;
try {
  ({ chromium } = await import('playwright'));
} catch {
  console.error('playwright가 설치되어 있지 않습니다.  npm install playwright 후 다시 실행하세요.');
  process.exit(1);
}

const root = path.resolve(new URL('..', import.meta.url).pathname);
const input = path.join(root, 'print.html');
const output = path.join(root, '경제학원론_학습노트_전체18강.pdf');

if (!fs.existsSync(input)) {
  console.error('print.html이 없습니다.  먼저 python3 scripts/build-print-html.py 를 실행하세요.');
  process.exit(1);
}

const executablePath = process.env.PLAYWRIGHT_CHROMIUM || undefined;
const browser = await chromium.launch(executablePath ? { executablePath } : {});
const page = await browser.newPage();

// 500KB가 넘는 문서라 레이아웃이 끝나기 전에 인쇄하면 뒷부분이 잘린다.
page.setDefaultTimeout(180000);
await page.goto('file://' + input, { waitUntil: 'load', timeout: 180000 });
await page.emulateMedia({ media: 'print' });
await page.evaluate(() => document.fonts.ready);
// 인쇄 레이아웃이 실제로 확정될 때까지 문서 높이가 멈추는지 확인한다
await page.evaluate(async () => {
  let last = -1;
  for (let i = 0; i < 40; i++) {
    const h = document.body.scrollHeight;
    if (h === last) return h;
    last = h;
    await new Promise((r) => setTimeout(r, 250));
  }
  return last;
});

const style = `font-size:8px; font-family:system-ui,sans-serif; color:#8a8880;
  width:100%; padding:0 14mm; display:flex; justify-content:space-between;`;

await page.pdf({
  path: output,
  format: 'A4',
  printBackground: true,
  displayHeaderFooter: true,
  headerTemplate: `<div style="${style}"><span>경제학 원론 학습노트</span><span></span></div>`,
  footerTemplate: `<div style="${style}"><span></span><span class="pageNumber"></span></div>`,
  margin: { top: '18mm', bottom: '16mm', left: '14mm', right: '14mm' },
});

await browser.close();

const mb = (fs.statSync(output).size / 1024 / 1024).toFixed(1);
console.log(`PDF 생성 완료: ${path.basename(output)} (${mb} MB)`);
