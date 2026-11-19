"""Who may ask, and that the module is alive."""

from __future__ import annotations


def test_health_reports_m21(bare):
    assert bare.get("/health").json() == {"status": "ok", "module": "M21"}


def test_status_names_the_module(bare):
    assert bare.get("/status").json() == {"module": "M21", "name": "Jobs"}
