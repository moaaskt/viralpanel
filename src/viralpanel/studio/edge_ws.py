"""Cliente Edge-TTS via WebSocket com stdlib apenas (sem aiohttp).

Por que este módulo existe
--------------------------
O ``edge-tts`` usa aiohttp, que rejeita o handshake quando o header
``Connection`` da resposta 101 não é exatamente ``upgrade``. Atrás do proxy
de egresso Hatch (MITM), a Microsoft responde ``Connection: upgrade, close``
— o proxy anexa o ``close`` — e o aiohttp aborta com
``WSServerHandshakeError: Invalid connection header``. Além disso o edge-tts
fixa o contexto SSL no bundle do certifi, que não contém o CA do proxy, e
não passa o proxy para o ``Communicate``.

Este cliente faz tudo com a stdlib: CONNECT no proxy (ou conexão direta),
TLS com o contexto padrão (que honra ``SSL_CERT_FILE`` e o store do sistema),
handshake WebSocket tolerante (aceita ``upgrade`` como um dos tokens do
``Connection``) e framing WS manual. O protocolo Edge (speech.config + SSML
+ audio.metadata/turn.end) é o mesmo do edge-tts — as funções puras de SSML
e DRM são reutilizadas dele.

Limites conhecidos: o texto vai em UMA requisição SSML (o edge-tts divide
textos longos em várias; roteiros Zunto têm <1000 caracteres, dentro do
limite do serviço).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import socket
import ssl
import struct
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_EDGE_HOST = "speech.platform.bing.com"
_EDGE_PORT = 443
_WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_MP3_BITRATE_BPS = 48_000
_TICKS_PER_SECOND = 10_000_000


class EdgeTTSConnectionError(RuntimeError):
    """Falha de rede/protocolo no cliente Edge-TTS direto."""


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise EdgeTTSConnectionError("Conexão fechada pelo servidor")
        data += chunk
    return data


def _ws_send(sock: socket.socket, payload: bytes, opcode: int = 0x1) -> None:
    """Envia um frame WS (cliente sempre mascara o payload, RFC 6455)."""
    mask_key = os.urandom(4)
    header = bytearray([0x80 | opcode])
    ln = len(payload)
    if ln < 126:
        header.append(0x80 | ln)
    elif ln < 65536:
        header.append(0x80 | 126)
        header += struct.pack(">H", ln)
    else:
        header.append(0x80 | 127)
        header += struct.pack(">Q", ln)
    header += mask_key
    masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def _ws_recv(sock: socket.socket) -> tuple[int, bytes]:
    """Lê um frame WS completo, reagrupando fragmentação. Retorna (opcode, payload)."""
    opcode: int | None = None
    payload = b""
    while True:
        b1, b2 = _recv_exact(sock, 2)
        fin = b1 & 0x80
        op = b1 & 0x0F
        masked = b2 & 0x80
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", _recv_exact(sock, 2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", _recv_exact(sock, 8))[0]
        mask = _recv_exact(sock, 4) if masked else None
        data = _recv_exact(sock, ln)
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if opcode is None:
            opcode = op
        payload += data
        if fin:
            assert opcode is not None
            return opcode, payload


def _connect_tcp(host: str, port: int, proxy: str | None, timeout: float) -> socket.socket:
    """Abre um socket TCP para host:port, via CONNECT no proxy quando informado."""
    if proxy:
        parsed = urlparse(proxy)
        if not parsed.hostname or not parsed.port:
            raise EdgeTTSConnectionError(f"Proxy inválido: {proxy!r}")
        sock = socket.create_connection((parsed.hostname, parsed.port), timeout=timeout)
        headers = [
            f"CONNECT {host}:{port} HTTP/1.1",
            f"Host: {host}:{port}",
        ]
        if parsed.username:
            creds = f"{parsed.username}:{parsed.password or ''}"
            headers.append(
                "Proxy-Authorization: Basic "
                + base64.b64encode(creds.encode()).decode()
            )
        headers.append("\r\n")
        sock.sendall("\r\n".join(headers).encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = sock.recv(4096)
            if not chunk:
                raise EdgeTTSConnectionError("Proxy fechou a conexão no CONNECT")
            resp += chunk
        status = resp.decode(errors="replace").splitlines()[0]
        if " 200 " not in status:
            raise EdgeTTSConnectionError(f"Proxy recusou CONNECT: {status}")
        return sock
    return socket.create_connection((host, port), timeout=timeout)


def _ws_handshake(sock: socket.socket, url: str, headers: dict[str, str]) -> None:
    """Executa o upgrade WS e valida 101 + Sec-WebSocket-Accept.

    O header ``Connection`` é validado por tokens (aceita ``upgrade, close``),
    não por igualdade exata — é o que quebra o aiohttp atrás do proxy MITM.
    """
    key = base64.b64encode(os.urandom(16)).decode()
    parsed = urlparse(url)
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    lines = [
        f"GET {path} HTTP/1.1",
        f"Host: {parsed.hostname}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
    ]
    for k, v in headers.items():
        lines.append(f"{k}: {v}")
    lines.append("\r\n")
    sock.sendall("\r\n".join(lines).encode())
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            raise EdgeTTSConnectionError("Servidor fechou a conexão no handshake")
        data += chunk
    head = data.decode(errors="replace")
    status_line = head.splitlines()[0]
    if " 101 " not in status_line:
        raise EdgeTTSConnectionError(f"Handshake WS recusado: {status_line}")
    lowered = {k.lower(): v for k, v in (
        line.split(":", 1) for line in head.splitlines()[1:] if ":" in line
    )}
    connection_tokens = [t.strip().lower() for t in lowered.get("connection", "").split(",")]
    if "upgrade" not in connection_tokens:
        raise EdgeTTSConnectionError(
            f"Handshake WS sem 'upgrade' no header Connection: {lowered.get('connection')!r}"
        )
    expected = base64.b64encode(
        hashlib.sha1((key + _WS_MAGIC).encode()).digest()
    ).decode()
    if expected not in lowered.get("sec-websocket-accept", ""):
        raise EdgeTTSConnectionError("Sec-WebSocket-Accept inválido no handshake")


def synthesize_edge_tts(
    text: str,
    voice: str = "pt-BR-AntonioNeural",
    rate: str = "+8%",
    volume: str = "+0%",
    pitch: str = "+0Hz",
    proxy: str | None = None,
    timeout: float = 30.0,
    endpoint: str | None = None,
) -> tuple[bytes, list[dict]]:
    """Sintetiza texto via Edge-TTS e retorna (mp3_bytes, word_timestamps).

    ``endpoint`` permite apontar para outro servidor WS (usado nos testes com
    um servidor falso local, ws://). Sem ele, usa o endpoint oficial wss://.
    """
    from edge_tts.config import TTSConfig
    from edge_tts.constants import SEC_MS_GEC_VERSION, WSS_HEADERS, WSS_URL
    from edge_tts.drm import DRM
    from edge_tts.protocol import connect_id, date_to_string, mkssml, ssml_headers_plus_data

    if proxy is None:
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    url = endpoint or (
        f"{WSS_URL}&ConnectionId={connect_id()}"
        f"&Sec-MS-GEC={DRM.generate_sec_ms_gec()}"
        f"&Sec-MS-GEC-Version={SEC_MS_GEC_VERSION}"
    )
    parsed = urlparse(url)
    secure = parsed.scheme == "wss"
    host = parsed.hostname or _EDGE_HOST
    port = parsed.port or (_EDGE_PORT if secure else 80)

    sock = _connect_tcp(host, port, proxy if secure else None, timeout)
    try:
        if secure:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        sock.settimeout(timeout)
        _ws_handshake(sock, url, DRM.headers_with_muid(WSS_HEADERS))

        _ws_send(sock, (
            f"X-Timestamp:{date_to_string()}\r\n"
            "Content-Type:application/json; charset=utf-8\r\n"
            "Path:speech.config\r\n\r\n"
            '{"context":{"synthesis":{"audio":{"metadataoptions":'
            '{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"true"},'
            '"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n'
        ).encode())
        cfg = TTSConfig(voice, rate=rate, volume=volume, pitch=pitch, boundary="WordBoundary")
        _ws_send(sock, ssml_headers_plus_data(
            connect_id(), date_to_string(), mkssml(cfg, text),
        ).encode())

        audio = bytearray()
        word_timestamps: list[dict] = []
        cumulative_audio_bytes = 0
        chunk_audio_bytes = 0
        offset_compensation = 0
        while True:
            opcode, payload = _ws_recv(sock)
            if opcode == 0x9:  # ping -> pong
                _ws_send(sock, payload, opcode=0xA)
                continue
            if opcode == 0x8:  # close
                break
            if opcode == 0x2:  # binário: 2 bytes de header + headers + MP3
                if len(payload) < 2:
                    continue
                header_len = int.from_bytes(payload[:2], "big")
                headers_raw = payload[2:2 + header_len].decode("utf-8", errors="replace")
                data = payload[2 + header_len:]
                if "Path:audio" not in headers_raw.replace(" ", "") or not data:
                    continue
                audio += data
                chunk_audio_bytes += len(data)
                continue
            if opcode != 0x1:
                continue
            text_msg = payload.decode("utf-8", errors="replace")
            hdr, _, body = text_msg.partition("\r\n\r\n")
            path_lines = [line for line in hdr.splitlines() if line.startswith("Path:")]
            pname = path_lines[0].split(":", 1)[1].strip() if path_lines else ""
            if pname == "audio.metadata":
                meta = json.loads(body)
                for item in meta.get("Metadata", []):
                    if item.get("Type") != "WordBoundary":
                        continue
                    d = item["Data"]
                    start = (d["Offset"] + offset_compensation) / _TICKS_PER_SECOND
                    word_timestamps.append({
                        "word": d["text"]["Text"],
                        "start": round(start, 4),
                        "end": round(start + d["Duration"] / _TICKS_PER_SECOND, 4),
                        "duration": round(d["Duration"] / _TICKS_PER_SECOND, 4),
                    })
            elif pname == "turn.end":
                cumulative_audio_bytes += chunk_audio_bytes
                offset_compensation = (
                    cumulative_audio_bytes * 8 * _TICKS_PER_SECOND // _MP3_BITRATE_BPS
                )
                chunk_audio_bytes = 0
                break
        if not audio:
            raise EdgeTTSConnectionError("Edge-TTS não retornou áudio")
        return bytes(audio), word_timestamps
    finally:
        try:
            sock.close()
        except Exception:
            pass
