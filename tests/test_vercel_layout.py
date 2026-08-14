"""Vercel deployment layout tests.

These guard the two files Vercel actually reads. A rename or a stray edit that breaks
either one only shows up as a failed production build, which is a slow way to learn.
"""

import importlib.util
import json
from pathlib import Path

from fastapi import FastAPI

_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_root_entrypoint_exports_the_gateway_app() -> None:
    # Loaded by path, not imported: the repo root is not on sys.path under pytest,
    # and Vercel reads main.py from that same root.
    spec = importlib.util.spec_from_file_location("vercel_entrypoint", _REPO_ROOT / "main.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert isinstance(module.app, FastAPI)


def test_vercel_json_builds_the_root_entrypoint_with_the_python_runtime() -> None:
    config = json.loads((_REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
    builds = config["builds"]

    assert [build["use"] for build in builds] == ["@vercel/python"]
    assert [build["src"] for build in builds] == ["main.py"]
