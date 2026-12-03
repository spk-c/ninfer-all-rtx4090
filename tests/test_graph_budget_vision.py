from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from graph_budget_vision import png, launch_arguments


def test_png_exact_rgb_and_crc():
    data = png(3, 2, (0, 255, 0))
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = {}
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos+4:pos+8]
        payload = data[pos+8:pos+8+size]
        crc = struct.unpack_from(">I", data, pos+8+size)[0]
        assert zlib.crc32(tag+payload) == crc
        chunks[tag] = payload
        pos += 12+size
    assert struct.unpack(">IIBBBBB", chunks[b"IHDR"]) == (3,2,8,2,0,0,0)
    assert zlib.decompress(chunks[b"IDAT"]) == (b"\x00" + b"\x00\xff\x00"*3)*2


def test_headroom_override_is_candidate_only():
    base = ["model.ninfer", "--host","127.0.0.1","--port","8080",
            "--spec","dflash2","--max-context","196608","--kv-capacity","auto",
            "--kv-headroom-mib","1024","--host-cache-mib","24576",
            "--request-log-jsonl","production.jsonl"]
    kw = dict(port=18189, journal="isolated.jsonl", host_mib=8192,
              candidate_headroom=1664)
    a = launch_arguments(base, allowance=0, **kw)
    b = launch_arguments(base, allowance=512, **kw)
    assert a[a.index("--kv-headroom-mib")+1] == "1024"
    assert b[b.index("--kv-headroom-mib")+1] == "1664"
    assert b[b.index("--kv-capacity")+1] == "auto"
    assert b[b.index("--max-context")+1] == "196608"
    assert base[base.index("--kv-headroom-mib")+1] == "1024"
