"""End-to-end tests: client -> tachar proxy -> fake provider -> back."""

import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from tachar.proxy import make_server

SECRET = "Mi RUT es 12.345.678-5 y mi correo es ana@empresa.cl"
RECEIVED: list[dict] = []


def _echo_text(body: dict) -> str:
    msgs = body.get("messages", [])
    content = msgs[-1]["content"] if msgs else ""
    if isinstance(content, list):
        content = " ".join(p.get("text", "") for p in content)
    return f"Anoté: {content}"


class FakeProvider(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        RECEIVED.append(
            {"path": self.path, "body": body, "auth": self.headers.get("Authorization")}
        )
        text = _echo_text(body)
        if not body.get("stream"):
            if self.path.endswith("/messages"):
                out = {"type": "message", "content": [{"type": "text", "text": text}]}
            else:
                out = {"choices": [{"index": 0, "message": {"role": "assistant", "content": text}}]}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        pieces = [text[i : i + 3] for i in range(0, len(text), 3)]  # split tokens apart
        if self.path.endswith("/messages"):
            self.wfile.write(
                b'event: content_block_start\ndata: {"type":"content_block_start","index":0}\n\n'
            )
            for p in pieces:
                ev = {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": p},
                }
                self.wfile.write(f"event: content_block_delta\ndata: {json.dumps(ev)}\n\n".encode())
            self.wfile.write(
                b'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n'
            )
        else:
            for p in pieces:
                ev = {"choices": [{"index": 0, "delta": {"content": p}, "finish_reason": None}]}
                self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
            ev = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
            self.wfile.write(f"data: {json.dumps(ev)}\n\ndata: [DONE]\n\n".encode())
        self.wfile.flush()
        self.close_connection = True


@pytest.fixture(scope="module")
def proxy_url():
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    up = f"http://127.0.0.1:{upstream.server_address[1]}"
    proxy = make_server(up, port=0)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{proxy.server_address[1]}"
    proxy.shutdown()
    upstream.shutdown()


def _post(url, body):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer sk-test"},
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=10)


def _assert_upstream_clean():
    sent = json.dumps(RECEIVED[-1]["body"], ensure_ascii=False)
    assert "12.345.678-5" not in sent and "ana@empresa.cl" not in sent
    assert "[[CL_RUT_1]]" in sent and "[[EMAIL_1]]" in sent
    assert RECEIVED[-1]["auth"] == "Bearer sk-test"


def test_openai_chat_json(proxy_url):
    body = {"model": "m", "messages": [{"role": "user", "content": SECRET}]}
    with _post(proxy_url + "/v1/chat/completions", body) as resp:
        out = json.loads(resp.read())
    _assert_upstream_clean()
    assert out["choices"][0]["message"]["content"] == f"Anoté: {SECRET}"


def test_openai_chat_stream(proxy_url):
    body = {"model": "m", "stream": True, "messages": [{"role": "user", "content": SECRET}]}
    text = ""
    with _post(proxy_url + "/v1/chat/completions", body) as resp:
        for line in resp:
            line = line.decode().strip()
            if line.startswith("data:") and line != "data: [DONE]":
                ev = json.loads(line[5:])
                text += ev["choices"][0]["delta"].get("content", "")
    _assert_upstream_clean()
    assert text == f"Anoté: {SECRET}"


def test_anthropic_messages_stream(proxy_url):
    body = {
        "model": "m",
        "stream": True,
        "system": "Eres un asistente",
        "messages": [{"role": "user", "content": [{"type": "text", "text": SECRET}]}],
    }
    text, events = "", []
    with _post(proxy_url + "/v1/messages", body) as resp:
        current = None
        for line in resp:
            line = line.decode().strip()
            if line.startswith("event:"):
                current = line[6:].strip()
            elif line.startswith("data:"):
                ev = json.loads(line[5:])
                events.append((current, ev["type"]))
                if ev["type"] == "content_block_delta":
                    text += ev["delta"]["text"]
    _assert_upstream_clean()
    assert text == f"Anoté: {SECRET}"
    assert all(name == kind for name, kind in events)  # event: lines match payloads


def test_anthropic_messages_json(proxy_url):
    body = {"model": "m", "messages": [{"role": "user", "content": SECRET}]}
    with _post(proxy_url + "/v1/messages", body) as resp:
        out = json.loads(resp.read())
    assert out["content"][0]["text"] == f"Anoté: {SECRET}"


def test_upstream_down_returns_502():
    proxy = make_server("http://127.0.0.1:9", port=0)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{proxy.server_address[1]}/v1/chat/completions"
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(url, {"messages": []})
    assert e.value.code == 502
    proxy.shutdown()
