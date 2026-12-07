import io
import json
import urllib.error

import pytest

from viralpanel.config import Settings
from viralpanel.telegram.client import MockTelegramClient, TelegramClient
from viralpanel.telegram.notifier import TelegramNotifier


class _DummyHTTPResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_telegram_client_requires_token(monkeypatch):
    monkeypatch.setattr(
        "viralpanel.telegram.client.get_settings",
        lambda: Settings(telegram_bot_token=None, _env_file=None),
    )
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN ausente"):
        TelegramClient(bot_token=None)


def test_telegram_notifier_formats_pipeline_events():
    mock_client = MockTelegramClient(default_chat_id="chat-99")
    notifier = TelegramNotifier(client=mock_client)

    notifier.notify_pipeline_started("run-1", "2026-11-05")
    notifier.notify_stage_completed("run-1", "discovery", {"collected": 30, "selected_score": 142.5})
    notifier.notify_error("run-1", "scripting", "Timeout na API")
    notifier.notify_pipeline_success(
        "run-1",
        {
            "selected_video_url": "https://tiktok.com/@a/video/1",
            "selected_video_score": 142.5,
            "approval_status": "approved",
        },
    )

    assert len(mock_client.messages) == 4
    assert "Pipeline Iniciado" in mock_client.messages[0]["text"]
    assert "DISCOVERY" in mock_client.messages[1]["text"]
    assert "Timeout na API" in mock_client.messages[2]["text"]
    assert "Pipeline Finalizado" in mock_client.messages[3]["text"]


def test_telegram_client_get_updates_passes_offset_and_allowed_updates(monkeypatch):
    captured: dict = {}
    sample_updates = [
        {
            "update_id": 901,
            "callback_query": {
                "id": "cb-901",
                "data": "approve_platform:tiktok:run-1",
                "message": {"chat": {"id": 12345}},
            },
        }
    ]

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["payload"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _DummyHTTPResponse({"ok": True, "result": sample_updates})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = TelegramClient(bot_token="12345:SECRET_BOT_TOKEN", default_chat_id="12345", timeout=20)

    updates = client.get_updates(offset=900, timeout=25)
    assert updates == sample_updates
    assert captured["url"].endswith("/bot12345:SECRET_BOT_TOKEN/getUpdates")
    assert captured["method"] == "POST"
    assert captured["payload"] == {
        "offset": 900,
        "timeout": 25,
        "allowed_updates": ["callback_query"],
    }
    assert captured["timeout"] == 30


def test_telegram_client_redacts_bot_token_on_http_and_network_errors(monkeypatch):
    secret_token = "99999:SUPER_SECRET_TG_TOKEN"

    def failing_http_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            url=req.full_url,
            code=401,
            msg=f"Unauthorized for {secret_token}",
            hdrs=None,
            fp=io.BytesIO(b""),
        )

    monkeypatch.setattr("urllib.request.urlopen", failing_http_urlopen)
    client = TelegramClient(bot_token=secret_token, default_chat_id="12345")

    with pytest.raises(RuntimeError) as exc_info:
        client.get_updates(offset=1, timeout=5)

    assert secret_token not in str(exc_info.value)
    assert "401" in str(exc_info.value)


