def test_publishing_is_off_by_default(client):
    assert client.get("/api/health").json()["publishing"] is False
    assert client.get("/api/publish/providers").status_code == 404
    assert client.post("/api/projects/x/publish", json={}).status_code in (404, 405)
    assert client.get("/api/oauth/google/callback").status_code == 404
