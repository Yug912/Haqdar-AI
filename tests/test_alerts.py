"""F7 alerts: subscribe / unsubscribe, rule-engine matching, once a day, WhatsApp hashing and delivery."""
import json
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.features import alerts
from backend.features.whatsapp import handle

PUSH = json.dumps({"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "k1", "auth": "k2"}})
WIDOW = {"state": "Uttar Pradesh", "gender": "female", "age": 60, "bpl": True}
TODAY = date(2026, 12, 15)


def test_subscribe_and_unsubscribe(store):
    c = TestClient(app)
    r = c.post("/alerts/subscribe", json={"channel": "push", "endpoint": PUSH, "profile": WIDOW, "lang": "hi"})
    assert r.status_code == 200
    aid = r.json()["id"]
    # same browser again: one subscription, profile updated
    again = c.post("/alerts/subscribe", json={"channel": "push", "endpoint": PUSH, "profile": {"age": 61}})
    assert again.json()["id"] == aid and store.get_record("alerts", aid)["profile"] == {"age": 61}
    assert c.delete(f"/alerts/{aid}").status_code == 204
    assert c.delete(f"/alerts/{aid}").status_code == 404


def test_subscribe_validation(store):
    c = TestClient(app)
    bad_push = {"channel": "push", "endpoint": '{"endpoint": "http://x", "keys": {}}', "profile": WIDOW}
    assert c.post("/alerts/subscribe", json=bad_push).status_code == 422
    assert c.post("/alerts/subscribe", json={"channel": "whatsapp", "endpoint": "12345abcde",
                                             "profile": WIDOW}).status_code == 422
    assert c.post("/alerts/subscribe", json={"channel": "push", "endpoint": PUSH, "profile": {}}).status_code == 422
    assert c.get("/alerts/config").json() == {"push": False, "vapid_public_key": None, "whatsapp": False}


def test_whatsapp_number_is_never_stored(store):
    aid = TestClient(app).post("/alerts/subscribe", json={"channel": "whatsapp", "endpoint": "+91 98765 43210",
                                                          "profile": WIDOW}).json()["id"]
    row = store.get_record("alerts", aid)
    assert "9876543210" not in json.dumps(row) and row["endpoint"].startswith("wa:")
    assert row["endpoint"] == alerts.hash_wa("919876543210")     # the webhook's `from` matches


def test_run_alerts_matches_with_rules_once_a_day(store):
    store.update_meta("ksy", {"tags": {"closeDate": [(TODAY + timedelta(days=3)).isoformat()]}})
    aid = alerts.subscribe(store, "push", PUSH, WIDOW, "en")
    alerts.subscribe(store, "push", PUSH.replace("abc", "male"), {"gender": "male", "age": 30}, "en")
    sent = []

    def push(endpoint, title, body):
        sent.append((endpoint, body))
        return "sent"
    stats = alerts.run_alerts(store, since=datetime(2000, 1, 1, tzinfo=timezone.utc), today=TODAY, push=push)
    assert stats["subscribers"] == 2 and stats["sent"] >= 1
    widow_msg = next(b for e, b in sent if "abc" in e)
    assert "Indira Gandhi National Widow Pension" in widow_msg       # eligible by the rules
    assert "Kanya Sumangala" in widow_msg and "close in 3 days" in widow_msg
    assert all("Widow" not in b for e, b in sent if "male" in e)      # the rule engine keeps men out
    assert store.get_record("alerts", aid)["last_sent_at"]
    again = alerts.run_alerts(store, since=datetime(2000, 1, 1, tzinfo=timezone.utc), today=TODAY, push=push)
    assert again["skipped_today"] == 1 and again["nothing_new"] == 1 and again["sent"] == 0


def test_expired_push_subscription_is_removed(store):
    aid = alerts.subscribe(store, "push", PUSH, WIDOW)
    stats = alerts.run_alerts(store, since=datetime(2000, 1, 1, tzinfo=timezone.utc), today=TODAY,
                              push=lambda *a: "gone")
    assert stats["removed"] == 1 and store.get_record("alerts", aid) is None


def test_whatsapp_alerts_wait_for_the_next_message(store):
    alerts.subscribe(store, "whatsapp", "919876543210", WIDOW, "en")
    stats = alerts.run_alerts(store, since=datetime(2000, 1, 1, tzinfo=timezone.utc), today=TODAY)
    assert stats["queued"] == 1

    class Client:
        def __init__(self):
            self.sent = []

        def mark_read(self, mid):
            pass

        def send_text(self, to, body):
            self.sent.append(body)
    client = Client()
    msg = {"entry": [{"changes": [{"value": {"messages": [
        {"id": "m1", "from": "919876543210", "type": "text", "text": {"body": "alerts off"}}]}}]}]}
    handle(msg, client=client, seen=set())
    assert any("Widow Pension" in b for b in client.sent)              # pending alert delivered first
    assert client.sent[-1] == "Alerts stopped."
    assert store.find_records("alerts") == []


def test_alerts_in_hindi(store):
    found = {"new": [{"name": "X", "source_url": "https://www.myscheme.gov.in/schemes/x"}], "closing": []}
    assert "नई योजना" in alerts.compose(found, "hi") and "Nayi yojana" in alerts.compose(found, "hinglish")
    assert alerts.compose({"new": [], "closing": []}) == ""
