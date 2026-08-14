# Contributing

1. Use Python 3.12 or newer and create a virtual environment.
2. Install with `python -m pip install -e ".[dev]"`.
3. Run `ruff check .`, `mypy src/gateway`, and `pytest -q`.
4. Keep the default path offline: no upstream service or provider key may be required by tests.
5. Use conventional commits and never commit `.env` files or real credentials.
