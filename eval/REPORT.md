# Video Q&A retrieval evaluation

*Generated 2026-11-29 by `python -m eval.run` — 40 questions over 8 long lecture videos.*

Each question was written by an LLM from one randomly chosen transcript passage, **in different words
from the passage**, so it measures how well retrieval handles a student's own phrasing.

| Mode | Hit@1 | Hit@3 | MRR | In LLM context | Median latency |
|---|---|---|---|---|---|
| keyword | 30.0% | 62.5% | 0.487 | 82.5% | 14 ms |
| semantic | 52.5% | 80.0% | 0.695 | 97.5% | 20 ms |
| hybrid | 42.5% | 77.5% | 0.614 | 92.5% | 19 ms |

- **Hit@k**: the passage that answers the question is ranked in the top k (of all passages in the video).
- **In LLM context**: that passage is inside the ~14,000 characters actually sent to the tutor model.
- Latency is ranking time with embeddings already cached; a live question adds one Gemini embedding call
  (about 0.3–0.8 s in testing), and a video's passages are embedded once, on its first question.
- **Production setting: `RETRIEVAL_MODE=semantic`** (best on every metric here). Without `GEMINI_API_KEY`,
  or if the embedding API fails, the app falls back to keyword retrieval, so it never stops answering.
- Caveat: questions were written to avoid the passage's wording, which favours semantic retrieval.
  Students who reuse the teacher's exact terms help keyword retrieval, which is why `hybrid` is kept as an option.
  40 questions is a small set: a 5-point difference is 2 questions.
