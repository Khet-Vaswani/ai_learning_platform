"""
Tests for Video Q&A passage retrieval (keyword, semantic and hybrid).
A fake embedder is used, so no API key or network is needed.

Run:  venv\\Scripts\\python.exe -m unittest tests.test_hybrid_retrieval -v
"""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.ai import video_qa as vq
from app.ai import embeddings as emb

PASSAGES = [
    "photosynthesis converts light energy into chemical energy inside the chloroplast of plant cells",
    "the mitochondria is the powerhouse of the cell and produces ATP through cellular respiration",
    "newton's second law says force equals mass times acceleration for any moving body",
    "plants make their own food using sunlight water and carbon dioxide in their leaves",
]

# Hand-made "meaning" vectors: passages 0 and 3 are about the same idea (plants making food)
VECTORS = {
    PASSAGES[0]: [1.0, 0.0, 0.0],
    PASSAGES[1]: [0.0, 1.0, 0.0],
    PASSAGES[2]: [0.0, 0.0, 1.0],
    PASSAGES[3]: [0.95, 0.05, 0.0],
}


def fake_embed(texts, task):
    out = []
    for t in texts:
        if t in VECTORS:
            out.append(VECTORS[t])
        elif 'food' in t or 'plants' in t or 'leaves' in t:
            out.append([1.0, 0.0, 0.0])
        else:
            out.append([0.0, 0.0, 1.0])
    return out


def no_embed(texts, task):
    return None


class TestKeywordRetrieval(unittest.TestCase):
    def test_exact_term_ranks_first(self):
        ranked = vq.rank_passages(PASSAGES, "what does the mitochondria do?", mode='keyword')
        self.assertEqual(ranked[0], 1)

    def test_no_match_returns_none(self):
        self.assertIsNone(vq.rank_passages(PASSAGES, "zzz qqq", mode='keyword'))


class TestSemanticAndHybrid(unittest.TestCase):
    def test_semantic_finds_paraphrase_without_shared_words(self):
        # "How do green organisms feed themselves?" shares no key term with passage 0,
        # but its meaning matches the plant passages
        q = "how do green organisms feed themselves? food"
        ranked = vq.rank_passages(PASSAGES, q, mode='semantic', embed=fake_embed)
        self.assertIn(ranked[0], (0, 3))
        self.assertIn(ranked[1], (0, 3))

    def test_hybrid_keeps_both_signals(self):
        q = "photosynthesis and how plants make food"
        ranked = vq.rank_passages(PASSAGES, q, mode='hybrid', embed=fake_embed)
        self.assertEqual(set(ranked[:2]), {0, 3})
        self.assertEqual(ranked[-1], 2)   # unrelated physics passage last

    def test_hybrid_falls_back_to_keyword_without_embeddings(self):
        q = "what does the mitochondria do?"
        self.assertEqual(vq.rank_passages(PASSAGES, q, mode='hybrid', embed=no_embed),
                         vq.rank_passages(PASSAGES, q, mode='keyword'))

    def test_semantic_used_when_no_keyword_matches(self):
        ranked = vq.rank_passages(PASSAGES, "plants feeding", mode='hybrid', embed=fake_embed)
        self.assertIsNotNone(ranked)


class TestRelevantPassages(unittest.TestCase):
    def test_short_transcript_returned_whole(self):
        self.assertEqual(vq.relevant_passages("short text", "q", embed=fake_embed), "short text")

    def test_long_transcript_respects_budget_and_video_order(self):
        transcript = ' '.join(f"word{i} filler text about topic{i % 7}" for i in range(4000))
        out = vq.relevant_passages(transcript, "topic3", max_chars=3000, mode='keyword')
        self.assertLessEqual(len(out.replace('\n[...]\n', '')), 3000)
        # Chosen passages come back in the order they appear in the video
        firsts = [int(p.split()[0][4:]) for p in out.split('\n[...]\n') if p.split()[0].startswith('word')]
        self.assertEqual(firsts, sorted(firsts))

    def test_no_signal_spreads_across_video(self):
        transcript = ' '.join(f"alpha{i}" for i in range(6000))
        out = vq.relevant_passages(transcript, "zzz", max_chars=9000, mode='keyword')
        self.assertIn('[...]', out)
        self.assertNotIn('alpha300 ', out[:3000])   # second chunk is from later in the video, not the next passage


class TestEmbeddingsModule(unittest.TestCase):
    def test_no_api_key_returns_none(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY': ''}), patch.object(emb, '_client', None):
            self.assertIsNone(emb.embed_texts(["hello"]))

    def test_empty_input(self):
        self.assertEqual(emb.embed_texts([]), [])

    def test_vectors_are_normalised(self):
        v = emb._normalise([3.0, 4.0])
        self.assertAlmostEqual(emb.cosine(v, v), 1.0)


if __name__ == '__main__':
    unittest.main()
