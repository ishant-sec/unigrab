# Contributing to UniGrab

Thanks for wanting to contribute to **UniGrab**!

## Development Setup

```bash
git clone https://github.com/ishant-sec/unigrab.git
cd unigrab
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Running Tests & Checks

```bash
node --check web/script.js
python3 -m unittest discover -s tests -v
```

## Pull Request Guidelines

1. Keep the local engine **localhost-only by default** (`127.0.0.1:8000`) and preserve SSRF/path-traversal/CSRF protections in `unigrab/security.py`.
2. Avoid adding heavy external frameworks unless strictly necessary.
3. Add or update unit tests in `tests/` for any new backend behavior.
4. Keep `README.md` honest: only list features that actually work in the codebase.

## Reporting Bugs & Suggesting Features

Use the GitHub Issue templates in `.github/ISSUE_TEMPLATE/` when opening an issue.
