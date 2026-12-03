"""Opt-in loopback request capture for isolated synthetic CLI benchmarks only.

Record exact JSON bodies and draft-session correlation, never authorization
headers. Relay SSE incrementally without parsing or changing JSON. This is
not an application proxy for production or arbitrary destinations.
"""
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import threading

MAX_BODY=16*1024*1024
POST_PATHS={"/v1/chat/completions"}
GET_PATHS={"/v1/models","/health"}


class CaptureServer(ThreadingHTTPServer):
    daemon_threads=True

    def __init__(self,port,backend,directory):
        if not 1024<=port<=65535 or not 1024<=backend<=65535 or port==backend:
            raise ValueError("distinct unprivileged loopback ports required")
        self.directory=Path(directory)
        self.directory.mkdir(exist_ok=False)
        self.backend=backend
        self.lock=threading.Lock()
        self.sequence=0
        super().__init__(("127.0.0.1",port),Handler)

    def capture(self,body,session):
        parsed=json.loads(body)
        if not isinstance(parsed,dict):
            raise ValueError("expected JSON request object")
        with self.lock:
            self.sequence+=1
            name=f"{self.sequence:03d}"
            (self.directory/(name+".json")).write_bytes(body)
            info={"index":self.sequence,"path":"/v1/chat/completions",
                  "sha256":hashlib.sha256(body).hexdigest(),
                  "draft_session":session}
            (self.directory/(name+".meta.json")).write_text(json.dumps(info,indent=2))


class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"

    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.path not in GET_PATHS:
            self.send_error(404)
            return
        self.relay(None)

    def do_POST(self):
        if self.path not in POST_PATHS or self.headers.get("Transfer-Encoding"):
            self.send_error(400)
            return
        try:
            size=int(self.headers.get("Content-Length","-1"))
            if not 0<size<=MAX_BODY:
                self.send_error(413)
                return
            body=self.rfile.read(size)
            if len(body)!=size:raise ValueError("truncated request")
            self.server.capture(body,self.headers.get("X-NInfer-Draft-Session"))
        except (ValueError,OSError):
            self.send_error(400)
            return
        self.relay(body)

    def relay(self,body):
        conn=http.client.HTTPConnection("127.0.0.1",self.server.backend,timeout=120)
        sent=False
        try:
            headers={k:self.headers[k] for k in ("Content-Type","Accept","X-NInfer-Draft-Session")
                     if k in self.headers}
            conn.request(self.command,self.path,body=body,headers=headers)
            response=conn.getresponse()
            self.send_response(response.status)
            for k in ("Content-Type","Cache-Control","Content-Length"):
                if response.getheader(k) is not None:
                    self.send_header(k,response.getheader(k))
            self.send_header("Connection","close")
            self.end_headers()
            sent=True
            while True:
                data=response.read1(65536)
                if not data:break
                self.wfile.write(data)
                self.wfile.flush()
        except (OSError,http.client.HTTPException):
            if not sent:
                self.send_error(502)
        finally:
            self.close_connection=True
            conn.close()


def start_capture(port,backend,directory):
    server=CaptureServer(port,backend,directory)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    return server
