from __future__ import annotations


def test_default_templates_returned_initially(client):
    response = client.get("/api/templates")
    assert response.status_code == 200
    body = response.json()
    assert body["is_custom"] is False
    assert len(body["shopping"]) == 8
    assert "买生抽" in body["shopping"]
    assert len(body["routines"]) == 8
    titles = {item["title"] for item in body["routines"]}
    assert {"净水器换滤芯", "空调清洗", "儿保 / 疫苗接种", "车险续保与年检", "宝宝喂奶"} <= titles


def test_save_and_reset_custom_templates(client):
    payload = {
        "shopping": [" 买燕麦奶 ", "买燕麦奶", "", "买咖啡豆"],
        "routines": [
            {
                "id": "cat-litter",
                "title": "换猫砂",
                "hint": "",
                "type": "event",
                "recurrence_type": "interval_days",
                "recurrence_val": "7",
                "due_time": "20:00",
                "due_day_offset": 0,
                "keep_active_on_complete": False,
            }
        ],
    }
    saved = client.put("/api/templates", json=payload)
    assert saved.status_code == 200
    body = saved.json()
    assert body["is_custom"] is True
    assert body["shopping"] == ["买燕麦奶", "买咖啡豆"]
    assert len(body["routines"]) == 1
    assert body["routines"][0]["hint"] == "每 7 天"

    fetched = client.get("/api/templates").json()
    assert fetched["is_custom"] is True
    assert fetched["shopping"] == ["买燕麦奶", "买咖啡豆"]

    reset = client.post("/api/templates/reset")
    assert reset.status_code == 200
    assert reset.json()["is_custom"] is False
    assert len(reset.json()["shopping"]) == 8
    assert len(reset.json()["routines"]) == 8
