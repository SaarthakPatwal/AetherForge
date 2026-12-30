#!/bin/sh
# Runs inside the container: create or update the tables, then add the trusted records.
set -eu
.venv/bin/alembic upgrade head
.venv/bin/python -m aetherforge_api.seed_repositories
.venv/bin/python -m aetherforge_api.seed_agents
