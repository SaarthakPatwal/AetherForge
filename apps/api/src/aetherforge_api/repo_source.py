"""Read a public GitHub repository at one commit, entirely in memory.

Nothing is written to disk or executed, so a hostile archive cannot place files or run
code. Only ``github.com`` repository links are accepted.
"""

import io
import json
import re
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

MAX_ARCHIVE_BYTES = 40_000_000
MAX_FILES = 4_000
MAX_FILE_BYTES = 300_000
MAX_TEXT_BYTES = 30_000_000

_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$"
)
_TEXT_SUFFIXES = (
    ".py", ".pyi", ".md", ".rst", ".txt", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".json"
)  # fmt: skip
_SKIPPED_PARTS = {"node_modules", ".git", ".venv", "venv", "dist", "build", "__pycache__"}

# (url, Accept header, size limit) -> body
Fetch = Callable[[str, str, int], bytes]


class RepositoryError(RuntimeError):
    """The repository could not be read; the message is safe to show a person."""


@dataclass(frozen=True, slots=True)
class RepoSnapshot:
    owner: str
    name: str
    sha: str
    files: dict[str, str]

    @property
    def label(self) -> str:
        return f"{self.owner}/{self.name}"


def parse_repository_url(url: str) -> tuple[str, str]:
    match = _URL.match(url.strip())
    if match is None or match.group(2) in {".", ".."}:
        raise RepositoryError("Use a public repository link like https://github.com/owner/name.")
    return match.group(1), match.group(2)


def http_fetch(url: str, accept: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "AetherForge"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = cast(bytes, response.read(limit + 1))
    except urllib.error.HTTPError as error:
        if error.code in {403, 429}:
            raise RepositoryError("GitHub's request limit was reached. Try again later.") from None
        if error.code in {404, 409, 422}:
            raise RepositoryError(
                "The repository was not found, is private, or is empty."
            ) from None
        raise RepositoryError(f"GitHub answered with status {error.code}.") from None
    except OSError:
        raise RepositoryError("GitHub could not be reached.") from None
    if len(body) > limit:
        raise RepositoryError("The repository is too large for this version.")
    return body


def fetch_snapshot(url: str, fetch: Fetch = http_fetch) -> RepoSnapshot:
    owner, name = parse_repository_url(url)
    api = f"https://api.github.com/repos/{owner}/{name}"
    sha = fetch(f"{api}/commits/HEAD", "application/vnd.github.sha", 100).decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RepositoryError("GitHub did not return a commit for this repository.")
    archive = fetch(
        f"https://codeload.github.com/{owner}/{name}/zip/{sha}",
        "application/zip",
        MAX_ARCHIVE_BYTES,
    )
    return RepoSnapshot(owner, name, sha, read_archive(archive))


def read_archive(archive: bytes) -> dict[str, str]:
    """Return the text files of a GitHub zip, without its top folder."""
    files: dict[str, str] = {}
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            for info in bundle.infolist():
                _, _, path = info.filename.partition("/")
                if (
                    info.is_dir()
                    or not path.endswith(_TEXT_SUFFIXES)
                    or _SKIPPED_PARTS.intersection(path.split("/"))
                    or len(path) > 180
                ):
                    continue
                # Read with a cap, so a lying size header cannot exhaust memory.
                with bundle.open(info) as handle:
                    raw = handle.read(MAX_FILE_BYTES + 1)
                if len(raw) > MAX_FILE_BYTES:
                    continue
                total += len(raw)
                if len(files) >= MAX_FILES or total > MAX_TEXT_BYTES:
                    raise RepositoryError("The repository is too large for this version.")
                files[path] = raw.decode("utf-8", "replace").replace("\x00", "")
    except zipfile.BadZipFile:
        raise RepositoryError("GitHub returned an unreadable archive.") from None
    if not any(path.endswith(".py") for path in files):
        raise RepositoryError("No Python files were found; only Python is supported for now.")
    return files


def fetch_history(snapshot: RepoSnapshot, fetch: Fetch = http_fetch) -> list[str]:
    """The latest commit titles up to the snapshot."""
    body = fetch(
        f"https://api.github.com/repos/{snapshot.label}/commits?sha={snapshot.sha}&per_page=20",
        "application/vnd.github+json",
        1_000_000,
    )
    commits = cast(list[dict[str, Any]], json.loads(body))
    lines: list[str] = []
    for item in commits:
        commit = cast(dict[str, Any], item["commit"])
        title = str(commit["message"]).splitlines()[0][:120]
        lines.append(f"{str(item['sha'])[:8]} {str(commit['author']['date'])[:10]} {title}")
    return lines


def search(files: dict[str, str], text: str, *, limit: int = 25) -> list[tuple[str, int, str]]:
    """Case-insensitive literal search over Python files, source before tests."""
    needle = text.strip().lower()
    if len(needle) < 2:
        return []
    found: list[tuple[str, int, str]] = []
    for path in sorted(files, key=lambda item: (is_test(item), item)):
        if not path.endswith(".py"):
            continue
        for number, line in enumerate(files[path].splitlines(), 1):
            if needle in line.lower():
                found.append((path, number, line.strip()[:160]))
                if len(found) >= limit:
                    return found
    return found


def excerpt(
    files: dict[str, str], path: str, start: int, *, count: int = 60
) -> tuple[str, int, int]:
    """Numbered lines of one file, with the range actually shown."""
    lines = files[path].splitlines()
    first = min(max(1, start), max(1, len(lines)))
    chosen = lines[first - 1 : first - 1 + count]
    text = "\n".join(f"{number}: {line[:140]}" for number, line in enumerate(chosen, first))
    return text[:3500], first, first + max(len(chosen) - 1, 0)


def is_test(path: str) -> bool:
    parts = path.lower().split("/")
    return any(part in {"test", "tests"} for part in parts) or parts[-1].startswith("test_")


def best_places(files: dict[str, str], question: str) -> list[tuple[str, int]]:
    """Rank files by the question's words; a definition named by one counts most."""
    score: dict[str, float] = {}
    place: dict[str, tuple[int, int]] = {}
    for word in keywords(question):
        defines = re.compile(rf"(def|class) +\w*{re.escape(word)}", re.IGNORECASE)
        hits = search(files, word, limit=60)
        # A word found in few files says more about where to look than a common one.
        spread = max(1, len({path for path, _, _ in hits}))
        for path, number, line in hits:
            defined = bool(defines.match(line.removeprefix("async ")))
            weight = 1 if is_test(path) else 3
            weight += 5 if word.lower() in path.lower() else 0
            weight += 20 if defined and not is_test(path) else 0
            score[path] = score.get(path, 0) + weight / spread
            if path not in place or weight > place[path][0]:
                place[path] = (weight, number)
    ranked = sorted(score, key=lambda item: (-score[item], item))
    return [(path, place[path][1]) for path in ranked]


_STOP = set(
    "the and for with when does why how what this that from into not are was has have "
    "can will should after before code error fails failing issue bug file function".split()
)


def keywords(question: str) -> list[str]:
    """Words worth searching for, the most code-like first."""
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", question)
    unique = list(dict.fromkeys(word for word in words if word.lower() not in _STOP))
    return sorted(unique, key=lambda word: ("_" not in word and word.islower(), -len(word)))[:8]
