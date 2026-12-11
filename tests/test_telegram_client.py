import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from viralpanel.config import Settings
from viralpanel.telegram.client import MockTelegramClient, TelegramClient
from viralpanel.telegram.notifier import TelegramNotifier


class _FakeCompletedProcess:
    """CompletedProcess mínimo para mockar subprocess.run nos testes de transporte."""

    def __init__(self, stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def _curl_ok_response(payload: dict) -> _FakeCompletedProcess:
    body = json.dumps(payload).encode("utf-8") + b"\n200"
    return _FakeCompletedProcess(stdout=body)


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

    def fake_run(argv, input=None, capture_output=None, timeout=None):
        captured["argv"] = argv
        captured["input"] = input
        captured["timeout"] = timeout
        return _curl_ok_response({"ok": True, "result": sample_updates})

    monkeypatch.setattr("viralpanel.telegram.client.subprocess.run", fake_run)
    client = TelegramClient(bot_token="12345:SECRET_BOT_TOKEN", default_chat_id="12345", timeout=20)

    updates = client.get_updates(offset=900, timeout=25)
    assert updates == sample_updates
    argv = captured["argv"]
    assert argv[0] == "curl"
    assert argv[argv.index("-X") + 1] == "POST"
    assert argv[argv.index("--max-time") + 1] == "30"
    assert argv[argv.index("-X") + 2].endswith("/bot12345:SECRET_BOT_TOKEN/getUpdates")
    assert json.loads(captured["input"].decode("utf-8")) == {
        "offset": 900,
        "timeout": 25,
        "allowed_updates": ["callback_query"],
    }
    assert captured["timeout"] == 40  # http_timeout (30) + 10 de margem do subprocess


def test_telegram_client_send_message_uses_curl_with_json_payload(monkeypatch):
    captured: dict = {}

    def fake_run(argv, input=None, capture_output=None, timeout=None):
        captured["argv"] = argv
        captured["input"] = input
        return _curl_ok_response({"ok": True, "result": {"message_id": 7}})

    monkeypatch.setattr("viralpanel.telegram.client.subprocess.run", fake_run)
    client = TelegramClient(bot_token="tok-1", default_chat_id="12345", timeout=15)

    result = client.send_message("olá <b>mundo</b>", reply_markup={"inline_keyboard": []})
    assert result == {"ok": True, "result": {"message_id": 7}}
    argv = captured["argv"]
    assert argv[0] == "curl"
    assert argv[argv.index("-X") + 2].endswith("/bottok-1/sendMessage")
    assert "Content-Type: application/json" in argv
    assert argv[argv.index("--max-time") + 1] == "15"
    assert json.loads(captured["input"].decode("utf-8")) == {
        "chat_id": "12345",
        "text": "olá <b>mundo</b>",
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": []},
    }


def test_telegram_client_send_video_uses_curl_multipart(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"FAKEMP4")
    captured: dict = {}

    def fake_run(argv, input=None, capture_output=None, timeout=None):
        captured["argv"] = argv
        return _curl_ok_response({"ok": True, "result": {"message_id": 8}})

    monkeypatch.setattr("viralpanel.telegram.client.subprocess.run", fake_run)
    client = TelegramClient(bot_token="tok-1", default_chat_id="12345", timeout=15)

    result = client.send_video(video, caption="legenda")
    assert result == {"ok": True, "result": {"message_id": 8}}
    argv = captured["argv"]
    assert argv[0] == "curl"
    assert argv[argv.index("-X") + 2].endswith("/bottok-1/sendVideo")
    assert f"chat_id=12345" in argv
    assert "caption=legenda" in argv
    assert "parse_mode=HTML" in argv
    assert f"video=@{video};type=video/mp4" in argv


def test_telegram_client_real_curl_transport_against_local_server(monkeypatch):
    """Prova o caminho real do client (curl via subprocess) contra um servidor
    HTTP local — sem tocar na API do Telegram nem em token real."""
    received: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length)
            received.append(
                {
                    "path": self.path,
                    "body": body,
                    "content_type": self.headers.get("Content-Type"),
                }
            )
            payload = json.dumps(
                {"ok": True, "result": {"message_id": 42, "text": "olá"}}
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setattr(
            TelegramClient,
            "API_BASE",
            f"http://127.0.0.1:{port}/bot{{token}}/{{method}}",
        )
        client = TelegramClient(bot_token="test-token-123", default_chat_id="12345", timeout=10)
        result = client.send_message("olá")
    finally:
        server.shutdown()
        server.server_close()

    assert result == {"ok": True, "result": {"message_id": 42, "text": "olá"}}
    assert len(received) == 1
    assert received[0]["path"] == "/bottest-token-123/sendMessage"
    assert received[0]["content_type"] == "application/json"
    assert json.loads(received[0]["body"]) == {
        "chat_id": "12345",
        "text": "olá",
        "parse_mode": "HTML",
    }


def test_telegram_client_raises_clear_error_without_curl(monkeypatch):
    monkeypatch.setattr(
        "viralpanel.telegram.client.shutil.which", lambda name: None
    )
    client = TelegramClient(bot_token="test-token", default_chat_id="12345")
    with pytest.raises(RuntimeError, match="curl não encontrado"):
        client.send_message("oi")


def test_telegram_client_redacts_bot_token_on_http_and_network_errors(monkeypatch):
    secret_token = "99999:SUPER_SECRET_TG_TOKEN"

    # 1) HTTP 401 com o token na descrição: erro traz o status, nunca o token.
    def http_401_run(argv, input=None, capture_output=None, timeout=None):
        body = json.dumps(
            {"ok": False, "description": f"Unauthorized for {secret_token}"}
        ).encode("utf-8")
        return _FakeCompletedProcess(stdout=body + b"\n401")

    monkeypatch.setattr("viralpanel.telegram.client.subprocess.run", http_401_run)
    client = TelegramClient(bot_token=secret_token, default_chat_id="12345")

    with pytest.raises(RuntimeError) as exc_info:
        client.get_updates(offset=1, timeout=5)
    assert secret_token not in str(exc_info.value)
    assert "401" in str(exc_info.value)

    # 2) Falha de rede do curl (exit 7) com o token no stderr: também redigido.
    def network_fail_run(argv, input=None, capture_output=None, timeout=None):
        return _FakeCompletedProcess(
            stdout=b"",
            stderr=f"curl: (7) Failed to connect using {secret_token}".encode("utf-8"),
            returncode=7,
        )

    monkeypatch.setattr("viralpanel.telegram.client.subprocess.run", network_fail_run)
    with pytest.raises(RuntimeError) as exc_info:
        client.send_message("oi")
    assert secret_token not in str(exc_info.value)
    assert "curl exit 7" in str(exc_info.value)


