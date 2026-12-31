# Contributing to Planline

Thanks for taking an interest in Planline. It is a local-first floor-plan digitisation workbench. Contributions should improve a real drawing workflow while preserving measurement provenance and human review.

## Before opening an issue

Search the existing issues first. For a bug report, include the Planline version, Windows version, steps to reproduce, expected behaviour and actual behaviour. Include a short error message where possible.

**Do not attach client floorplans, private architectural drawings, addresses, names, access codes or other confidential project data.** A redacted synthetic example or a small generated reproduction is usually enough. Remove personal paths, tokens and credentials from logs before posting them.

## Development setup

Use Python 3.11, 3.12 or 3.13 from the repository root:

```bash
python -m pip install -r requirements-web.txt
python -m uvicorn planline.api:app --host 127.0.0.1 --port 8000
```

Run the Python tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_*.py
```

Run the browser suite:

```bash
python -m pip install -r requirements-e2e.txt
python -m playwright install chromium
python -m pytest -q tests/e2e
```

The static GitHub Pages preview is illustrative only. Its uploads, OCR, model inference, project persistence and export operations are disabled; use a local application for functional testing.

## Pull requests

A good pull request should:

1. Explain the user-visible problem and the proposed change.
2. Include a focused regression test for a bug fix.
3. Update documentation when a workflow, API contract or user-facing limitation changes.
4. State which tests were run and list any checks not run.
5. Preserve local-first processing and avoid sending drawing contents to third-party services.
6. Keep unverified dimensions and generated geometry clearly identified as drafts.

Do not mark a measurement or geometry result as verified merely because a model produced it. Review logic should preserve source references, units, uncertainty and the user's explicit confirmation.

## AI-assisted review

Some pull requests may receive an optional NVIDIA NIM advisory comment when a maintainer applies the `ai-review` label. The textual pull-request diff is sent to NVIDIA for review. Treat the result as untrusted suggestions, not an approval or a test result. CI and human review remain authoritative.

## Security issues

Do not publish exploitable security details, credentials or private drawings in a public issue. Use GitHub's private vulnerability reporting feature when it is enabled for this repository; otherwise contact the repository maintainers privately before sharing a reproduction.

## Licensing

A root project licence has not yet been declared. Until the repository owner publishes one, do not assume that public visibility grants permission to redistribute or commercially reuse Planline. Please discuss licensing with the maintainers before contributing code intended for redistribution.
