from tools.smoke import serve_contract


def test_health_accepts_server_version(monkeypatch):
    seen = []

    def health(base_url, method, path):
        seen.append((base_url, method, path))
        return {"status": "ok", "version": "test-version"}

    monkeypatch.setattr(serve_contract, "json_response", health)
    serve_contract.wait_for_health("http://127.0.0.1:18189", timeout=1)
    assert seen == [("http://127.0.0.1:18189", "GET", "/health")]
