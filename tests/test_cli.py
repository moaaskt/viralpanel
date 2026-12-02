from __future__ import annotations

import pytest

from viralpanel.cli import build_parser, main


def test_cli_build_parser_supports_run_pipeline_stop_after_production():
    parser = build_parser()
    args = parser.parse_args(["run-pipeline", "--stop-after", "production"])
    assert args.command == "run-pipeline"
    assert args.stop_after == "production"


def test_cli_run_pipeline_defaults_stop_after_none():
    parser = build_parser()
    args = parser.parse_args(["run-pipeline"])
    assert args.command == "run-pipeline"
    assert args.stop_after is None


def test_cli_run_pipeline_rejects_invalid_stop_after_stage():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["run-pipeline", "--stop-after", "invalid-stage"])


def test_cli_run_pipeline_invokes_trigger_daily_pipeline_with_stop_after(monkeypatch):
    captured: dict = {}

    def fake_trigger(**kwargs):
        captured.update(kwargs)
        return {"status": "success", "run_id": "run-cli-001", "published_count": 0}

    monkeypatch.setattr("viralpanel.tasks.trigger_daily_pipeline", fake_trigger)

    exit_code = main(["run-pipeline", "--stop-after", "production", "--run-date", "2026-12-02"])
    assert exit_code == 0
    assert captured == {"stop_after": "production", "run_date": "2026-12-02"}


def test_cli_run_pipeline_returns_nonzero_when_pipeline_status_not_success(monkeypatch):
    monkeypatch.setattr(
        "viralpanel.tasks.trigger_daily_pipeline",
        lambda **kwargs: {"status": "failed", "run_id": "run-cli-fail"},
    )
    exit_code = main(["run-pipeline", "--stop-after", "production"])
    assert exit_code == 1
