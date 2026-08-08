"""Knowledge base loader + lightweight lexical retriever.

Loads markdown guidance articles and indexes them with TF-IDF over a
pure-stdlib implementation (no numpy/sklearn/embedding API required),
so the RAG agent works offline and with zero external dependencies.

The retriever is intentionally behind a small interface (`search`) so a
production deployment can swap this for pgvector / a hosted embedding
index — built from an actual gov.uk/HMRC scrape with source URLs
attached to each chunk — without touching the drafting agent that
calls it. Same contract, different implementation.
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

_WORD = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _WORD.findall(text.lower())


@dataclass
class Article:
    id: str
    title: str
    text: str
    tokens: list[str] = field(default_factory=list)
    tf: Counter = field(default_factory=Counter)


class KnowledgeBase:
    """In-memory TF-IDF index over a directory of markdown articles."""

    def __init__(self, kb_dir: str):
        self.kb_dir = kb_dir
        self.articles: list[Article] = []
        self.df: Counter = Counter()  # document frequency per term
        self._load()
        self._n = max(1, len(self.articles))

    def _load(self) -> None:
        if not os.path.isdir(self.kb_dir):
            return
        for fname in sorted(os.listdir(self.kb_dir)):
            if not fname.endswith(".md"):
                continue
            path = os.path.join(self.kb_dir, fname)
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
            title_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
            title = title_match.group(1).strip() if title_match else fname
            tokens = _tokenize(text)
            art = Article(id=fname[:-3], title=title, text=text.strip(), tokens=tokens, tf=Counter(tokens))
            self.articles.append(art)
            for term in set(tokens):
                self.df[term] += 1

    def _idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log((self._n + 1) / (df + 1)) + 1.0

    def _vector(self, tf: Counter) -> dict[str, float]:
        total = sum(tf.values()) or 1
        return {t: (c / total) * self._idf(t) for t, c in tf.items()}

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        common = set(a) & set(b)
        if not common:
            return 0.0
        num = sum(a[t] * b[t] for t in common)
        da = math.sqrt(sum(v * v for v in a.values())) or 1.0
        db = math.sqrt(sum(v * v for v in b.values())) or 1.0
        return num / (da * db)

    def search(self, query: str, top_k: int = 3) -> list[tuple[Article, float]]:
        q_tokens = _tokenize(query)
        if not q_tokens or not self.articles:
            return []
        q_vec = self._vector(Counter(q_tokens))
        scored = []
        for art in self.articles:
            art_vec = self._vector(art.tf)
            score = self._cosine(q_vec, art_vec)
            if score > 0:
                scored.append((art, score))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


_KB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kb")
kb = KnowledgeBase(_KB_DIR)
