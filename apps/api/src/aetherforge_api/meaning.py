"""Find code by what it means, not only by the words it contains.

A small embedding model on this machine turns text into vectors; similar meanings get
similar vectors. Files are compared by an outline first, and only the best files by
function, so a large repository stays affordable. The result is merged with the word
search, because each finds places the other misses.
"""

import ast
import hashlib
import json
import math
import threading
import urllib.request
import warnings
from array import array
from collections.abc import Callable, Sequence
from typing import Any, Protocol, cast

from aetherforge_core.swarm.contracts import ModelUnavailable
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from aetherforge_api.model_gateway import is_loopback
from aetherforge_api.models import EmbeddingRecord
from aetherforge_api.repo_source import best_places, is_test
from aetherforge_api.settings import Settings

type Vector = array[float]
type Place = tuple[str, int]

_BATCH = 64
_MAX_FILES = 3_000
_FILES_IN_DETAIL = 12
_FUNCTIONS_PER_FILE = 40
_SNIPPET = 1_200
# The usual constant of reciprocal rank fusion; it was not tuned on our own cases.
_FUSION = 60


class Embedder(Protocol):
    @property
    def model(self) -> str: ...

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[Vector]: ...


class OllamaEmbedder:
    """A local embedding model. Source code never leaves this machine."""

    def __init__(self, base_url: str, model: str, *, timeout: float = 120.0) -> None:
        if not is_loopback(base_url):
            raise ValueError("AETHERFORGE_OLLAMA_URL must point to this machine.")
        self._url = base_url.rstrip("/").removesuffix("/v1") + "/api/embed"
        self.model = model
        self._timeout = timeout

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[Vector]:
        # Nomic's models were trained with these prefixes and need them.
        prefix = ("search_query: " if query else "search_document: ") * ("nomic" in self.model)
        body = {"model": self.model, "input": [prefix + text for text in texts], "truncate": True}
        request = urllib.request.Request(
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                answer = json.loads(response.read(50_000_000))
            vectors = [_unit(row) for row in answer["embeddings"]]
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise ModelUnavailable(f"Embedding error: {type(error).__name__}.") from None
        if len(vectors) != len(texts):
            raise ModelUnavailable("The embedding model skipped some texts.")
        return vectors


class VectorCache:
    """Remembers vectors by the hash of their text, so unchanged code is embedded once."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get(self, model: str, hashes: list[str]) -> dict[str, Vector]:
        with self._session_factory() as session:
            rows = session.execute(
                select(EmbeddingRecord.content_hash, EmbeddingRecord.vector).where(
                    EmbeddingRecord.model == model, EmbeddingRecord.content_hash.in_(hashes)
                )
            )
            return {key: array("f", vector) for key, vector in rows}

    def put(self, model: str, vectors: dict[str, Vector]) -> None:
        rows = [
            {"model": model, "content_hash": key, "vector": vector.tobytes()}
            for key, vector in vectors.items()
        ]
        with self._session_factory.begin() as session:
            session.execute(insert(EmbeddingRecord).values(rows).on_conflict_do_nothing())


class WordSearch:
    """Ranks files by the words of the question alone."""

    detail = "searched words from the question"

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files

    def places(self, question: str) -> list[Place]:
        return best_places(self.files, question)


class MeaningSearch:
    """Ranks files by meaning and by words together."""

    detail = "searched by meaning and by words from the question"

    def __init__(
        self, files: dict[str, str], embedder: Embedder, cache: VectorCache | None = None
    ) -> None:
        self.files = files
        self._embedder = embedder
        self._cache = cache
        # Agents that work at the same time share one index.
        self._lock = threading.Lock()
        self._outlines: dict[str, Vector] = {}
        self._failed = False

    def places(self, question: str) -> list[Place]:
        """Raise ``ModelUnavailable`` if the embedding model cannot be used."""
        with self._lock:
            if self._failed:
                raise ModelUnavailable("Search by meaning is not available in this run.")
            try:
                similar = self._similar(question)
            except ModelUnavailable:
                self._failed = True
                raise
        return fuse(similar, best_places(self.files, question))

    def _similar(self, question: str) -> list[Place]:
        (wanted,) = self._embedder.embed([question[:2_000]], query=True)
        if not self._outlines:
            paths = [path for path in self.files if path.endswith(".py") and not is_test(path)]
            texts = [outline(path, self.files[path]) for path in paths[:_MAX_FILES]]
            self._outlines = dict(zip(paths, self._vectors(texts)))
        scores = {path: math.sumprod(wanted, vector) for path, vector in self._outlines.items()}
        best = sorted(scores, key=lambda path: (-scores[path], path))
        parts = [
            (path, line, text)
            for path in best[:_FILES_IN_DETAIL]
            for line, text in functions(path, self.files[path])
        ]
        closest: dict[str, tuple[float, int]] = {}
        for (path, line, _), vector in zip(parts, self._vectors([text for _, _, text in parts])):
            score = math.sumprod(wanted, vector)
            if path not in closest or score > closest[path][0]:
                closest[path] = (score, line)
        # A file counts by its best function, or by its outline if it has none.
        detailed = sorted(
            best[:_FILES_IN_DETAIL],
            key=lambda path: (-closest.get(path, (scores[path], 1))[0], path),
        )
        return [(path, closest.get(path, (0.0, 1))[1]) for path in detailed]

    def _vectors(self, texts: list[str]) -> list[Vector]:
        keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
        model = self._embedder.model
        known = self._cache.get(model, keys) if self._cache and keys else {}
        missing = {key: text for key, text in zip(keys, texts) if key not in known}
        for start in range(0, len(missing), _BATCH):
            batch = dict(list(missing.items())[start : start + _BATCH])
            fresh = dict(zip(batch, self._embedder.embed(list(batch.values()))))
            known.update(fresh)
            if self._cache:
                # Saved batch by batch, so an interrupted run does not start over.
                self._cache.put(model, fresh)
        return [known[key] for key in keys]


type Search = WordSearch | MeaningSearch


def fuse(*rankings: list[Place]) -> list[Place]:
    """Reciprocal rank fusion: a place that several rankings like comes first."""
    score: dict[str, float] = {}
    line: dict[str, int] = {}
    for ranking in rankings:
        for rank, (path, number) in enumerate(ranking, 1):
            score[path] = score.get(path, 0.0) + 1 / (_FUSION + rank)
            line.setdefault(path, number)
    return [(path, line[path]) for path in sorted(score, key=lambda path: (-score[path], path))]


def outline(path: str, text: str) -> str:
    """What a file is about: its name, its docstring, and what it defines."""
    tree = _parse(text)
    if tree is None:
        return f"{path}\n{text[:_SNIPPET]}"
    names = [node.name for node in ast.walk(tree) if isinstance(node, _DEFINITIONS)]
    doc = (ast.get_docstring(tree) or "")[:300]
    return f"{path}\n{doc}\nDefines: {', '.join(names)}"[:_SNIPPET]


def functions(path: str, text: str) -> list[tuple[int, str]]:
    """The first line and beginning of each function and class in a file."""
    tree = _parse(text)
    if tree is None:
        return []
    lines = text.splitlines()
    found = sorted(
        (node.lineno, node.end_lineno or node.lineno)
        for node in ast.walk(tree)
        if isinstance(node, _DEFINITIONS)
    )
    return [
        (first, f"{path}\n" + "\n".join(lines[first - 1 : last])[:_SNIPPET])
        for first, last in found[:_FUNCTIONS_PER_FILE]
    ]


_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _parse(text: str) -> ast.Module | None:
    """Parsing only builds a tree; it never runs the repository's code."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(text)
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return None


def _unit(row: Any) -> Vector:
    vector = array("f", cast(list[float], row))
    length = math.sqrt(math.sumprod(vector, vector))
    if not length:
        raise ValueError("An embedding must not be empty.")
    return array("f", (value / length for value in vector))


def search_builder(
    config: Settings, session_factory: sessionmaker[Session]
) -> Callable[[dict[str, str]], Search]:
    """Choose how agents search, from the configuration."""
    if not config.embedding_model:
        return WordSearch
    embedder = OllamaEmbedder(config.ollama_url, config.embedding_model)
    cache = VectorCache(session_factory)
    return lambda files: MeaningSearch(files, embedder, cache)
