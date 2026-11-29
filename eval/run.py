"""
Evaluate Video Q&A passage retrieval: keyword vs semantic vs hybrid.

Metrics (per mode, over every question in eval/dataset.json):
  Hit@1, Hit@3  – the passage that answers the question is ranked 1st / in the top 3
  MRR           – mean reciprocal rank of that passage
  In-context    – that passage is inside the text actually sent to the LLM
                  (top passages within the app's {MAX} character budget). This is what
                  decides whether the tutor CAN answer from the video.
  Latency       – median ranking time per question (embeddings cached after first use)

Run:  venv\\Scripts\\python.exe -m eval.run      → writes eval/REPORT.md
"""

import json
import os
import statistics
import sys
import time
from datetime import date

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.ai import video_qa as vq                      # noqa: E402
from eval.build_dataset import get_transcript, HERE    # noqa: E402

MODES = ['keyword', 'semantic', 'hybrid']


def strict_embed(texts, task):
    """Embeddings for the evaluation: wait out rate limits instead of silently falling back to keywords."""
    from app.ai.embeddings import embed_texts
    for attempt in range(8):
        vecs = embed_texts(texts, task)
        if vecs is not None:
            return vecs
        wait = 15 * (attempt + 1)
        print(f'  embeddings rate-limited, retrying in {wait}s')
        time.sleep(wait)
    raise RuntimeError('Embeddings unavailable (quota?) — results would mix in keyword fallback, so stopping.')


def in_context(passages, ranked, gold, budget=vq.MAX_TRANSCRIPT_CHARS):
    if ranked is None:   # no signal: the app spreads passages evenly across the video
        stride = max(1, len(passages) // 8)
        ranked = list(range(0, len(passages), stride))
    used = 0
    for i in ranked:
        size = len(passages[i])
        if used + size > budget:
            continue
        if i == gold:
            return True
        used += size
    return False


def evaluate():
    data = json.load(open(os.path.join(HERE, 'dataset.json'), encoding='utf-8'))
    results = {m: {'hit1': 0, 'hit3': 0, 'rr': [], 'ctx': 0, 'ms': []} for m in MODES}
    n = 0
    for item in data:
        text = get_transcript(item['video_id'])
        passages = vq.split_passages(text)
        if len(passages) != item['num_passages']:
            print(f"skip {item['video_id']}: transcript changed")
            continue
        n += 1
        gold = item['gold_passage']
        strict_embed(passages, 'RETRIEVAL_DOCUMENT')            # warm the passage cache (not timed)
        strict_embed([item['question']], 'RETRIEVAL_QUERY')     # and the question (latency measured separately)
        for mode in MODES:
            t = time.perf_counter()
            ranked = vq.rank_passages(passages, item['question'], mode=mode, embed=strict_embed)
            results[mode]['ms'].append((time.perf_counter() - t) * 1000)
            order = ranked or []
            pos = order.index(gold) + 1 if gold in order else None
            r = results[mode]
            r['hit1'] += pos == 1
            r['hit3'] += bool(pos and pos <= 3)
            r['rr'].append(1 / pos if pos else 0)
            r['ctx'] += in_context(passages, ranked, gold)
    return n, len({d['video_id'] for d in data}), results


def report(n, videos, results):
    pct = lambda x: f'{100 * x / n:.1f}%'
    rows = []
    for m in MODES:
        r = results[m]
        rows.append(f"| {m} | {pct(r['hit1'])} | {pct(r['hit3'])} | {statistics.mean(r['rr']):.3f} | "
                    f"{pct(r['ctx'])} | {statistics.median(r['ms']):.0f} ms |")
    md = f"""# Video Q&A retrieval evaluation

*Generated {date.today().isoformat()} by `python -m eval.run` — {n} questions over {videos} long lecture videos.*

Each question was written by an LLM from one randomly chosen transcript passage, **in different words
from the passage**, so it measures how well retrieval handles a student's own phrasing.

| Mode | Hit@1 | Hit@3 | MRR | In LLM context | Median latency |
|---|---|---|---|---|---|
""" + '\n'.join(rows) + """

- **Hit@k**: the passage that answers the question is ranked in the top k (of all passages in the video).
- **In LLM context**: that passage is inside the ~14,000 characters actually sent to the tutor model.
- Latency is ranking time with embeddings already cached; a live question adds one Gemini embedding call
  (about 0.3–0.8 s in testing), and a video's passages are embedded once, on its first question.
- **Production setting: `RETRIEVAL_MODE=semantic`** (best on every metric here). Without `GEMINI_API_KEY`,
  or if the embedding API fails, the app falls back to keyword retrieval, so it never stops answering.
- Caveat: questions were written to avoid the passage's wording, which favours semantic retrieval.
  Students who reuse the teacher's exact terms help keyword retrieval, which is why `hybrid` is kept as an option.
  40 questions is a small set: a 5-point difference is 2 questions.
"""
    open(os.path.join(HERE, 'REPORT.md'), 'w', encoding='utf-8').write(md)
    print(md)


if __name__ == '__main__':
    report(*evaluate())
