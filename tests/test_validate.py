"""Every planted error in data/broken/ must be caught; clean data has no warnings."""
from pathlib import Path

from src.load import load_all
from src.main import main
from src.validate import validate

DATA = Path(__file__).resolve().parent.parent / "data"


def messages(level, issues):
    return " | ".join(i["message"] for i in issues if i["level"] == level)


def test_clean_data_has_only_the_expected_info():
    issues = validate(load_all(DATA), "2026-W47", 0.05)
    assert [i["level"] for i in issues] == ["info"]
    assert "over-attribute" in issues[0]["message"]


def test_broken_data_every_error_is_caught():
    issues = validate(load_all(DATA / "broken"), "2026-W47", 0.05)
    assert "meta: required column(s) missing: conversion_value" in messages("blocking", issues)
    warnings = messages("warning", issues)
    assert "attribution: no rows on 2026-11-19" in warnings
    assert "1 duplicate order_id" in warnings
    assert "ad_id 120008 has no creative metadata" in warnings


def test_run_stops_on_schema_error(tmp_path, capsys):
    code = main(["--data-dir", str(DATA / "broken"), "--out-dir", str(tmp_path), "--no-llm"])
    assert code == 2
    assert "Stopped" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())               # no report written
