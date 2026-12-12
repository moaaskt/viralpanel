import io
import json
import socket
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from viralpanel.config import Settings
from viralpanel.models import Script
from viralpanel.publishing import FacebookPublisher
from viralpanel.publishing.auth import PlatformCredentials
from viralpanel.publishing.metadata import MetadataGenerator


def _create_mock_response(json_payload: bytes | dict):
    raw = (
        json.dumps(json_payload).encode("utf-8")
        if isinstance(json_payload, dict)
        else json_payload
    )
    mock = MagicMock()
    mock.__enter__.return_value = mock
    mock.read.return_value = raw
    return mock


def _http_error(url: str, code: int, reason: str, body: str = "") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg=reason,
        hdrs=None,
        fp=io.BytesIO(body.encode("utf-8")),
    )


def _headers_lower(req) -> dict[str, str]:
    return {k.lower(): v for k, v in req.header_items()}


def test_platform_credentials_and_metadata_for_facebook(monkeypatch):
    settings_fb = Settings(
        facebook_page_id="page_zunto_123",
        facebook_page_access_token="fb_secret_page_tok",
        _env_file=None,
    )
    monkeypatch.setattr("viralpanel.publishing.auth.get_settings", lambda: settings_fb)

    creds = PlatformCredentials.from_settings()
    assert creds.is_platform_configured("facebook") is True
    assert creds.is_platform_configured("fb") is True
    assert creds.is_platform_configured("facebook_pages") is True
    assert creds.get_configured_platforms() == ["facebook"]

    assert not PlatformCredentials(facebook_page_id="123").is_platform_configured("facebook")
    assert not PlatformCredentials(facebook_page_access_token="tok").is_platform_configured(
        "facebook"
    )

    gen = MetadataGenerator()
    script = Script(
        hook="Constância vence motivação passageira.",
        script_text="Constância vence motivação passageira. Faça o básico bem feito todos os dias.",
    )
    meta_fb = gen.generate(script, "fb")
    assert meta_fb.platform == "facebook"
    assert "Constância vence" in meta_fb.title
    assert "reels" in meta_fb.hashtags
    assert "motivacao" in meta_fb.hashtags
    assert "desenvolvimentopessoal" in meta_fb.hashtags
    assert "#desenvolvimentopessoal" in meta_fb.formatted_caption

    meta_alias = gen.generate(script, "facebook_pages")
    assert meta_alias.platform == "facebook"


def test_facebook_publisher_start_upload_finish_with_permalink(tmp_path):
    dummy_video = tmp_path / "fb_reel.mp4"
    video_bytes = b"FACEBOOK_REEL_MP4_BINARY_PAYLOAD"
    dummy_video.write_bytes(video_bytes)
    meta = MetadataGenerator().generate("Disciplina diária gera liberdade.", "facebook")

    pub = FacebookPublisher(
        access_token="fb_page_secret_token_99",
        page_id="987654321",
    )
    captured_reqs = []

    responses = [
        _create_mock_response(
            {
                "video_id": "fb_vid_112233",
                "upload_url": "https://rupload.facebook.com/video-upload/v27.0/fb_vid_112233",
            }
        ),
        _create_mock_response({"success": True}),
        _create_mock_response(
            {
                "success": True,
                "video_id": "fb_vid_112233",
                "permalink_url": "https://www.facebook.com/reel/fb_vid_112233/",
            }
        ),
    ]

    def fake_urlopen(req, timeout=None):
        captured_reqs.append(req)
        return responses.pop(0)

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = pub.publish(dummy_video, meta)

    assert res.success is True
    assert res.platform == "facebook"
    assert res.status == "published"
    assert res.publication_id == "fb_vid_112233"
    assert res.url == "https://www.facebook.com/reel/fb_vid_112233/"
    assert len(captured_reqs) == 3

    # 1) START POST /{page_id}/video_reels
    start_req = captured_reqs[0]
    assert start_req.get_method() == "POST"
    assert start_req.full_url == "https://graph.facebook.com/v27.0/987654321/video_reels"
    start_form = dict(urllib.parse.parse_qsl(start_req.data.decode("utf-8")))
    assert start_form["upload_phase"] == "start"
    assert start_form["access_token"] == "fb_page_secret_token_99"

    # 2) UPLOAD POST rupload.facebook.com with Authorization: OAuth, offset: 0, file_size
    upload_req = captured_reqs[1]
    assert upload_req.get_method() == "POST"
    assert upload_req.full_url == "https://rupload.facebook.com/video-upload/v27.0/fb_vid_112233"
    up_headers = _headers_lower(upload_req)
    assert up_headers["authorization"] == "OAuth fb_page_secret_token_99"
    assert up_headers["offset"] == "0"
    assert up_headers["file_size"] == str(len(video_bytes))
    assert upload_req.data == video_bytes

    # 3) FINISH POST /{page_id}/video_reels with upload_phase=finish & video_state=PUBLISHED
    finish_req = captured_reqs[2]
    assert finish_req.get_method() == "POST"
    assert finish_req.full_url == "https://graph.facebook.com/v27.0/987654321/video_reels"
    finish_form = dict(urllib.parse.parse_qsl(finish_req.data.decode("utf-8")))
    assert finish_form["upload_phase"] == "finish"
    assert finish_form["video_id"] == "fb_vid_112233"
    assert finish_form["video_state"] == "PUBLISHED"
    assert "Disciplina diária" in finish_form["description"]


def test_facebook_publisher_fetches_permalink_via_get_and_falls_back_cleanly(tmp_path):
    dummy_video = tmp_path / "fb_reel.mp4"
    dummy_video.write_bytes(b"MP4_BYTES")
    meta = MetadataGenerator().generate("Foco inabalável", "facebook")

    pub = FacebookPublisher(
        access_token="fb_tok_abc",
        page_id="123456",
    )
    captured_reqs = []

    # Case A: FINISH returns {"success": true} -> GET /{video_id}?fields=permalink_url,status returns relative permalink
    responses_a = [
        _create_mock_response(
            {
                "video_id": "vid_9001",
                "upload_url": "https://rupload.facebook.com/video-upload/v27.0/vid_9001",
            }
        ),
        _create_mock_response({"success": True}),
        _create_mock_response({"success": True}),
        _create_mock_response(
            {
                "permalink_url": "/reel/vid_9001/",
                "status": {"video_status": "ready"},
            }
        ),
    ]

    def fake_urlopen_a(req, timeout=None):
        captured_reqs.append(req)
        return responses_a.pop(0)

    with patch("urllib.request.urlopen", side_effect=fake_urlopen_a):
        res_a = pub.publish(dummy_video, meta)

    assert res_a.success is True
    assert res_a.publication_id == "vid_9001"
    assert res_a.url == "https://www.facebook.com/reel/vid_9001/"
    assert len(captured_reqs) == 4
    get_req = captured_reqs[3]
    assert get_req.get_method() == "GET"
    assert get_req.full_url.startswith("https://graph.facebook.com/v27.0/vid_9001?")
    assert "fields=permalink_url%2Cstatus" in get_req.full_url

    # Case B: GET /{video_id} has no permalink_url yet -> safe fallback URL
    responses_b = [
        _create_mock_response(
            {
                "video_id": "vid_9002",
                "upload_url": "https://rupload.facebook.com/video-upload/v27.0/vid_9002",
            }
        ),
        _create_mock_response({"success": True}),
        _create_mock_response({"success": True}),
        _create_mock_response({"status": {"video_status": "processing"}}),
    ]
    with patch("urllib.request.urlopen", side_effect=responses_b):
        res_b = pub.publish(dummy_video, meta)

    assert res_b.success is True
    assert res_b.publication_id == "vid_9002"
    assert res_b.url == "https://www.facebook.com/reel/vid_9002"


@pytest.mark.parametrize("status_code,reason", [
    (400, "Bad Request"),
    (401, "Unauthorized"),
    (403, "Forbidden"),
    (500, "Internal Server Error"),
])
def test_facebook_publisher_http_errors_mask_access_token(tmp_path, status_code, reason):
    dummy_video = tmp_path / "fb_reel.mp4"
    dummy_video.write_bytes(b"MP4_BYTES")
    meta = MetadataGenerator().generate("Teste de segurança", "facebook")

    secret_token = "EAABsbCS1iHgBO_SUPER_SECRET_PAGE_TOKEN_777"
    pub = FacebookPublisher(access_token=secret_token, page_id="111222")

    err = _http_error(
        f"https://graph.facebook.com/v27.0/111222/video_reels?access_token={secret_token}",
        status_code,
        reason,
        f'{{"error":{{"message":"Invalid OAuth access token: {secret_token}"}}}}',
    )
    with patch("urllib.request.urlopen", side_effect=err):
        res = pub.publish(dummy_video, meta)

    assert res.success is False
    assert res.platform == "facebook"
    assert res.status == "failed"
    assert f"HTTP {status_code}" in res.error_message
    assert secret_token not in res.error_message
    assert "[REDACTED]" in res.error_message


def test_facebook_publisher_missing_config_and_timeout_pending_reconciliation(tmp_path):
    dummy_video = tmp_path / "fb_reel.mp4"
    dummy_video.write_bytes(b"MP4_BYTES")
    meta = MetadataGenerator().generate("Resiliência a timeout", "facebook")

    # 1) Missing credentials -> failed cleanly
    unconfigured_pub = FacebookPublisher(access_token="", page_id="")
    res_unconf = unconfigured_pub.publish(dummy_video, meta)
    assert res_unconf.success is False
    assert res_unconf.status == "failed"
    assert "FACEBOOK_PAGE_ID" in res_unconf.error_message

    pub = FacebookPublisher(access_token="fb_secret_tok", page_id="555666")

    # 2) Timeout on START (before binary upload) -> safe "failed"
    with patch("urllib.request.urlopen", side_effect=TimeoutError("START timed out")):
        res_start_to = pub.publish(dummy_video, meta)
    assert res_start_to.success is False
    assert res_start_to.status == "failed"

    # 3) Timeout on FINISH (after binary uploaded) -> "pending_reconciliation" (no blind retry)
    finish_calls = []

    def side_effect_finish_timeout(req, timeout=None):
        if "rupload.facebook.com" in req.full_url:
            return _create_mock_response({"success": True})
        form = dict(urllib.parse.parse_qsl(req.data.decode("utf-8")))
        if form.get("upload_phase") == "start":
            return _create_mock_response(
                {
                    "video_id": "fb_uncertain_88",
                    "upload_url": "https://rupload.facebook.com/video-upload/v27.0/fb_uncertain_88",
                }
            )
        finish_calls.append(req)
        raise urllib.error.URLError(socket.timeout("Socket timed out waiting for FINISH"))

    with patch("urllib.request.urlopen", side_effect=side_effect_finish_timeout):
        res_finish_to = pub.publish(dummy_video, meta)

    assert len(finish_calls) == 1
    assert res_finish_to.success is False
    assert res_finish_to.platform == "facebook"
    assert res_finish_to.publication_id == "fb_uncertain_88"
    assert res_finish_to.status == "pending_reconciliation"
    assert "fb_secret_tok" not in (res_finish_to.error_message or "")

    # 4) Scheduled publish passes video_state=SCHEDULED and scheduled_publish_time
    sched_dt = datetime(2026, 12, 20, 15, 30, tzinfo=timezone.utc)
    captured_sched = []

    def side_effect_scheduled(req, timeout=None):
        captured_sched.append(req)
        if "rupload.facebook.com" in req.full_url:
            return _create_mock_response({"success": True})
        form = dict(urllib.parse.parse_qsl(req.data.decode("utf-8")))
        if form.get("upload_phase") == "start":
            return _create_mock_response(
                {
                    "video_id": "fb_sched_1",
                    "upload_url": "https://rupload.facebook.com/video-upload/v27.0/fb_sched_1",
                }
            )
        return _create_mock_response(
            {"success": True, "permalink_url": "https://www.facebook.com/reel/fb_sched_1/"}
        )

    with patch("urllib.request.urlopen", side_effect=side_effect_scheduled):
        res_sched = pub.publish(dummy_video, meta, scheduled_for=sched_dt)

    assert res_sched.success is True
    assert res_sched.status == "scheduled"
    finish_sched_form = dict(urllib.parse.parse_qsl(captured_sched[2].data.decode("utf-8")))
    assert finish_sched_form["video_state"] == "SCHEDULED"
    assert finish_sched_form["scheduled_publish_time"] == str(int(sched_dt.timestamp()))
