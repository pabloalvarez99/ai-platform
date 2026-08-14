"""Configuration defaults, upstream validation, and the no-URLs-in-the-repo rule."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from gateway.settings import UPSTREAM_FIELDS, Settings

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_every_optional_capability_is_off_by_default() -> None:
    settings = Settings()

    assert settings.configured_upstreams() == ()
    assert all(getattr(settings, field) == "" for field in UPSTREAM_FIELDS)
    assert settings.gateway_redis_url == ""
    assert settings.gateway_otel is False


@pytest.mark.parametrize("field", UPSTREAM_FIELDS)
def test_a_blank_upstream_stays_unconfigured_rather_than_failing(field: str) -> None:
    settings = Settings(**{field: "   "})

    assert getattr(settings, field) == ""
    assert settings.configured_upstreams() == ()


@pytest.mark.parametrize("field", UPSTREAM_FIELDS)
def test_a_schemeless_upstream_is_rejected_at_configuration_time(field: str) -> None:
    # Without this it passes configuration and surfaces as a confusing 502 per request.
    with pytest.raises(ValidationError, match="http://"):
        Settings(**{field: "127.0.0.1:8000"})


def test_a_configured_upstream_is_normalised_and_reported() -> None:
    settings = Settings(production_rag_url="http://127.0.0.1:8000/")

    assert settings.production_rag_url == "http://127.0.0.1:8000"
    assert settings.configured_upstreams() == ("production_rag_url",)


@pytest.mark.parametrize(
    "value",
    ["http://", "https://", "http://:8000", "https:///path", "ftp://example.com"],
)
def test_upstream_urls_without_a_usable_hostname_are_rejected(value: str) -> None:
    with pytest.raises(ValidationError, match="http://"):
        Settings(production_rag_url=value)


def test_the_example_environment_ships_no_values() -> None:
    lines = (REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    entries = [line for line in lines if line.strip() and not line.startswith("#")]

    assert entries, "the example environment should still list the variables"
    for entry in entries:
        name, _, value = entry.partition("=")
        assert value == "", f"{name} must ship empty; see docs/adr/0003-optional-upstreams.md"
    for field in UPSTREAM_FIELDS:
        assert f"{field.upper()}=" in lines


def test_no_committed_file_hardcodes_an_upstream_url() -> None:
    """A URL committed 'just for convenience' is how a demo starts claiming four systems."""

    # Loopback in docs and scripts is fine and documented; a routable host is not.
    routable = re.compile(r"https?://(?!127\.0\.0\.1|localhost|0\.0\.0\.0)[\w.-]+", re.IGNORECASE)
    allowed = re.compile(
        r"https?://("
        r"pax-ai-gateway\.vercel\.app|github\.com|img\.shields\.io|www\.python\.org|"
        r"keepachangelog\.com|semver\.org|opensource\.org|openapi\.vercel\.sh|"
        r"vercel\.com|opentelemetry\.io|fastapi\.tiangolo\.com|redis\.io"
        r")(?=[:/?#]|$)",
        re.IGNORECASE,
    )
    watched = (".env.example", "vercel.json", "docker-compose.yml", "fly.toml", "Dockerfile")

    offenders: list[str] = []
    for name in watched:
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        offenders += [
            f"{name}: {match.group(0)}"
            for match in routable.finditer(text)
            if not allowed.match(match.group(0))
        ]

    assert offenders == [], f"deployment files must not hardcode upstreams: {offenders}"
