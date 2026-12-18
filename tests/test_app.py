def test_health_and_web(client):
    assert client.get("/api/health").json()["ok"] is True
    page = client.get("/")
    assert page.status_code == 200 and "OmniCast" in page.text


def test_foreign_origin_blocked_for_writes(client):
    r = client.post("/api/brands", json={"name": "X"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    ok = client.post("/api/brands", json={"name": "X"}, headers={"Origin": "http://127.0.0.1:7870"})
    assert ok.status_code == 200
    # GET không bị kiểm (callback OAuth có Referer của nền tảng)
    assert client.get("/api/brands", headers={"Referer": "https://facebook.com/"}).status_code == 200
