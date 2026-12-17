"""Command-line entry point for seeding the trusted local demo allowlist."""

from aetherforge_api.database import SessionLocal
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import settings


def main() -> int:
    """Synchronize repository rows from the administrator-owned environment allowlist."""
    if not settings.allowed_github_repositories:
        print("No repositories configured in AETHERFORGE_ALLOWED_GITHUB_REPOSITORIES.")
        return 2

    with SessionLocal.begin() as session:
        count = seed_demo_repositories(
            session,
            owner_subject=settings.demo_owner_subject,
            repositories=settings.allowed_github_repositories,
        )

    print(f"Synchronized {count} allowlisted repositories for the local demo owner.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
