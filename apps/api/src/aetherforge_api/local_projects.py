"""Register, list, and remove repair cases for your own local Python projects.

Example::

    python -m aetherforge_api.local_projects add --project C:/code/shop \\
        --file shop/cart.py --tests tests/test_cart.py \\
        --objective "Fix the cart total when a discount applies."

``add`` runs the tests once in the sandbox and refuses a case whose tests do not fail.
"""

import argparse
import re
from pathlib import Path

from aetherforge_core.repair.cases import RepairCase, read_source, source_hash
from aetherforge_core.repair.local import (
    RUNNERS,
    case_id_for,
    load_local_cases,
    save_local_cases,
    validate_local_case,
)
from aetherforge_core.repair.sandbox import SandboxError, check_baseline

from aetherforge_api.catalog import ROOT, local_catalog
from aetherforge_api.repository_inspection import (
    RepositoryFile,
    RepositoryReadError,
    RepositorySnapshot,
)
from aetherforge_api.settings import settings


class LocalProjectReader:
    """Read only the one file a local case may change."""

    def __init__(self, case: RepairCase) -> None:
        self._case = case

    def inspect(
        self,
        *,
        provider_repo_id: str,
        ref: str,
        objective: str,
        required_path: str | None = None,
    ) -> RepositorySnapshot:
        del provider_repo_id, objective, required_path
        try:
            validate_local_case(self._case)
            content = read_source(self._case.root(ROOT), self._case.target)
        except OSError, ValueError:
            raise RepositoryReadError("The local project file could not be read.") from None
        digest = source_hash(content)
        files = (RepositoryFile(self._case.target, digest, digest, content),)
        name = self._case.root(ROOT).name
        return RepositorySnapshot(name, digest, ref, 1, files)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="register a failing test as a repair case")
    add.add_argument("--project", type=Path, required=True)
    add.add_argument("--file", required=True, help="the file that may be changed")
    add.add_argument("--tests", required=True, help="the test file that now fails")
    add.add_argument("--objective", required=True)
    add.add_argument("--runner", choices=RUNNERS, default="unittest")
    add.add_argument("--image", help="local Docker image holding the project's dependencies")
    commands.add_parser("list", help="show registered cases")
    remove = commands.add_parser("remove", help="forget a case")
    remove.add_argument("case_id")
    args = parser.parse_args()

    catalog = local_catalog(settings.local_cases_file)
    if catalog is None:
        parser.error("Set AETHERFORGE_LOCAL_CASES=local_cases.json in your .env file first.")
    cases = load_local_cases(catalog)
    if args.command == "list":
        for case in cases:
            print(f"{case.id}: {case.target} in {case.project}")
        return 0
    if args.command == "remove":
        kept = tuple(case for case in cases if case.id != args.case_id)
        if len(kept) == len(cases):
            parser.error("No case has that ID.")
        save_local_cases(catalog, kept)
        print(f"Removed {args.case_id}.")
        return 0

    project = args.project.resolve()
    words = dict.fromkeys(re.findall(r"[a-z]{4,}", args.objective.lower()))
    case = RepairCase(
        id=case_id_for(project, args.file),
        title=args.objective.strip()[:120],
        objective=args.objective.strip(),
        target=Path(args.file).as_posix(),
        checks=Path(args.tests).as_posix(),
        expected_tests=0,
        keywords=tuple(words)[:8],
        project=str(project),
        runner=args.runner,
        image=args.image,
    )
    try:
        validate_local_case(case)
        check_baseline(case)
    except (OSError, ValueError, SandboxError) as error:
        parser.error(str(error))
    save_local_cases(catalog, (*(item for item in cases if item.id != case.id), case))
    print(f"Added {case.id}. Its tests fail now; submit it from the dashboard to repair it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
