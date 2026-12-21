"""A local proxy that redacts requests to an LLM API and restores the answers.

Point any OpenAI-compatible or Anthropic client at ``http://127.0.0.1:8787``
instead of the provider. The proxy pseudonymizes personal data in the
request, forwards it, and puts the original values back in the response,
including streamed responses.

Only the standard library is used. It is meant to run on your own machine
or next to your app, not as a public service.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urljoin

from .engine import Redactor, Vault
from .stream import StreamRestorer

__all__ = ["make_server", "serve", "redact_request", "StreamRewriter"]

# Request fields that carry text written by people. Everything else
# (model name, tool schemas, temperature...) passes through untouched.
REQUEST_TEXT_FIELDS = ("messages", "prompt", "input", "system", "instructions", "contents")

HOP_BY_HOP = {
    "host",
    "content-length",
    "accept-encoding",
    "connection",
    "keep-alive",
    "transfer-encoding",
    "te",
    "upgrade",
}


def redact_request(body: dict[str, Any], redactor: Redactor) -> dict[str, Any]:
    out = dict(body)
    for key in REQUEST_TEXT_FIELDS:
        if key in out:
            out[key] = redactor.redact_obj(out[key])
    return out


class StreamRewriter:
    """Restore server-sent events from OpenAI chat, OpenAI responses and Anthropic."""

    def __init__(self, redactor: Redactor) -> None:
        self.redactor = redactor
        self.restorers: dict[tuple, StreamRestorer] = {}

    def _restore(self, key: tuple, text: str) -> str:
        r = self.restorers.setdefault(key, StreamRestorer(self.redactor))
        return r.feed(text)

    def _flush(self, key: tuple) -> str:
        r = self.restorers.pop(key, None)
        return r.flush() if r else ""

    def _flush_prefix(self, prefix: tuple) -> list[tuple[tuple, str]]:
        out = []
        for key in [k for k in self.restorers if k[: len(prefix)] == prefix]:
            text = self._flush(key)
            if text:
                out.append((key, text))
        return out

    def event(self, data: str) -> list[str]:
        """Rewrite the payload of one ``data:`` line. May return extra events."""
        if data.strip() == "[DONE]":
            return [*self._pending_openai(), data]
        try:
            ev = json.loads(data)
        except ValueError:
            return [self.redactor.restore(data)]
        extra: list[str] = []
        # OpenAI chat completions
        if isinstance(ev, dict) and isinstance(ev.get("choices"), list):
            for ch in ev["choices"]:
                idx = ch.get("index", 0)
                delta = ch.get("delta") or {}
                if isinstance(delta.get("content"), str):
                    delta["content"] = self._restore(("oa", idx, "c"), delta["content"])
                for tc in delta.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    if isinstance(fn.get("arguments"), str):
                        key = ("oa", idx, "t", tc.get("index", 0))
                        fn["arguments"] = self._restore(key, fn["arguments"])
                if ch.get("finish_reason"):
                    for (_, i, field, *rest), text in self._flush_prefix(("oa", idx)):
                        extra.append(self._openai_tail(ev, i, field, rest, text))
                if isinstance((ch.get("message") or {}).get("content"), str):
                    ch["message"]["content"] = self.redactor.restore(ch["message"]["content"])
            return [*extra, json.dumps(ev, ensure_ascii=False)]
        etype = ev.get("type") if isinstance(ev, dict) else None
        # Anthropic messages
        if etype == "content_block_delta":
            idx = ev.get("index", 0)
            delta = ev.get("delta") or {}
            for field in ("text", "partial_json", "thinking"):
                if isinstance(delta.get(field), str):
                    delta[field] = self._restore(("an", idx, field), delta[field])
            return [json.dumps(ev, ensure_ascii=False)]
        if etype == "content_block_stop":
            idx = ev.get("index", 0)
            for (_, i, field), text in self._flush_prefix(("an", idx)):
                dtype = {"text": "text_delta", "partial_json": "input_json_delta"}.get(
                    field, "thinking_delta"
                )
                tail = {
                    "type": "content_block_delta",
                    "index": i,
                    "delta": {"type": dtype, field: text},
                }
                extra.append(json.dumps(tail, ensure_ascii=False))
            return [*extra, json.dumps(ev, ensure_ascii=False)]
        # OpenAI responses API
        if etype == "response.output_text.delta" and isinstance(ev.get("delta"), str):
            key = ("rs", ev.get("output_index", 0), ev.get("content_index", 0))
            ev["delta"] = self._restore(key, ev["delta"])
            return [json.dumps(ev, ensure_ascii=False)]
        if etype == "response.output_text.done":
            key = ("rs", ev.get("output_index", 0), ev.get("content_index", 0))
            text = self._flush(key)
            if text:
                tail = dict(ev, type="response.output_text.delta", delta=text)
                tail.pop("text", None)
                extra.append(json.dumps(tail, ensure_ascii=False))
        return [*extra, json.dumps(self.redactor.restore_obj(ev), ensure_ascii=False)]

    def _openai_tail(self, ev: dict, idx: int, field: str, rest: list, text: str) -> str:
        if field == "c":
            delta: dict[str, Any] = {"content": text}
        else:
            delta = {"tool_calls": [{"index": rest[0], "function": {"arguments": text}}]}
        tail = {k: v for k, v in ev.items() if k != "choices"}
        tail["choices"] = [{"index": idx, "delta": delta, "finish_reason": None}]
        return json.dumps(tail, ensure_ascii=False)

    def _pending_openai(self) -> list[str]:
        out = []
        for key, text in self._flush_prefix(("oa",)):
            _, idx, field, *rest = key
            out.append(
                self._openai_tail({"object": "chat.completion.chunk"}, idx, field, rest, text)
            )
        return out


def _sse_lines(resp) -> Iterator[bytes]:
    while True:
        line = resp.readline()
        if not line:
            return
        yield line


def make_handler(
    upstream: str,
    make_redactor: Callable[[], Redactor],
    log: Callable[[str], None],
    timeout: float,
) -> type[BaseHTTPRequestHandler]:
    base = upstream.rstrip("/") + "/"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "tachar-proxy"

        def log_message(self, fmt: str, *args: Any) -> None:  # quieter default logging
            pass

        def _forward(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            redactor = make_redactor()
            body = raw
            ctype = self.headers.get("Content-Type", "")
            if raw and "json" in ctype:
                try:
                    data = json.loads(raw)
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    before = len(redactor.vault)
                    data = redact_request(data, redactor)
                    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                    n = len(redactor.vault) - before
                    log(f"{method} {self.path}: {n} value(s) pseudonymized")
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
            headers["Accept-Encoding"] = "identity"
            url = urljoin(base, self.path.lstrip("/"))
            req = urllib.request.Request(url, data=body or None, method=method, headers=headers)
            try:
                resp = urllib.request.urlopen(req, timeout=timeout)
            except urllib.error.HTTPError as e:
                resp = e
            except urllib.error.URLError as e:
                self._send(
                    502,
                    {"Content-Type": "application/json"},
                    json.dumps(
                        {"error": {"message": f"tachar proxy could not reach upstream: {e.reason}"}}
                    ).encode(),
                )
                return
            with resp:
                rtype = resp.headers.get("Content-Type", "")
                out_headers = {k: v for k, v in resp.headers.items() if k.lower() not in HOP_BY_HOP}
                status = getattr(resp, "status", None) or resp.getcode()
                if "text/event-stream" in rtype:
                    self._stream(status, out_headers, resp, redactor)
                    return
                payload = resp.read()
                if "json" in rtype:
                    with contextlib.suppress(ValueError):
                        payload = json.dumps(
                            redactor.restore_obj(json.loads(payload)), ensure_ascii=False
                        ).encode("utf-8")
                elif rtype.startswith("text/"):
                    payload = redactor.restore(payload.decode("utf-8", "replace")).encode("utf-8")
                self._send(status, out_headers, payload)

        def _send(self, status: int, headers: dict[str, str], payload: bytes) -> None:
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _stream(self, status: int, headers: dict[str, str], resp, redactor: Redactor) -> None:
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            rewriter = StreamRewriter(redactor)

            def write(text: str) -> None:
                data = text.encode("utf-8")
                self.wfile.write(f"{len(data):X}\r\n".encode() + data + b"\r\n")
                self.wfile.flush()

            block: list[str] = []

            def emit_block(lines: list[str]) -> None:
                event_line = next((ln for ln in lines if ln.startswith("event:")), None)
                data = [ln[5:].lstrip(" ").rstrip("\r\n") for ln in lines if ln.startswith("data:")]
                if not data:
                    write("".join(lines) + "\n")
                    return
                items = rewriter.event("\n".join(data))
                for extra in items[:-1]:
                    head = ""
                    if event_line is not None:
                        try:
                            head = f"event: {json.loads(extra).get('type', '')}\n"
                        except ValueError:
                            head = event_line
                    write(f"{head}data: {extra}\n\n")
                others = [ln for ln in lines if not ln.startswith("data:")]
                write("".join(others) + f"data: {items[-1]}\n\n")

            for line in _sse_lines(resp):
                text = line.decode("utf-8", "replace")
                if text.strip() == "":
                    if block:
                        emit_block(block)
                        block = []
                    continue
                block.append(text if text.endswith("\n") else text + "\n")
            if block:
                emit_block(block)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()

        def do_POST(self) -> None:  # noqa: N802
            self._forward("POST")

        def do_GET(self) -> None:  # noqa: N802
            self._forward("GET")

        def do_PUT(self) -> None:  # noqa: N802
            self._forward("PUT")

        def do_DELETE(self) -> None:  # noqa: N802
            self._forward("DELETE")

    return Handler


def make_server(
    upstream: str,
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    mode: str = "pseudonymize",
    countries: list[str] | None = None,
    vault_path: str | None = None,
    timeout: float = 600.0,
    log: Callable[[str], None] | None = None,
) -> ThreadingHTTPServer:
    lock = threading.Lock()
    shared = Vault.load(vault_path) if vault_path else None

    def make_redactor() -> Redactor:
        if shared is None:
            return Redactor(mode, countries=countries)  # type: ignore[arg-type]
        return Redactor(mode, countries=countries, vault=shared)  # type: ignore[arg-type]

    def _log(msg: str) -> None:
        if log:
            log(msg)
        if shared is not None and vault_path:
            with lock:
                shared.save(vault_path)

    handler = make_handler(upstream, make_redactor, _log, timeout)
    return ThreadingHTTPServer((host, port), handler)


def serve(upstream: str, **kwargs: Any) -> None:
    server = make_server(upstream, log=lambda m: print(m, file=sys.stderr), **kwargs)
    host, port = server.server_address[:2]
    print(f"tachar proxy on http://{host}:{port} -> {upstream}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
