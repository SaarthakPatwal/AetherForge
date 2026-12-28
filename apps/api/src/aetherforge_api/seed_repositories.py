"""Command-line entry point for seeding the trusted local demo allowlist."""

from aetherforge_api.database import SessionLocal
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import settings


def main() -> int:
    """Synchronize repository rows from the administrator-owned environment allowlist."""
    with SessionLocal.begin() as session:
        count = seed_demo_repositories(
            session,
            owner_subject=settings.demo_owner_subject,
            repositories=settings.allowed_github_repositories,
        )

    print(f"Synchronized the bundled cases and {count} allowlisted GitHub repositories.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
