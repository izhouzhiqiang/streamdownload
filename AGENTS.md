# Repository Guidelines

## Project Structure & Module Organization

This is a Python package using a `src` layout:

- `src/streamdownload/`: package code, CLI entry point, HTTP client, models, errors, and downloader orchestration.
- `src/streamdownload/providers/`: platform-specific providers such as `bilibili.py` and `xiaohongshu.py`.
- `tests/`: `unittest` test modules, with provider tests separated by platform.
- `README.md`: user-facing installation, API, CLI, scope, and reference documentation.

Keep platform-specific parsing and URL handling inside its provider; keep shared download behavior in `core.py`.

## Build, Test, and Development Commands

The project requires Python 3.11 or newer and has no runtime dependencies beyond the standard library.

```bash
python3 -m pip install -e .              # Install locally in editable mode
PYTHONPATH=src python3 -m unittest discover -s tests -v  # Run all tests
PYTHONPATH=src python3 -m streamdownload URL --info      # Inspect media metadata
PYTHONPATH=src python3 -m streamdownload URL --output-dir ./downloads
python3 -m compileall -q src tests       # Check Python compilation
```

Use a virtual environment for installation when the system Python is externally managed.

## Coding Style & Naming Conventions

Use 4-space indentation, type hints for public interfaces, and standard-library solutions where practical. Use `snake_case` for functions, methods, and variables; `PascalCase` for classes; and descriptive provider names matching the platform (`XiaohongshuProvider`). Keep imports explicit and avoid unrelated refactors. No formatter or linter is currently configured; keep code readable and compatible with Python 3.11+.

## Testing Guidelines

Tests use Python’s built-in `unittest` framework. Name files `test_<area>.py` and methods `test_<behavior>`. Add provider tests for URL recognition, metadata/stream extraction, error cases, and default registration. Run the full suite before submitting changes. For network-sensitive work, distinguish deterministic fixture tests from real-environment verification and never commit downloaded media or credentials.

## Commit & Pull Request Guidelines

Use concise, imperative commit subjects, for example: `Add Xiaohongshu provider`. Keep commits focused. Pull requests should describe the behavior change, list verification commands and results, update `README.md` when the public API or supported platforms change, and mention any live-network limitations. Include a test or fixture for each new behavior; screenshots are not normally needed for this library.

## Security & Configuration Tips

Never commit cookies, access tokens, downloaded videos, or private URLs. Pass platform cookies through runtime configuration such as `UrllibHttpClient(headers={"Cookie": "..."})`. Do not bypass platform login, membership, CAPTCHA, regional restrictions, or copyright controls.
