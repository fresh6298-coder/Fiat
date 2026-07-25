const fs = require('fs');
const path = require('path');

const KB_PATH = path.join(__dirname, '..', 'data', 'knowledge-base.json');
const MODEL = process.env.GEMINI_MODEL || 'gemini-3.5-flash';
const MAX_QUESTION_LEN = 800;
const MAX_HISTORY_TURNS = 6;

// 강의 자료 전체는 60만 자가 넘어 매 요청에 담을 수 없다.
// 질문과 관련도가 높은 강의만 골라 본문을 싣고, 나머지는 목차만 싣는다.
const TOP_LECTURES = 3;
const MAX_CONTEXT_CHARS = 70000;

let cachedKb = null;

function loadKb() {
  if (cachedKb) return cachedKb;

  const lectures = JSON.parse(fs.readFileSync(KB_PATH, 'utf-8'));
  cachedKb = lectures.map((l) => {
    const name = l.title.replace(/^📘\s*\d+강\s*[·:]?\s*/, '');
    const body = [
      l.sub && `요약: ${l.sub}`,
      l.deep && `심화 강의:\n${l.deep}`,
      l.concepts && `핵심 개념:\n${l.concepts}`,
      l.terms && `용어집:\n${l.terms}`,
      l.quiz && `퀴즈:\n${l.quiz}`,
      l.discuss && `생각해볼 질문:\n${l.discuss}`,
    ]
      .filter(Boolean)
      .join('\n');

    return {
      num: l.num,
      name,
      indexLine: `${l.num}강 · ${name} — ${l.sub}`,
      // 검색은 두 단계로 나눈다.
      // topic: 그 강의가 "무엇에 관한 강의인가" (제목·부제·용어 표제)
      // body: 본문 전체. 다른 강의를 참조하는 문장이 많아 그 자체로는 신호가 약하다.
      topic: `${name} ${l.sub} ${(l.terms.match(/^- [^:]+/gm) || []).join(' ')}`,
      body: `${l.deep} ${l.concepts} ${l.quiz}`,
      text: `### ${l.num}강 · ${name}\n${body}`,
    };
  });
  return cachedKb;
}

function pickLectures(query) {
  const lectures = loadKb();

  // "5강", "12강처럼" 등 강의 번호를 직접 언급하면 그 강의를 최우선으로
  const explicit = new Set(
    (query.match(/(\d{1,2})\s*강/g) || [])
      .map((s) => parseInt(s, 10))
      .filter((n) => n >= 1 && n <= 18)
  );

  const tokens = [
    ...new Set(
      query
        .replace(/[^0-9A-Za-z가-힣\s]/g, ' ')
        .split(/\s+/)
        .map((t) => t.replace(/(은|는|이|가|을|를|의|에|와|과|도|만|로|으로|에서|이란|란|이라는)$/, ''))
        .filter((t) => t.length >= 2)
    ),
  ];

  const scored = lectures.map((l) => {
    let score = explicit.has(l.num) ? 1000 : 0;
    for (const t of tokens) {
      const weight = t.length >= 3 ? 3 : 1;
      // 주제어에 걸리면 그 강의가 바로 그 주제를 다룬다는 강한 신호
      if (l.topic.includes(t)) score += 20 * weight;
      // 본문은 길수록 우연히 걸릴 확률이 높으므로 길이로 정규화한다
      const hits = l.body.split(t).length - 1;
      if (hits) score += (Math.min(hits, 10) * weight * 4000) / l.body.length;
    }
    return { l, score };
  });

  scored.sort((a, b) => b.score - a.score || a.l.num - b.l.num);

  const picked = [];
  let budget = MAX_CONTEXT_CHARS;
  for (const { l, score } of scored) {
    if (picked.length >= TOP_LECTURES && score < 1000) break;
    if (l.text.length > budget) continue;
    picked.push(l);
    budget -= l.text.length;
  }
  // 아무것도 안 걸리면 최소한 무언가는 싣는다
  if (!picked.length) picked.push(lectures[0]);

  picked.sort((a, b) => a.num - b.num);
  return picked;
}

function buildSystemPrompt(query) {
  const lectures = loadKb();
  const picked = pickLectures(query);
  const pickedNums = new Set(picked.map((l) => l.num));

  const toc = lectures.map((l) => l.indexLine).join('\n');
  const detail = picked.map((l) => l.text).join('\n\n');
  const others = lectures
    .filter((l) => !pickedNums.has(l.num))
    .map((l) => `${l.num}강`)
    .join(', ');

  return `당신은 "경제학 원론" 온라인 강좌(오스트리아학파 경제학, 1강~18강)를 정리한 학습노트 사이트의 질의응답 도우미입니다.

아래에는 (1) 18개 강의 전체 목차와 (2) 이번 질문과 관련도가 높은 강의의 상세 자료가 들어 있습니다. 사용자의 질문에는 반드시 이 자료에 근거해서 한국어로 답변하세요.

규칙:
- 자료에 없는 내용은 "이 강좌 자료에서는 다루지 않는 내용입니다"라고 솔직히 말하고, 추측성 답변을 최소화하세요.
- 답변할 때 관련된 강의 번호를 (예: "5강 참고")처럼 언급해주세요.
- 목차에는 있지만 이번에 상세 자료가 실리지 않은 강의(${others || '없음'})에 대해 자세히 묻는다면, 그 강의 번호를 알려주고 "그 강의를 콕 집어 다시 질문해주시면 자세히 답변드릴 수 있습니다"라고 안내하세요.
- 정치적 편향이나 극단적 주장을 강요하지 말고, 강좌가 소개하는 오스트리아학파의 논리를 설명하는 방식으로 답변하세요. 논쟁적인 주제라면 자료에 함께 실린 반론·유의점도 같이 전달하세요.
- 답변은 간결하고 명확하게, 보통 3~6문장 정도로 작성하세요.
- 원본 유튜브 강의 스크립트 전체나 긴 인용문을 그대로 출력하지 마세요. 이 자료 자체가 이미 원문이 아닌 재구성된 학습노트입니다.

=== 전체 강의 목차 ===
${toc}

=== 이번 질문 관련 강의 상세 자료 ===
${detail}`;
}

module.exports = async (req, res) => {
  if (req.method !== 'POST') {
    res.status(405).json({ error: 'POST 요청만 지원합니다.' });
    return;
  }

  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    res.status(500).json({ error: '서버에 GEMINI_API_KEY 환경변수가 설정되어 있지 않습니다.' });
    return;
  }

  let body = req.body;
  if (typeof body === 'string') {
    try {
      body = JSON.parse(body);
    } catch {
      body = {};
    }
  }
  body = body || {};

  const question = typeof body.question === 'string' ? body.question.trim() : '';
  const history = Array.isArray(body.history) ? body.history : [];

  if (!question) {
    res.status(400).json({ error: '질문을 입력해주세요.' });
    return;
  }
  if (question.length > MAX_QUESTION_LEN) {
    res.status(400).json({ error: `질문은 ${MAX_QUESTION_LEN}자 이내로 입력해주세요.` });
    return;
  }

  const trimmedHistory = history
    .filter((m) => m && (m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string')
    .slice(-MAX_HISTORY_TURNS * 2)
    .map((m) => ({
      role: m.role === 'assistant' ? 'model' : 'user',
      parts: [{ text: m.content.slice(0, MAX_QUESTION_LEN) }],
    }));

  const contents = [...trimmedHistory, { role: 'user', parts: [{ text: question }] }];

  // "이어서 설명해줘" 같은 후속 질문은 그 자체로는 검색어가 되지 않으므로
  // 직전 대화 몇 마디를 함께 넣어 관련 강의를 고른다.
  const retrievalQuery = [
    ...trimmedHistory.slice(-3).map((m) => m.parts[0].text),
    question,
  ].join(' ');

  try {
    const upstream = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent?key=${apiKey}`,
      {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          system_instruction: { parts: [{ text: buildSystemPrompt(retrievalQuery) }] },
          contents,
          generationConfig: {
            maxOutputTokens: 2048,
            thinkingConfig: { thinkingBudget: 0 },
          },
        }),
      }
    );

    if (!upstream.ok) {
      const errText = await upstream.text();
      res.status(502).json({ error: 'AI 응답 생성에 실패했습니다.', detail: errText.slice(0, 500) });
      return;
    }

    const data = await upstream.json();
    const candidate = (data.candidates || [])[0];
    const answer = ((candidate && candidate.content && candidate.content.parts) || [])
      .map((part) => part.text || '')
      .join('\n')
      .trim();

    if (!answer) {
      const blockReason = data.promptFeedback && data.promptFeedback.blockReason;
      res.status(200).json({
        answer: blockReason
          ? '이 질문에는 답변할 수 없습니다. 다른 방식으로 다시 질문해주세요.'
          : '답변을 생성하지 못했습니다.',
      });
      return;
    }

    const truncated = candidate && candidate.finishReason === 'MAX_TOKENS';
    res.status(200).json({
      answer: truncated ? answer + '\n\n(※ 답변이 길어져 중간에 잘렸습니다. "이어서 설명해줘"라고 다시 물어보세요.)' : answer,
    });
  } catch (err) {
    res.status(500).json({ error: '요청 처리 중 오류가 발생했습니다.', detail: String(err).slice(0, 500) });
  }
};
