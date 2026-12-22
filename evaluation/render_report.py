"""Render a verification report as a self-contained HTML review page."""

import html
import json
import sys
from pathlib import Path


def main() -> None:
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    sections: list[str] = []
    for phase in ("baseline", "patched"):
        result = report[phase]
        sections.append(
            f"<section><h2>{phase.capitalize()}</h2><p>Exit code {int(result['exit_code'])}</p>"
            f"<pre>{html.escape(result['output'])}</pre></section>"
        )
    verdict = "Verified" if report["verified"] is True else "Unverified"
    page = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AetherForge repair evidence</title>
<style>
body{{margin:3rem auto;padding:0 1rem;max-width:80rem;font:1rem system-ui;color:#183348}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,28rem),1fr));gap:1rem}}
section{{border:1px solid #b4c2cc;border-radius:.5rem;padding:1rem;min-width:0}}
pre,code{{white-space:pre-wrap;overflow-wrap:anywhere}} h2{{margin-top:0}}
</style>
<h1>{html.escape(report["fixture"])} repair evidence</h1><p>Result <strong>{verdict}</strong></p>
<p>Diff SHA-256 <code>{html.escape(report["diff_sha256"])}</code></p>
<p>Runner image <code>{html.escape(report["image"])}</code></p>
<main>{"".join(sections)}</main></html>
"""
    Path(sys.argv[2]).write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
