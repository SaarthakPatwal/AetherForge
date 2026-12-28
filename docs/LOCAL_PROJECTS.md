# Repairing your own local Python projects

You register one failing test file and the one source file that may be changed. Agents propose a patch, the sandbox runs your tests before and after it, and you review the diff. **Your project is never modified**; apply the diff yourself if you want it.

## Setup

1. Add to your local `.env`:

   ```text
   AETHERFORGE_LOCAL_CASES=local_cases.json
   ```

2. With Docker running, register a case (PowerShell, from the repository folder):

   ```powershell
   $env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
   uv run python -m aetherforge_api.local_projects add --project C:/code/shop --file shop/cart.py --tests tests/test_cart.py --objective "Fix the cart total when a discount applies."
   ```

   `add` runs the tests once and refuses the case unless they fail.

3. Restart the API and worker, then pick the case marked **(your project)** in the dashboard. A model must be configured; rule-based agents cannot write a new fix.

`list` shows registered cases and `remove <id>` forgets one.

## What a project needs

- The file to repair is Python, at most 8,000 characters.
- Tests run with `unittest` (default) from the project folder, with the project folder and `src/` importable.
- The test run has **no network** and cannot write files.
- Third-party dependencies, or pytest, need a local image you build yourself, then `--image` and `--runner pytest`:

  ```dockerfile
  FROM python:3.14-slim
  RUN pip install --no-cache-dir pytest
  ```

  ```powershell
  docker build -t shop-tests .
  ```

## What leaves your computer

With Ollama, nothing. With a hosted model, the source file and failing test output are sent only when `AETHERFORGE_ALLOW_SOURCE_EGRESS=true`.

## Safety and limits

- The sandbox gets a copy without hidden files, virtual environments, symbolic links, and common key or credential files. Other secrets in your project **are** copied into the local container, so keep them out of the project folder.
- A patch may use what the file already used, but cannot add new risky imports or built-ins, and cannot change public function signatures.
- A container is not a strong boundary against hostile code. Register only projects you trust.
- Local cases are unavailable in accounts mode and on the hosted deployment.
