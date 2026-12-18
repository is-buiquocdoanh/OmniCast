import pytest

from omnicast.brands import service


def test_slugify_vietnamese():
    assert service.slugify("Bếp nhà Đông") == "bep-nha-dong"
    assert service.slugify("!!!") == "thuong-hieu"


def test_create_update_delete_brand():
    b = service.create_brand("Atlas Robotics", niche="Robotics", profile={"tone": "thân thiện", "rac": 1})
    assert b["slug"] == "atlas-robotics" and b["profile"] == {"tone": "thân thiện"}   # khoá lạ bị bỏ
    b2 = service.create_brand("Atlas Robotics")
    assert b2["slug"] == "atlas-robotics-2"

    u = service.update_brand(b["id"], {"profile": {"audience": "sinh viên"}, "approval": "auto"})
    assert u["profile"] == {"tone": "thân thiện", "audience": "sinh viên"}               # gộp, không thay
    assert u["approval"] == "auto"

    service.delete_brand(b["id"])
    with pytest.raises(LookupError):
        service.get_brand(b["id"])


@pytest.mark.parametrize("kwargs", [{"name": "  "}, {"name": "X", "approval": "sometimes"}, {"name": "X", "profile": []}])
def test_create_brand_rejects_bad_input(kwargs):
    with pytest.raises(ValueError):
        service.create_brand(**kwargs)


def test_brand_api_crud(client):
    r = client.post("/api/brands", json={"name": "Bếp nhà Mai", "niche": "Nấu ăn"})
    assert r.status_code == 200
    brand_id = r.json()["id"]
    assert client.get("/api/brands").json()["items"][0]["name"] == "Bếp nhà Mai"
    assert client.patch(f"/api/brands/{brand_id}", json={"name": ""}).status_code == 400
    assert client.delete(f"/api/brands/{brand_id}").json() == {"ok": True}
    assert client.get(f"/api/brands/{brand_id}").status_code == 404


def test_deleting_brand_unassigns_channels(client):
    brand_id = client.post("/api/brands", json={"name": "A"}).json()["id"]
    ch = client.post("/api/channels/mock", json={"name": "Kênh A", "brand_id": brand_id}).json()
    assert ch["brand_id"] == brand_id
    assert client.get("/api/brands").json()["items"][0]["channel_count"] == 1
    client.delete(f"/api/brands/{brand_id}")
    unassigned = client.get("/api/channels", params={"unassigned": True}).json()["items"]
    assert [c["id"] for c in unassigned] == [ch["id"]]
    assert client.get("/api/dashboard").json()["unassigned_channels"] == 1


def test_assign_channel_to_missing_brand_is_404(client):
    ch = client.post("/api/channels/mock", json={"name": "Kênh"}).json()
    assert client.patch(f"/api/channels/{ch['id']}", json={"brand_id": 999}).status_code == 404
    assert client.patch(f"/api/channels/{ch['id']}", json={}).status_code == 400
