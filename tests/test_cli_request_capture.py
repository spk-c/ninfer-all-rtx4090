"""Loopback-only test of the synthetic request capture transport."""
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
import threading
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from cli_request_capture import start_capture,CaptureServer


def test_relay_preserves_body_sse_and_session_without_credentials(tmp_path):
    body=b'{"model":"test","messages":[{"role":"user","content":"synthetic"}],"stream":true}'
    stream=b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
    seen=[]
    class Backend(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            seen.append((self.rfile.read(int(self.headers["Content-Length"])),
                         self.headers.get("X-NInfer-Draft-Session"),
                         self.headers.get("Authorization")))
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            self.wfile.write(stream)
    backend=ThreadingHTTPServer(("127.0.0.1",0),Backend)
    threading.Thread(target=backend.serve_forever,daemon=True).start()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    out=tmp_path/"capture"
    proxy=start_capture(port,backend.server_address[1],out)
    try:
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
        conn.request("POST","/v1/chat/completions",body=body,
                     headers={"Content-Type":"application/json","Authorization":"Bearer test-only",
                              "X-NInfer-Draft-Session":"fixture-session"})
        response=conn.getresponse()
        assert response.status==200 and response.read()==stream
        conn.close()
        assert seen==[(body,"fixture-session",None)]
        assert (out/"001.json").read_bytes()==body
        meta=json.loads((out/"001.meta.json").read_text())
        assert meta["sha256"]==hashlib.sha256(body).hexdigest()
        assert meta["draft_session"]=="fixture-session"
        assert "test-only" not in json.dumps(meta)
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
        conn.request("POST","/unapproved",body=body)
        response=conn.getresponse()
        assert response.status==400
        conn.close()
        assert proxy.sequence==1
    finally:
        proxy.shutdown();proxy.server_close()
        backend.shutdown();backend.server_close()


def test_reject_same_port(tmp_path):
    with pytest.raises(ValueError,match="distinct"):
        CaptureServer(18589,18589,tmp_path/"bad")
