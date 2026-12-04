"""Tests for the web app's API (webapp/server.py). They use the adapters in adapters/."""
import os

import pytest
from fastapi.testclient import TestClient

os.environ["WARM_UP"] = "0"  # tests do not need the translation model

from webapp.server import app  # noqa: E402

client = TestClient(app)


def test_health_and_front_end():
    assert client.get("/api/health").json()["status"] == "ok"
    assert "African Language Classifier" in client.get("/").text


def test_overview_lists_every_language():
    o = client.get("/api/overview").json()
    assert o["stats"]["african"] >= 50 and o["stats"]["arabic"] == 9
    assert any(l["base"] == "kin" for l in o["languages"])


def test_classify_returns_english_labels():
    adapters = client.get("/api/overview").json()["adapters"]
    if not adapters:
        pytest.skip("no trained adapter")
    r = client.post("/api/classify", json={"texts": ["Kano Pillars won the league final"], "adapter": adapters[0]["name"],
                                           "language": "eng", "translate": False}).json()
    best = r["results"][0]["predictions"][0]
    assert best["en"] and best["meaning"] and 0 <= best["score"] <= 1
    assert abs(sum(p["score"] for p in r["results"][0]["predictions"]) - 1) < 1e-3


def test_unknown_adapter_is_a_404():
    assert client.post("/api/classify", json={"texts": ["x"], "adapter": "nope"}).status_code == 404


def test_train_command_matches_the_cli():
    r = client.post("/api/train/preview", json={"task": "baseline", "dataset": "kinnews", "targets": ["kin"]}).json()
    assert r["command"].startswith("python scripts/run.py baseline --dataset kinnews --targets kin")


def test_open_label_defaults_include_sensitive_labels():
    labels = client.get("/api/open-labels").json()["labels"]
    names = {l["name"] for l in labels}
    assert {"Crime / violence", "Threat", "Joke / funny"} <= names
    assert all(l["hypothesis"].startswith("This ") and l["hypothesis"].endswith(".") for l in labels)


def test_every_country_has_languages_and_multilingual_countries_list_all():
    countries = {c["name"]: c for c in client.get("/api/overview").json()["countries"]}
    assert all(c["languages"] for c in countries.values())
    for name in ["Chad", "Libya", "Sudan", "Namibia", "Niger", "Mali", "Angola"]:
        assert name in countries
    chad = " ".join(l["name"] for l in countries["Chad"]["languages"])
    assert "French" in chad and "Arabic" in chad


def test_detected_language_lists_every_country_where_it_is_spoken():
    from lrlc.geography import language_geo
    names = lambda code: {c["name"] for c in language_geo(code)["countries"]}
    assert {"Kenya", "Tanzania", "Uganda", "Rwanda", "Dem. Rep. Congo", "Burundi"} <= names("swh_Latn")
    assert {"Niger", "Nigeria", "Ghana", "Cameroon", "Chad"} <= names("hau")
    # any Arabic variety shows every Arabic-speaking country in Africa, with its own home marked
    egyptian = language_geo("arz_Arab")
    assert {"Egypt", "Morocco", "Algeria", "Sudan", "Chad", "Mauritania", "Libya", "Tunisia"} <= names("arz_Arab")
    assert [c["name"] for c in egyptian["countries"] if c["home"]] == ["Egypt"]
    assert {"Senegal", "Guinea", "Mali", "Niger", "Nigeria", "Cameroon"} <= names("fuv_Latn")
    roles = {c["name"]: c["role"] for c in language_geo("lin")["countries"]}
    assert roles["Dem. Rep. Congo"] == "national"


def test_training_can_be_switched_off_for_a_public_deployment(monkeypatch):
    import webapp.server as server
    monkeypatch.setattr(server, "ALLOW_TRAINING", False)
    assert client.get("/api/health").json()["training"] is False
    r = client.post("/api/train", json={"task": "zero-shot"})
    assert r.status_code in (403, 422)
