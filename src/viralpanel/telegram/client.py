import json
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path

from viralpanel.config import get_settings


class BaseTelegramClient(ABC):
    @abstractmethod
    def send_message(
        self,
        text: str,
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        raise NotImplementedError

    @abstractmethod
    def send_video(
        self,
        video_path: Path,
        caption: str = "",
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        raise NotImplementedError

    @abstractmethod
    def answer_callback_query(self, callback_query_id: str, text: str = "") -> dict:
        raise NotImplementedError

    @abstractmethod
    def get_updates(self, offset: int | None = None, timeout: int = 30) -> list[dict]:
        raise NotImplementedError


class TelegramClient(BaseTelegramClient):
    """Cliente sobre curl (subprocess) para a Telegram Bot API oficial.

    O POST via urllib trava nesta VM: o proxy de egresso derruba a conexão
    após ~60s (RemoteDisconnected), enquanto GET via urllib e POST via curl
    funcionam. O transporte usa curl, o caminho comprovado aqui — sem ele a
    preview de aprovação nunca chegaria ao Telegram.
    """

    API_BASE = "https://api.telegram.org/bot{token}/{method}"

    def __init__(
        self,
        bot_token: str | None = None,
        default_chat_id: str | None = None,
        timeout: int = 60,
    ):
        settings = get_settings()
        self.bot_token = bot_token or settings.telegram_bot_token
        self.default_chat_id = default_chat_id or settings.telegram_chat_id
        if not self.bot_token:
            raise ValueError(
                "TELEGRAM_BOT_TOKEN ausente. Defina a variável no .env ou passe bot_token no construtor."
            )
        self.timeout = timeout

    def _sanitize_error(self, message: str) -> str:
        if self.bot_token and self.bot_token in message:
            return message.replace(self.bot_token, "<REDACTED>")
        return message

    def _resolve_chat_id(self, chat_id: str | None) -> str:
        resolved = chat_id or self.default_chat_id
        if not resolved:
            raise ValueError("TELEGRAM_CHAT_ID ausente.")
        return str(resolved)

    def _curl_base_argv(self, url: str, timeout: int) -> list[str]:
        return [
            "curl",
            "-sS",
            "--max-time",
            str(int(timeout)),
            "-X",
            "POST",
            url,
            "-w",
            "\n%{http_code}",
        ]

    def _run_curl(
        self,
        argv: list[str],
        method: str,
        timeout: int,
        input_data: bytes | None = None,
    ) -> dict:
        """Executa o curl e devolve o JSON da resposta (ou levanta erro claro).

        O token nunca aparece nas mensagens de erro (a URL que o contém não
        é incluída em nenhuma exceção).
        """
        if shutil.which("curl") is None:
            raise RuntimeError(
                "curl não encontrado no PATH; o transporte do Telegram precisa de curl."
            )
        try:
            proc = subprocess.run(
                argv, input=input_data, capture_output=True, timeout=timeout + 10
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Telegram API timeout em {method} após {timeout}s"
            ) from exc
        except OSError as exc:
            raise RuntimeError(
                f"Telegram API erro ao executar curl em {method}: "
                f"{self._sanitize_error(str(exc))}"
            ) from exc

        stderr = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            raise RuntimeError(
                f"Telegram API erro de rede em {method} "
                f"(curl exit {proc.returncode}): "
                f"{self._sanitize_error(stderr or 'sem detalhes')}"
            )

        text = (proc.stdout or b"").decode("utf-8", errors="replace")
        body, _, code_str = text.rpartition("\n")
        try:
            status = int(code_str.strip())
        except ValueError:
            raise RuntimeError(
                f"Telegram API resposta inválida em {method}: sem código HTTP"
            ) from None
        if status >= 400:
            snippet = body.strip()[:300]
            raise RuntimeError(
                f"Telegram API HTTP {status} em {method}: "
                f"{self._sanitize_error(snippet or 'sem detalhes')}"
            )
        try:
            data = json.loads(body) if body.strip() else {}
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Telegram API resposta inválida em {method}: JSON inválido"
            ) from exc
        if not isinstance(data, dict):
            raise RuntimeError(
                f"Telegram API resposta inválida em {method}: esperado objeto JSON"
            )
        return data

    def _post_json(
        self,
        method: str,
        payload: dict,
        request_timeout: int | None = None,
    ) -> dict:
        url = self.API_BASE.format(token=self.bot_token, method=method)
        effective_timeout = request_timeout if request_timeout is not None else self.timeout
        argv = self._curl_base_argv(url, effective_timeout)
        argv += ["-H", "Content-Type: application/json", "--data-binary", "@-"]
        return self._run_curl(
            argv,
            method,
            effective_timeout,
            input_data=json.dumps(payload).encode("utf-8"),
        )

    def send_message(
        self,
        text: str,
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        payload: dict = {
            "chat_id": self._resolve_chat_id(chat_id),
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self._post_json("sendMessage", payload)

    def send_video(
        self,
        video_path: Path,
        caption: str = "",
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        resolved_chat = self._resolve_chat_id(chat_id)
        if not Path(video_path).exists():
            raise FileNotFoundError(f"Arquivo de vídeo não encontrado: {video_path}")

        url = self.API_BASE.format(token=self.bot_token, method="sendVideo")
        argv = self._curl_base_argv(url, self.timeout)
        argv += ["-F", f"chat_id={resolved_chat}"]
        if caption:
            argv += ["-F", f"caption={caption}"]
        if parse_mode:
            argv += ["-F", f"parse_mode={parse_mode}"]
        if reply_markup is not None:
            argv += ["-F", f"reply_markup={json.dumps(reply_markup)}"]
        argv += ["-F", f"video=@{Path(video_path)};type=video/mp4"]
        return self._run_curl(argv, "sendVideo", self.timeout)

    def answer_callback_query(self, callback_query_id: str, text: str = "") -> dict:
        return self._post_json(
            "answerCallbackQuery",
            {"callback_query_id": callback_query_id, "text": text},
        )

    def get_updates(self, offset: int | None = None, timeout: int = 30) -> list[dict]:
        payload: dict = {
            "timeout": int(timeout),
            "allowed_updates": ["callback_query"],
        }
        if offset is not None:
            payload["offset"] = int(offset)
        http_timeout = max(self.timeout, int(timeout) + 5)
        response = self._post_json("getUpdates", payload, request_timeout=http_timeout)
        if not response.get("ok", False):
            description = self._sanitize_error(str(response.get("description", "unknown error")))
            raise RuntimeError(f"Telegram getUpdates retornou ok=false: {description}")
        result = response.get("result") or []
        return list(result)


class MockTelegramClient(BaseTelegramClient):
    """Cliente em memória para testes unitários e execução offline."""

    def __init__(
        self,
        default_chat_id: str = "mock-chat-1",
        queued_updates: list[dict] | None = None,
    ):
        self.default_chat_id = default_chat_id
        self.messages: list[dict] = []
        self.videos: list[dict] = []
        self.callbacks_answered: list[dict] = []
        self.queued_updates: list[dict] = list(queued_updates or [])
        self.get_updates_calls: list[dict] = []

    def send_message(
        self,
        text: str,
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        entry = {
            "message_id": len(self.messages) + 1,
            "chat_id": chat_id or self.default_chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "reply_markup": reply_markup,
        }
        self.messages.append(entry)
        return {"ok": True, "result": entry}

    def send_video(
        self,
        video_path: Path,
        caption: str = "",
        chat_id: str | None = None,
        parse_mode: str = "HTML",
        reply_markup: dict | None = None,
    ) -> dict:
        entry = {
            "message_id": len(self.videos) + 100,
            "chat_id": chat_id or self.default_chat_id,
            "video_path": str(video_path),
            "caption": caption,
            "parse_mode": parse_mode,
            "reply_markup": reply_markup,
        }
        self.videos.append(entry)
        return {"ok": True, "result": entry}

    def answer_callback_query(self, callback_query_id: str, text: str = "") -> dict:
        entry = {"callback_query_id": callback_query_id, "text": text}
        self.callbacks_answered.append(entry)
        return {"ok": True, "result": True}

    def get_updates(self, offset: int | None = None, timeout: int = 30) -> list[dict]:
        self.get_updates_calls.append({"offset": offset, "timeout": timeout})
        if offset is None:
            return list(self.queued_updates)
        return [u for u in self.queued_updates if int(u.get("update_id", 0)) >= int(offset)]


