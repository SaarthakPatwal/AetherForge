"""The repository reader accepts only GitHub links and keeps everything in memory."""

import io
import json
import zipfile

import pytest
from aetherforge_api.repo_source import (
    RepositoryError,
    RepoSnapshot,
    best_start,
    fetch_history,
    fetch_snapshot,
    github_request,
    keywords,
    parse_repository_url,
    read_archive,
    resolve_path,
    search,
    window_start,
)

from tests.support import repository_fetch, zipped


def test_only_plain_github_repository_links_are_accepted() -> None:
    assert parse_repository_url("https://github.com/psf/requests.git/") == ("psf", "requests")
    for url in (
        "http://github.com/a/b",
        "https://github.com.evil.example/a/b",
        "https://evil.example/https://github.com/a/b",
        "https://github.com/a/b/../../c",
        "https://github.com/a/..",
        "https://user@github.com/a/b",
        "file:///etc/passwd",
    ):
        with pytest.raises(RepositoryError):
            parse_repository_url(url)


def test_the_archive_is_filtered_and_searchable() -> None:
    files = read_archive(
        zipped(
            {
                "shop/cart.py": "def total(items):\n    return sum(items)\n",
                "tests/test_cart.py": "from shop.cart import total\n",
                ".env": "SECRET=1",
                "node_modules/x/y.py": "total = 1",
                "logo.png": "x",
            }
        )
    )
    assert sorted(files) == ["shop/cart.py", "tests/test_cart.py"]
    assert [hit[0] for hit in search(files, "TOTAL")][0] == "shop/cart.py"
    assert "cart_total" in keywords("Why does cart_total fail when the code is empty?")


def test_an_unusable_archive_is_refused() -> None:
    with pytest.raises(RepositoryError, match="Python"):
        read_archive(zipped({"README.md": "no code"}))
    with pytest.raises(RepositoryError, match="unreadable"):
        read_archive(b"not a zip")
    with io.BytesIO() as buffer:
        zipfile.ZipFile(buffer, "w").close()
        with pytest.raises(RepositoryError):
            read_archive(buffer.getvalue())


def test_a_snapshot_is_pinned_to_one_commit() -> None:
    asked: list[str] = []
    fetch = repository_fetch({"a.py": "x = 1\n"}, asked)
    snapshot = fetch_snapshot("https://github.com/o/n", fetch)
    assert snapshot.sha == "a" * 40 and snapshot.files == {"a.py": "x = 1\n"}
    # The archive names its own commit, so GitHub's limited API is not needed to start.
    assert asked == ["https://codeload.github.com/o/n/zip/HEAD"]
    fetch_snapshot("https://github.com/o/n", fetch, commit="a" * 40)
    assert asked[-1].endswith("/zip/" + "a" * 40)


def test_a_commit_without_a_title_or_an_author_is_still_listed() -> None:
    commit = {"sha": "b" * 40, "commit": {"message": "", "author": None}}

    def fetch(url: str, accept: str, limit: int) -> bytes:
        return json.dumps([commit]).encode()

    snapshot = RepoSnapshot("o", "n", "a" * 40, {})
    assert fetch_history(snapshot, fetch) == [f"{'b' * 8}  "]


def test_line_numbers_match_the_ones_on_github() -> None:
    # A form feed separates sections in some older files; it does not end a line.
    files = read_archive(zipped({"old.py": "x = 1\n\x0c\ndef total():\n    return x\n"}))
    assert search(files, "return") == [("old.py", 4, "return x")]


def test_reading_starts_at_the_function_that_holds_the_line() -> None:
    code = "import os\n\n\n@cached\ndef total(items):\n    first = 0\n    return first\n"
    files = {"shop/cart.py": code, "bad.py": "def (:\n"}
    assert window_start(files, "shop/cart.py", 7) == 4
    assert window_start(files, "bad.py", 1) == 1
    assert resolve_path(files, "cart.py") == "shop/cart.py"
    assert resolve_path(files, "missing.py") is None and resolve_path(files, "") is None


def test_a_github_token_goes_to_the_api_alone_and_not_across_redirects() -> None:
    api = github_request("https://api.github.com/repos/o/n", "a", "secret")
    assert api.get_header("Authorization") == "Bearer secret"
    # Headers in this set are the ones urllib copies onto a redirected request.
    assert "Authorization" not in api.headers
    other = github_request("https://codeload.github.com/o/n/zip/x", "a", "secret")
    assert other.get_header("Authorization") is None


def test_file_names_are_understood_however_a_model_writes_them() -> None:
    files = {"src/shop/cart.py": "", "shop/models.py": "", "setup.py": ""}
    assert resolve_path(files, "src/shop/cart.py:84-163") == "src/shop/cart.py"
    installed = "/usr/lib/python3/site-packages/shop-1.0.egg/shop/models.py"
    assert resolve_path(files, installed) == "shop/models.py"
    assert resolve_path(files, "/usr/lib/site-packages/shop/cart.py") == "src/shop/cart.py"
    # Someone else's file with a common name is not this repository's file.
    assert resolve_path(files, "/usr/lib/other/setup.py") is None


def test_an_unread_file_is_opened_at_the_function_that_fits_the_answer() -> None:
    code = (
        "def load(items):\n    return items\n\n\n"
        "def strip(items, host):\n    # leaving for another host\n    del items['password']\n"
    )
    files = {"shop/web.py": code, "empty.py": "x = 1\n"}
    assert best_start(files, "shop/web.py", "The password is deleted for another host.") == 5
    assert best_start(files, "shop/web.py", "Nothing similar.") == 1
    assert best_start(files, "empty.py", "The password.") == 1
