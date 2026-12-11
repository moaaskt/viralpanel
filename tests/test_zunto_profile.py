"""Testes do perfil de canal Zunto (Fase 1) e do roteirista Zunto."""
import copy
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from viralpanel.media.transcriber import TranscriptionResult, TranscriptionSegment
from viralpanel.profiles.zunto_profile import ChannelProfile, ScriptValidationError
from viralpanel.scripting.gemini import FallbackScriptWriter, GeneratedScriptSchema
from viralpanel.scripting.zunto import (
    ZuntoGeminiScriptWriter,
    ZuntoGroqScriptWriter,
    create_zunto_script_writer,
    load_default_zunto_profile,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def sample_profile_json() -> dict:
    return {
        "topic": "animais",
        "hook": "Você sabia que uma vaca tem uma melhor amiga?",
        "facts": [
            {
                "n": 1,
                "text": "Vacas formam laços fortes e escolhem uma melhor amiga no rebanho. Separada dela, a vaca fica estressada e produz menos leite.",
                "scene": "[BALÃO: \"Cadê minha amiga?\"]",
                "source": "Universidade de Northampton",
            },
        ],
        "loop_line": "E tudo isso começa com uma vaca que só queria a melhor amiga por perto.",
        "full_narration": (
            "Você sabia que uma vaca tem uma melhor amiga? "
            "Vacas formam laços fortes e escolhem uma melhor amiga no rebanho. "
            "Separada dela, a vaca fica estressada e produz menos leite. "
            "E tudo isso começa com uma vaca que só queria a melhor amiga por perto."
        ),
        "metadata": {
            "tiktok": {
                "caption": "Você sabia que as vacas têm melhor amiga?",
                "hashtags": ["curiosidades", "vocesabia", "fatos", "animais", "vaca", "extra"],
            },
            "youtube": {
                "title": "🐄 A vaca tem melhor amiga (e você não sabia)",
                "description": "Um fato sobre vacas.",
                "hashtags": ["#shorts", "#curiosidades"],
            },
            "instagram": {
                "caption": "Você sabia que as vacas têm melhor amiga? Qual te surpreendeu?",
                "hashtags": ["curiosidades", "vocesabia", "fatos", "animais", "vaca", "extra"],
                "stories": ["enquete: você sabia disso?", "quiz: o que acontece quando a vaca se separa da amiga?"],
            },
        },
    }


@pytest.fixture()
def profile() -> ChannelProfile:
    return load_default_zunto_profile()


@pytest.fixture()
def transcription() -> TranscriptionResult:
    return TranscriptionResult(
        text="vacas têm melhor amiga e produzem menos leite longe dela",
        language="pt",
        segments=[
            TranscriptionSegment(start=0.0, end=4.0, text="vacas têm melhor amiga"),
            TranscriptionSegment(start=4.0, end=8.0, text="e produzem menos leite longe dela"),
        ],
    )


def test_load_default_profile_has_correct_brand(profile):
    assert profile.cfg["channel_id"] == "zunto"
    assert profile.cfg["brand"]["colors"]["primary"] == "#FACC15"
    assert profile.cfg["brand"]["colors"]["secondary"] == "#0A0A0A"
    assert "facebook" not in profile.cfg["distribution"]["platforms"]
    assert profile.requires_approval is True
    # Formato decidido 2026-12-10: reaction (referência) + full_avatar só sem cenas, 30-45s
    assert profile.cfg["studio"]["layout"] == "reaction"
    assert profile.cfg["studio"]["layout_fallback"] == "full_avatar"
    assert profile.cfg["studio"]["target_duration_s"] == [30, 45]


def test_pick_topic_is_deterministic_and_avoids_recent(profile):
    day = date(2026, 12, 10)
    first = profile.pick_topic([], day=day)
    assert profile.pick_topic([], day=day) == first
    assert profile.pick_topic([first], day=day) != first
    rotation = profile.cfg["discovery"]["topic_rotation"]
    assert profile.pick_topic(rotation, day=day) in rotation


def test_build_prompt_fills_all_placeholders(profile):
    prompt = profile.build_prompt("transcrição de teste", "animais", ["oceano"])
    for placeholder in ("{promise}", "{character}", "{tone}", "{format}",
                        "{banned_openers}", "{facts_per_video}", "{max_words_per_sentence}",
                        "{min_s}", "{max_s}", "{topic}", "{recent_topics}", "{transcript}"):
        assert placeholder not in prompt
    assert "animais" in prompt
    assert "transcrição de teste" in prompt
    assert "oceano" in prompt
    assert "Exatamente 1 fato" in prompt


def test_parse_script_valid_and_caps_hashtags(profile):
    data = profile.parse_script(json.dumps(sample_profile_json()))
    assert data["topic"] == "animais"
    assert len(data["facts"]) == 1
    assert len(data["metadata"]["tiktok"]["hashtags"]) == 5
    assert len(data["metadata"]["instagram"]["hashtags"]) == 5
    assert len(data["metadata"]["youtube"]["hashtags"]) == 2


def test_parse_script_rejects_wrong_fact_count(profile):
    bad = sample_profile_json()
    bad["facts"] = []
    with pytest.raises(ScriptValidationError, match="esperava 1 fato"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_two_facts(profile):
    """Decisão 2026-12-10: um fato por vídeo — 2 fatos são rejeitados."""
    bad = sample_profile_json()
    bad["facts"] = bad["facts"] + [
        {
            "n": 2,
            "text": "Uma vaca reconhece rostos e lembra quem a tratou mal por anos.",
            "scene": "[OLHOS ESBUGALHADOS]",
            "source": "Universidade de Cambridge",
        }
    ]
    with pytest.raises(ScriptValidationError, match="esperava 1 fato"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_banned_opener(profile):
    bad = sample_profile_json()
    bad["hook"] = "Fala galera, hoje vou falar de vacas."
    with pytest.raises(ScriptValidationError, match="abertura proibida"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_missing_source(profile):
    bad = sample_profile_json()
    bad["facts"][0]["source"] = ""
    with pytest.raises(ScriptValidationError, match="fato sem fonte"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_missing_loop(profile):
    bad = sample_profile_json()
    bad["loop_line"] = ""
    with pytest.raises(ScriptValidationError, match="sem frase de loop"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_missing_platform_metadata(profile):
    bad = sample_profile_json()
    del bad["metadata"]["youtube"]
    with pytest.raises(ScriptValidationError, match="metadata sem youtube"):
        profile.parse_script(json.dumps(bad))


def test_parse_script_rejects_invalid_json(profile):
    with pytest.raises(ScriptValidationError, match="JSON inválido"):
        profile.parse_script("{não é json")


def test_plan_distribution_is_sorted_and_has_no_facebook(profile):
    # Grade seg-sex (2026-12-11 é sexta): TikTok 3 + YouTube 2 + Instagram 2 = 7.
    plan = profile.plan_distribution(["v1", "v2", "v3"], day=date(2026, 12, 11))
    assert len(plan) == 7
    assert [p["time"] for p in plan] == sorted(p["time"] for p in plan)
    assert all(p["platform"] != "facebook" for p in plan)
    assert plan[0] == {"video_id": "v1", "platform": "tiktok", "time": "08:00"}


def test_slots_for_day_weekday_vs_weekend(profile):
    weekday = profile.slots_for_day(date(2026, 12, 11))  # sexta
    assert weekday == {
        "tiktok": ["08:00", "12:30", "19:30"],
        "youtube": ["12:30", "21:00"],
        "instagram": ["12:00", "20:00"],
    }
    weekend = profile.slots_for_day(date(2026, 12, 12))  # sábado
    assert weekend == {
        "tiktok": ["11:00", "15:00", "19:00"],
        "youtube": ["11:00"],  # 1 Short/dia no fim de semana
        "instagram": ["11:00", "14:00"],
    }


def test_plan_distribution_weekend_has_fewer_youtube_slots(profile):
    # Fim de semana (2026-12-12 é sábado): TikTok 3 + YouTube 1 + Instagram 2 = 6.
    plan = profile.plan_distribution(["v1", "v2", "v3"], day=date(2026, 12, 12))
    assert len(plan) == 6
    assert [p["time"] for p in plan] == sorted(p["time"] for p in plan)
    assert plan[0] == {"video_id": "v1", "platform": "tiktok", "time": "11:00"}
    assert [p for p in plan if p["platform"] == "youtube"] == [
        {"video_id": "v1", "platform": "youtube", "time": "11:00"}
    ]


def test_approval_preview_has_no_facebook(profile):
    preview = profile.approval_preview(sample_profile_json())
    assert "Facebook" not in preview
    assert "animais" in preview
    assert "GANCHO" in preview
    assert "TikTok" in preview and "YouTube" in preview and "Instagram" in preview


def test_map_to_generated_does_not_duplicate_hook_or_loop(profile):
    from viralpanel.scripting.zunto import _map_to_generated

    data = profile.parse_script(json.dumps(sample_profile_json()))
    generated = _map_to_generated(profile, data)
    assert isinstance(generated, GeneratedScriptSchema)
    assert generated.theme == "animais"
    assert generated.hook == data["hook"]
    assert generated.closing_thought == data["loop_line"]
    assert generated.cta is None
    assert len(generated.factual_claims) == 1
    assert generated.factual_claims[0].source_reference == "Universidade de Northampton"
    assert 30 <= generated.estimated_duration_seconds <= 45
    assert generated.profile_data is not None
    assert generated.profile_data["metadata"]["youtube"]["title"].startswith("🐄")
    # gancho e loop aparecem uma única vez no texto falado
    assert generated.full_text.count(generated.hook) == 1
    assert generated.full_text.count(generated.closing_thought) == 1


def test_zunto_gemini_writer_generate_with_mocked_call(profile, transcription, monkeypatch):
    writer = ZuntoGeminiScriptWriter(profile=profile, api_key="test-key")
    monkeypatch.setattr(writer, "_call", lambda prompt: json.dumps(sample_profile_json()))
    generated = writer.generate(transcription)
    assert generated.theme == "animais"
    assert generated.hook.startswith("Você sabia que uma vaca tem uma melhor amiga")
    assert len(generated.factual_claims) == 1


def test_zunto_groq_writer_generate_with_mocked_call(profile, transcription, monkeypatch):
    writer = ZuntoGroqScriptWriter(profile=profile, api_key="test-key")
    monkeypatch.setattr(writer, "_call", lambda prompt: json.dumps(sample_profile_json()))
    generated = writer.generate(transcription)
    assert generated.theme == "animais"
    assert generated.profile_data["topic"] == "animais"


def test_create_zunto_script_writer_builds_chain(monkeypatch):
    fake = SimpleNamespace(
        gemini_api_key="k1",
        gemini_model="gemini-3.5-flash",
        gemini_fallback_model="gemini-3.5-flash-lite",
        groq_api_key="k2",
        groq_model="llama-3.3-70b-versatile",
        pipeline_mock_mode=False,
    )
    monkeypatch.setattr("viralpanel.scripting.zunto.get_settings", lambda: fake)
    writer = create_zunto_script_writer()
    assert isinstance(writer, FallbackScriptWriter)
    assert len(writer.writers) == 3


def test_create_zunto_script_writer_without_keys_raises(monkeypatch):
    fake = SimpleNamespace(
        gemini_api_key=None,
        gemini_model="gemini-3.5-flash",
        gemini_fallback_model="gemini-3.5-flash-lite",
        groq_api_key=None,
        groq_model="llama-3.3-70b-versatile",
        pipeline_mock_mode=False,
    )
    monkeypatch.setattr("viralpanel.scripting.zunto.get_settings", lambda: fake)
    with pytest.raises(RuntimeError, match="Nenhum provedor de IA real configurado"):
        create_zunto_script_writer()
