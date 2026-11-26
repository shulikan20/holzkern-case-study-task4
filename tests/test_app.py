"""Smoke test of the reviewer UI: the clicks of the demo must not raise (LLM off, no API call)."""
from streamlit.testing.v1 import AppTest

from src.pipeline import ROOT


def app():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()


def test_sample_data_flow_reaches_review():
    at = app()
    click(at, "Use sample data")
    assert not at.exception
    at.toggle[0].set_value(False).run()               # rule-based insights, no API call
    click(at, "Run analysis")
    assert not at.exception
    assert any("Review insights" in h.value for h in at.subheader)


def test_broken_sample_stops_with_message():
    at = app()
    click(at, "Use broken sample")
    at.toggle[0].set_value(False).run()
    click(at, "Run analysis")
    assert not at.exception
    assert any("blocking issue" in e.value for e in at.error)


def test_clear_results_keeps_data_and_allows_rerun():
    at = app()
    click(at, "Use sample data")
    at.toggle[0].set_value(False).run()
    click(at, "Run analysis")
    click(at, "Clear results")
    assert not at.exception
    assert not any("Review insights" in h.value for h in at.subheader)
    assert any("Sample data" in s.value for s in at.success)   # data choice kept
    click(at, "Run analysis")
    assert any("Review insights" in h.value for h in at.subheader)
