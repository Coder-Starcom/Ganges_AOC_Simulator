from __future__ import annotations

from api.app import DEFAULT_CORS_ORIGINS, cors_origins


def test_defaults_are_local_development_origins(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert cors_origins() == list(DEFAULT_CORS_ORIGINS)


def test_configured_origins_are_split_and_normalised(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://ganges-airport-web.onrender.com/ , ganges-airport-api.onrender.com",
    )
    assert cors_origins() == [
        "https://ganges-airport-web.onrender.com",
        "https://ganges-airport-api.onrender.com",
    ]


def test_blank_entries_are_ignored(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " http://localhost:5173 , ,")
    assert cors_origins() == ["http://localhost:5173"]


def test_empty_variable_falls_back_to_defaults(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "   ")
    assert cors_origins() == list(DEFAULT_CORS_ORIGINS)
