"""Exercise the isolated public demo image over HTTP without application secrets."""

import json
import subprocess
import time
import urllib.error
import urllib.request
from uuid import uuid4

IMAGE = "aetherforge-demo:local"


def get(url: str) -> tuple[int, bytes]:
    """Return a bounded HTTP response, including expected error statuses."""
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status, response.read(32_768)
    except urllib.error.HTTPError as error:
        return error.code, error.read(32_768)


def main() -> None:
    name = f"aetherforge-demo-smoke-{uuid4().hex[:10]}"
    subprocess.run(
        ["docker", "run", "--rm", "-d", "--name", name, "-p", "127.0.0.1::10000", IMAGE],
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        binding = subprocess.check_output(["docker", "port", name, "10000/tcp"], text=True).strip()
        port = int(binding.rsplit(":", maxsplit=1)[-1])
        base = f"http://127.0.0.1:{port}"
        for _ in range(30):
            try:
                if get(base + "/health") == (200, b'{"status":"ok"}'):
                    break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Public demo container did not become healthy.")

        cases_status, cases_body = get(base + "/api/v1/risk-demo/cases")
        report_status, report_body = get(
            base + "/api/v1/risk-demo/cases/synthetic-incident-001/report"
        )
        page_status, page_body = get(base + "/risk-demo/")
        repair_status, _ = get(base + "/api/v1/runs")
        cases = json.loads(cases_body)
        report = json.loads(report_body)
        if (
            cases_status != 200
            or len(cases) != 3
            or report_status != 200
            or report["report"]["status"] != "awaiting_review"
            or page_status != 200
            or b"Synthetic risk investigation" not in page_body
            or repair_status != 404
        ):
            raise RuntimeError("Public demo HTTP contract did not match the isolated profile.")
        print("Public demo image smoke passed: two cases, report, page, no repair route.")
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)


if __name__ == "__main__":
    main()
