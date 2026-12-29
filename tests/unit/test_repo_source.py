"""The repository reader accepts only GitHub links and keeps everything in memory."""

import io
import zipfile

import pytest
from aetherforge_api.repo_source import (
    RepositoryError,
    fetch_snapshot,
    keywords,
    parse_repository_url,
    read_archive,
    search,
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
    assert asked[-1].endswith("/zip/" + "a" * 40)
