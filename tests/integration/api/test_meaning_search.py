"""Search by meaning: ranking, caching, and an honest way back to words."""

import json
import threading
from array import array
from collections.abc import Iterator, Sequence
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from aetherforge_api.meaning import (
    Embedder,
    MeaningSearch,
    OllamaEmbedder,
    Vector,
    VectorCache,
    WordSearch,
    functions,
    fuse,
    outline,
    search_builder,
)
from aetherforge_api.models import EmbeddingRecord
from aetherforge_api.settings import settings
from aetherforge_core.swarm.contracts import ModelUnavailable
from sqlalchemy import func, select

from tests.integration.api.test_question_swarm import answers, submit
from tests.integration.api.test_swarm_worker import Workspace, workspace
from tests.support import ScriptedModel, repository_fetch

__all__ = ["workspace"]

FILES = {
    "shop/session.py": "import time\n\n\ndef expire(record):\n    return record.age > 0\n",
    "shop/colours.py": "def paint(wall):\n    return wall\n",
    "tests/test_session.py": "def test_expire():\n    assert True\n",
}
QUESTION = "Why are people signed out too early?"


class TopicEmbedder:
    """Knows two topics, as a stand-in for a model that knows what words mean."""

    model = "test/topics"

    def __init__(self, *, fails: bool = False) -> None:
        self.texts: list[str] = []
        self._fails = fails

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[Vector]:
        if self._fails:
            raise ModelUnavailable("Down.")
        self.texts += texts
        login = ("signed out", "session", "expire")
        return [
            array("f", [1.0, 0.0] if any(word in text for word in login) else [0.0, 1.0])
            for text in texts
        ]


def test_code_is_found_without_sharing_a_word_with_the_question() -> None:
    assert WordSearch(FILES).places(QUESTION) == []
    embedder: Embedder = TopicEmbedder()
    places = MeaningSearch(FILES, embedder).places(QUESTION)
    # The best file comes first, at the function, and tests are left to the test finder.
    assert places[0] == ("shop/session.py", 4)
    assert "tests/test_session.py" not in dict(places)


def test_outlines_functions_and_fusion() -> None:
    text = '"""Money."""\n\n\nclass Till:\n    def total(self):\n        return 1\n'
    assert outline("till.py", text) == "till.py\nMoney.\nDefines: Till, total"
    assert [line for line, _ in functions("till.py", text)] == [4, 5]
    assert (
        outline("broken.py", "def (").startswith("broken.py") and functions("b.py", "def (") == []
    )
    assert fuse([("a", 1), ("b", 2)], [("b", 9), ("c", 3)]) == [("b", 2), ("a", 1), ("c", 3)]


def test_unchanged_code_is_embedded_once_and_never_stored(workspace: Workspace) -> None:
    cache = VectorCache(workspace.sessions)
    first, second = TopicEmbedder(), TopicEmbedder()
    expected = MeaningSearch(FILES, first, cache).places(QUESTION)
    assert MeaningSearch(FILES, second, cache).places(QUESTION) == expected
    assert len(first.texts) > 1 and second.texts == [QUESTION]
    count = workspace.session.scalar(
        select(func.count())
        .select_from(EmbeddingRecord)
        .where(EmbeddingRecord.model == TopicEmbedder.model)
    )
    assert count == len(first.texts) - 1
    assert {"model", "content_hash", "vector", "created_at"} == set(
        EmbeddingRecord.__table__.columns.keys()
    )


@pytest.mark.parametrize("fails", [False, True])
def test_a_run_says_how_it_searched(workspace: Workspace, fails: bool) -> None:
    run_id = submit(workspace)
    embedder = TopicEmbedder(fails=fails)

    def by_meaning(files: dict[str, str]) -> MeaningSearch:
        return MeaningSearch(files, embedder)

    workspace.work(
        ScriptedModel(answers("pass")),
        fetch=repository_fetch({"shop/cart.py": "def cart_total(items):\n    return 0\n"}),
        search=by_meaning,
    )
    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"
    calls = [(item["succeeded"], item["detail"]) for item in workspace.get(f"/runs/{run_id}/calls")]
    if fails:
        assert (False, "ModelUnavailable") in calls
        assert (True, "searched words from the question") in calls
    else:
        assert (True, "searched by meaning and by words from the question") in calls


class Ollama(BaseHTTPRequestHandler):
    asked: list[dict[str, Any]] = []
    reply: dict[str, Any] = {}

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append({"path": self.path, **body})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(self.reply).encode())

    def log_message(self, format: str, *args: Any) -> None:
        del format, args


@pytest.fixture
def ollama() -> Iterator[str]:
    Ollama.asked = []
    server = HTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()


def test_the_local_model_is_asked_correctly_and_checked(ollama: str) -> None:
    embedder = OllamaEmbedder(ollama, "nomic-embed-text")
    Ollama.reply = {"embeddings": [[3.0, 4.0]]}
    (vector,) = embedder.embed(["def a(): ..."])
    assert [round(value, 3) for value in vector] == [0.6, 0.8]
    embedder.embed(["why?"], query=True)
    assert Ollama.asked[0]["path"] == "/api/embed"
    assert [item["input"][0].split(":")[0] for item in Ollama.asked] == [
        "search_document",
        "search_query",
    ]
    bad: list[dict[str, Any]] = [{}, {"embeddings": []}, {"embeddings": [[0.0]]}]
    for Ollama.reply in [*bad, {"embeddings": ["text"]}]:
        with pytest.raises(ModelUnavailable):
            embedder.embed(["def a(): ..."])


def test_source_code_is_never_embedded_on_another_machine(workspace: Workspace) -> None:
    with pytest.raises(ValueError, match="this machine"):
        OllamaEmbedder("https://ollama.example/v1", "nomic-embed-text")
    off = settings.model_copy(update={"embedding_model": ""})
    assert isinstance(search_builder(off, workspace.sessions)(FILES), WordSearch)
