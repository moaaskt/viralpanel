"""Roteirista do canal Zunto para o ViralPanel (Fase 1 do perfil Zunto).

Usa o prompt e a validação do :class:`ChannelProfile` (``config/channels/zunto.yaml``
+ ``src/viralpanel/prompts/zunto_scriptwriter.md``) sobre os provedores existentes
(Gemini 3.5 Flash / Flash Lite / Groq Llama), com a mesma cadeia de fallback do
:class:`FallbackScriptWriter`. O JSON do perfil é validado por
``ChannelProfile.parse_script`` e mapeado para :class:`GeneratedScriptSchema`,
que é o que o resto do pipeline (Studio, Telegram, Publisher) já consome.
"""
from __future__ import annotations

import logging
from pathlib import Path

from viralpanel.config import get_settings
from viralpanel.media.transcriber import TranscriptionResult
from viralpanel.profiles.zunto_profile import ChannelProfile
from viralpanel.scripting.gemini import (
    FallbackScriptWriter,
    FactualClaim,
    GeneratedScriptSchema,
    GeminiScriptWriter,
    GroqScriptWriter,
    ScriptWriter,
)

logger = logging.getLogger(__name__)

# Schema de resposta do Gemini para o JSON do perfil Zunto.
ZUNTO_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "topic": {"type": "STRING"},
        "hook": {"type": "STRING"},
        "promise": {"type": "STRING"},
        "facts": {
            "type": "ARRAY",
            "minItems": 1,
            "maxItems": 1,
            "items": {
                "type": "OBJECT",
                "properties": {
                    "n": {"type": "NUMBER"},
                    "text": {"type": "STRING"},
                    "scene": {"type": "STRING"},
                    "source": {"type": "STRING"},
                },
                "required": ["n", "text", "source"],
            },
        },
        "loop_line": {"type": "STRING"},
        "full_narration": {"type": "STRING"},
        "metadata": {
            "type": "OBJECT",
            "properties": {
                "tiktok": {
                    "type": "OBJECT",
                    "properties": {
                        "caption": {"type": "STRING"},
                        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["caption"],
                },
                "youtube": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING"},
                        "description": {"type": "STRING"},
                        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["title"],
                },
                "instagram": {
                    "type": "OBJECT",
                    "properties": {
                        "caption": {"type": "STRING"},
                        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "stories": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["caption"],
                },
            },
            "required": ["tiktok", "youtube", "instagram"],
        },
    },
    "required": ["topic", "hook", "facts", "loop_line", "full_narration", "metadata"],
}


def load_default_zunto_profile() -> ChannelProfile:
    """Carrega o perfil Zunto dos caminhos padrão do repo."""
    repo_root = Path(__file__).resolve().parents[3]
    cfg_path = repo_root / "config" / "channels" / "zunto.yaml"
    prompt_path = repo_root / "src" / "viralpanel" / "prompts" / "zunto_scriptwriter.md"
    if not cfg_path.exists() or not prompt_path.exists():
        raise FileNotFoundError(
            f"Perfil Zunto não encontrado: {cfg_path} / {prompt_path}"
        )
    return ChannelProfile.load(cfg_path, prompt_path)


def _strip_affixes(narration: str, hook: str, loop_line: str) -> str:
    """Remove o gancho do início e a frase de loop do fim da narração corrida.

    A narração completa (``full_narration``) já contém gancho e loop; sem o corte,
    o ``full_text`` do ``GeneratedScriptSchema`` repetiria os dois.
    """
    text = narration.strip()
    if hook and text.startswith(hook.strip()):
        text = text[len(hook.strip()):].strip(" \n-–—")
    if loop_line and text.endswith(loop_line.strip()):
        text = text[: -len(loop_line.strip())].strip(" \n-–—")
    return text


def _map_to_generated(profile: ChannelProfile, data: dict) -> GeneratedScriptSchema:
    """Mapeia o JSON validado do perfil para o schema que o pipeline consome."""
    hook = data["hook"]
    loop_line = data["loop_line"]
    narration = data["full_narration"]
    body = _strip_affixes(narration, hook, loop_line)
    if len(body) < 20:  # o modelo não seguiu o formato; usa os fatos como corpo
        body = "\n\n".join(f["text"] for f in data["facts"])

    min_s, max_s = profile.cfg["studio"]["target_duration_s"]
    words = len(narration.split())
    estimated = max(min_s, min(max_s, words / 2.5))
    estimated = max(10.0, min(75.0, estimated))

    return GeneratedScriptSchema(
        theme=data["topic"],
        hook=hook,
        body=body,
        closing_thought=loop_line,
        cta=None,
        estimated_duration_seconds=estimated,
        factual_claims=[
            FactualClaim(
                claim=f["text"],
                source_reference=f.get("source"),
                verification_status="extracted_from_transcript",
            )
            for f in data["facts"]
        ],
        profile_data=data,
    )


class ZuntoGeminiScriptWriter(GeminiScriptWriter):
    """Gemini com o prompt e o schema JSON do perfil Zunto."""

    def __init__(
        self,
        profile: ChannelProfile | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: int = 45,
        max_retries: int = 3,
    ):
        super().__init__(api_key=api_key, model=model, timeout=timeout, max_retries=max_retries)
        self.profile = profile or load_default_zunto_profile()
        self.response_schema = ZUNTO_RESPONSE_SCHEMA

    def build_prompt(
        self, transcription: TranscriptionResult, fallback_context: str = ""
    ) -> str:
        transcript_text = transcription.to_timestamped_text().strip()
        if not transcript_text:
            transcript_text = "(Áudio sem fala identificada ou apenas trilha sonora de fundo)"
        if fallback_context:
            transcript_text = (
                f"Contexto do vídeo (título/descrição original):\n{fallback_context}\n\n"
                f"Transcrição de referência:\n{transcript_text}"
            )
        # Fase 1: sem acesso ao histórico de tópicos (Fase 2 liga a rotação ao banco).
        topic = self.profile.pick_topic(recent_topics=[])
        return self.profile.build_prompt(transcript_text, topic, [])

    def generate(
        self,
        transcription: TranscriptionResult,
        fallback_context: str = "",
    ) -> GeneratedScriptSchema:
        prompt = self.build_prompt(transcription, fallback_context=fallback_context)
        raw_json = self._call(prompt)
        data = self.profile.parse_script(raw_json)
        return _map_to_generated(self.profile, data)


class ZuntoGroqScriptWriter(GroqScriptWriter):
    """Groq com o prompt do perfil Zunto (fallback independente do Gemini)."""

    def __init__(
        self,
        profile: ChannelProfile | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: int = 45,
        max_retries: int = 3,
    ):
        super().__init__(api_key=api_key, model=model, timeout=timeout, max_retries=max_retries)
        self.profile = profile or load_default_zunto_profile()

    def build_system_message(self) -> str:
        return (
            "Você é o roteirista do canal Zunto! Responda SOMENTE com JSON válido, "
            "sem markdown, seguindo exatamente o formato pedido no prompt do usuário."
        )

    def build_user_prompt(
        self, transcription: TranscriptionResult, fallback_context: str = ""
    ) -> str:
        transcript_text = transcription.to_timestamped_text().strip()
        if not transcript_text:
            transcript_text = "(Áudio sem fala identificada ou apenas trilha sonora de fundo)"
        if fallback_context:
            transcript_text = (
                f"Contexto do vídeo (título/descrição original):\n{fallback_context}\n\n"
                f"Transcrição de referência:\n{transcript_text}"
            )
        topic = self.profile.pick_topic(recent_topics=[])
        return self.profile.build_prompt(transcript_text, topic, [])

    def generate(
        self,
        transcription: TranscriptionResult,
        fallback_context: str = "",
    ) -> GeneratedScriptSchema:
        prompt = self.build_user_prompt(transcription, fallback_context=fallback_context)
        raw_json = self._call(prompt)
        data = self.profile.parse_script(raw_json)
        return _map_to_generated(self.profile, data)


def create_zunto_script_writer(profile: ChannelProfile | None = None) -> ScriptWriter:
    """Cadeia de fallback com o perfil Zunto (Gemini -> Gemini Lite -> Groq)."""
    settings = get_settings()
    profile = profile or load_default_zunto_profile()
    writers: list[ScriptWriter] = []

    if settings.gemini_api_key:
        try:
            writers.append(
                ZuntoGeminiScriptWriter(profile=profile, model=settings.gemini_model)
            )
        except Exception as e:
            logger.warning("Não foi possível inicializar Zunto Gemini Primário: %s", e)

    if settings.gemini_api_key and settings.gemini_fallback_model:
        try:
            writers.append(
                ZuntoGeminiScriptWriter(
                    profile=profile, model=settings.gemini_fallback_model
                )
            )
        except Exception as e:
            logger.warning("Não foi possível inicializar Zunto Gemini Fallback: %s", e)

    if settings.groq_api_key:
        try:
            writers.append(
                ZuntoGroqScriptWriter(profile=profile, model=settings.groq_model)
            )
        except Exception as e:
            logger.warning("Não foi possível inicializar Zunto Groq Fallback: %s", e)

    if not writers:
        if not settings.pipeline_mock_mode:
            raise RuntimeError(
                "Nenhum provedor de IA real configurado (GEMINI_API_KEY/GROQ_API_KEY ausentes) "
                "e PIPELINE_MOCK_MODE=false. Configure as chaves de API necessárias no .env "
                "ou ative explicitamente PIPELINE_MOCK_MODE=true para testes simulados."
            )
        return FallbackScriptWriter()

    return FallbackScriptWriter(writers=writers)
