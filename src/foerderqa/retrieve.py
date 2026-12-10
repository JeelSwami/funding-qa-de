"""Three retrievers over the same chunks: BM25, dense vectors, and both fused."""
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import snowballstemmer
from fastembed import TextEmbedding
from rank_bm25 import BM25Okapi

from . import corpus

MODEL_DIR = corpus.ROOT / "data" / "models"
INDEX_DIR = corpus.ROOT / "data" / "index"
DEFAULT_MODEL = "intfloat/multilingual-e5-large"

_stem = snowballstemmer.stemmer("german").stemWord
_word = re.compile(r"[a-zäöüß0-9]+")


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in _word.findall(text.lower())]


def indexed_text(chunk: dict) -> str:
    # The document title goes in front so that a passage about "die Antragsfrist"
    # still says which programme it belongs to.
    return f"{chunk['title']}: {chunk['text']}"


def _prefixes(model: str) -> tuple[str, str]:
    # The E5 models were trained with these markers and lose accuracy without them.
    return ("query: ", "passage: ") if "e5" in model else ("", "")


@lru_cache
def _embedder(model: str) -> TextEmbedding:
    return TextEmbedding(model, cache_dir=str(MODEL_DIR))


def _unit(vectors) -> np.ndarray:
    m = np.asarray(list(vectors), dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def _vector_file(model: str) -> Path:
    return INDEX_DIR / (model.replace("/", "__") + ".npy")


def build_vectors(chunks: list[dict], model: str = DEFAULT_MODEL) -> None:
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    passage = _prefixes(model)[1]
    vectors = _unit(_embedder(model).embed([passage + indexed_text(c) for c in chunks], batch_size=8))
    np.save(_vector_file(model), vectors)


class Retriever:
    def __init__(self, model: str = DEFAULT_MODEL):
        self.model = model
        self.chunks = corpus.load()
        self.bm25 = BM25Okapi([tokens(indexed_text(c)) for c in self.chunks])
        self.vectors = np.load(_vector_file(model))
        if len(self.vectors) != len(self.chunks):
            raise RuntimeError("Vector index is out of date. Run `foerderqa ingest`.")

    def _bm25_order(self, question: str) -> np.ndarray:
        return np.argsort(-self.bm25.get_scores(tokens(question)), kind="stable")

    def _dense_order(self, question: str) -> np.ndarray:
        q = _unit(_embedder(self.model).embed([_prefixes(self.model)[0] + question]))[0]
        return np.argsort(-(self.vectors @ q), kind="stable")

    def search(self, question: str, k: int = 5, mode: str = "dense") -> list[dict]:
        if mode == "bm25":
            order = self._bm25_order(question)
        elif mode == "dense":
            order = self._dense_order(question)
        else:
            # Reciprocal rank fusion with the usual constant of 60.
            score = np.zeros(len(self.chunks))
            for ranking in (self._bm25_order(question), self._dense_order(question)):
                score[ranking] += 1.0 / (60 + np.arange(1, len(ranking) + 1))
            order = np.argsort(-score, kind="stable")
        return [self.chunks[i] for i in order[:k]]
