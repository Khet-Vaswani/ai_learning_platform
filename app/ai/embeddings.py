# ============================================================
# embeddings.py — Semantic vectors for transcript passages and questions
# Uses Gemini embeddings when GEMINI_API_KEY is set. Every failure returns
# None, so callers fall back to keyword retrieval and the app keeps working.
# ============================================================

import hashlib
import math
import os
from collections import OrderedDict

EMBED_MODEL = os.getenv('EMBED_MODEL', 'gemini-embedding-001')
EMBED_DIM   = int(os.getenv('EMBED_DIM', 768))     # smaller vectors: faster, still accurate for passages
BATCH_SIZE  = 100                                  # Gemini's limit per request
CACHE_SIZE  = 5000                                 # passages kept in memory per process

_cache = OrderedDict()   # (task, sha1(text)) -> vector
_client = None


def _get_client():
    global _client
    if _client is None:
        key = os.getenv('GEMINI_API_KEY')
        if not key:
            return None
        from google import genai
        _client = genai.Client(api_key=key)
    return _client


def _key(task, text):
    return task, hashlib.sha1(text.encode('utf-8')).hexdigest()


def _remember(k, vec):
    _cache[k] = vec
    _cache.move_to_end(k)
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)


def _normalise(vec):
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def embed_texts(texts, task='RETRIEVAL_DOCUMENT'):
    """
    One unit-length vector per text, or None if embeddings are unavailable
    (no API key, network error, quota). Results are cached in memory.
    task: 'RETRIEVAL_DOCUMENT' for passages, 'RETRIEVAL_QUERY' for questions.
    """
    if not texts:
        return []
    client = _get_client()
    if client is None:
        return None

    missing = [t for t in dict.fromkeys(texts) if _key(task, t) not in _cache]
    try:
        from google.genai import types
        for start in range(0, len(missing), BATCH_SIZE):
            batch = missing[start:start + BATCH_SIZE]
            result = client.models.embed_content(
                model=EMBED_MODEL, contents=batch,
                config=types.EmbedContentConfig(task_type=task, output_dimensionality=EMBED_DIM))
            for text, emb in zip(batch, result.embeddings):
                _remember(_key(task, text), _normalise(emb.values))
    except Exception as e:
        print(f'[Embeddings] unavailable, using keyword retrieval: {type(e).__name__}: {str(e)[:120]}')
        return None
    return [_cache[_key(task, t)] for t in texts]


def cosine(a, b):
    """Cosine similarity of two unit-length vectors."""
    return sum(x * y for x, y in zip(a, b))
