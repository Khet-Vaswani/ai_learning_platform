"""
Build the Video Q&A retrieval evaluation set.

  1. Finds long, captioned educational YouTube lectures (YouTube Data API).
  2. Downloads their transcripts (cached in eval/.cache/, not committed).
  3. For a few randomly chosen passages per video, asks the LLM to write one
     student question that the passage answers, in DIFFERENT words from the
     passage (so keyword matching alone can't find it — the hard, realistic case).

Output: eval/dataset.json  (video ids, questions and the index of the passage that
answers each one; no transcript text, so no third-party content is committed).

Run:  venv\\Scripts\\python.exe -m eval.build_dataset
Needs YOUTUBE_API_KEY and GEMINI_API_KEY or GROQ_API_KEY in .env.
"""

import json
import os
import random
import sys

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.ai.video_qa import split_passages, MAX_TRANSCRIPT_CHARS   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, '.cache')
SEED = 42
QUESTIONS_PER_VIDEO = 5

TOPICS = ["photosynthesis lecture", "operating systems process scheduling lecture",
          "microeconomics supply and demand lecture", "newton's laws of motion lecture",
          "data structures linked list lecture", "human heart anatomy lecture",
          "machine learning gradient descent lecture", "organic chemistry functional groups lecture"]


def find_videos():
    from googleapiclient.discovery import build
    yt = build('youtube', 'v3', developerKey=os.getenv('YOUTUBE_API_KEY'))
    found = []
    for topic in TOPICS:
        res = yt.search().list(q=topic, part='snippet', type='video', maxResults=5, videoCaption='closedCaption',
                               videoDuration='long', relevanceLanguage='en', safeSearch='strict').execute()
        found.append([(i['id']['videoId'], i['snippet']['title']) for i in res.get('items', [])])
    return found


def get_transcript(video_id):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f'{video_id}.txt')
    if os.path.exists(path):
        return open(path, encoding='utf-8').read()
    from app.ai.transcript_extractor import extract_youtube_captions
    text = extract_youtube_captions(video_id).get('transcript', '')
    if text:
        open(path, 'w', encoding='utf-8').write(text)
    return text


def write_question(passage):
    from app.ai.quiz_generator import _generate
    prompt = f"""Here is a passage from a lecture transcript:

\"\"\"{passage}\"\"\"

Write ONE question a student might ask that this passage answers.
Rules: use your own words; do not copy any phrase of 3+ words from the passage; avoid the passage's
most distinctive technical terms where a plain-language description works; the question must be
answerable from this passage alone. Return JSON: {{"question": "..."}}"""
    raw = _generate(prompt, max_tokens=300, system="You write evaluation questions. Return only JSON.")
    return json.loads(raw.replace('```json', '').replace('```', '').strip())['question'].strip()


def main():
    rng = random.Random(SEED)
    dataset = []
    for candidates in find_videos():
        # First candidate per topic whose transcript is long enough that retrieval actually matters
        for video_id, title in candidates:
            text = get_transcript(video_id)
            if len(text) > MAX_TRANSCRIPT_CHARS * 1.5:
                break
        else:
            continue
        passages = split_passages(text)
        picks = rng.sample(range(len(passages)), min(QUESTIONS_PER_VIDEO, len(passages)))
        for idx in picks:
            try:
                q = write_question(passages[idx])
            except Exception as e:
                print(f'  skip passage {idx}: {e}')
                continue
            dataset.append({'video_id': video_id, 'title': title, 'question': q, 'gold_passage': idx,
                            'num_passages': len(passages)})
            print(f'  [{video_id}] p{idx}/{len(passages)}: {q}')
    with open(os.path.join(HERE, 'dataset.json'), 'w', encoding='utf-8') as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)
    print(f'\nSaved {len(dataset)} questions from {len({d["video_id"] for d in dataset})} videos')


if __name__ == '__main__':
    main()
