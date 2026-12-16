"""Load test: 50 concurrent users against the API.

    locust -f loadtest/locustfile.py --host https://<api> --users 50 --spawn-rate 5 --run-time 5m --headless \
        --csv loadtest/results

Then `python -m loadtest.report --api https://<api>` for p50 / p95 / p99 per endpoint.

By default the run uses no LLM quota and writes nothing to the live database: /search uses hybrid mode (no Gemini
rerank), /chat and /documents/check are off, and nothing is posted to /feedback, /batches or /alerts.
Set LOCUST_CHAT=1 to add /chat (uses the shared free Gemini quota: expect 429s from Gemini).
Raise RATE_LIMIT_PER_MIN on the server for the run (all users share one IP), or the limiter returns 429s.
"""
import os
import random

from locust import HttpUser, between, task

QUESTIONS = [
    "PM Kisan mein kitne paise milte hain?",
    "उज्ज्वला योजना के लिए कौन से दस्तावेज़ चाहिए?",
    "I am a 45 year old farmer in UP with 2 acres of land, which schemes can I get?",
    "विधवा पेंशन योजना में कितनी पेंशन मिलती है?",
    "How do I apply for a Stand-Up India loan?",
    "Street vendor hoon, PM Svanidhi loan kaise milega?",
    "Is there a loan scheme for street vendors without collateral?",
    "मनरेगा में साल में कितने दिन काम की गारंटी है?",
    "Kanya sumangala yojana ke liye family income kitni honi chahiye?",
    "naan oru vivasayi, enakku enna thittam irukku?",
]
PROFILES = [
    {"state": "Uttar Pradesh", "age": 45, "occupation": "farmer", "land_acres": 2, "annual_income": 120000},
    {"state": "Bihar", "age": 22, "gender": "female", "occupation": "student", "annual_income": 250000,
     "education": "graduate"},
    {"state": "Tamil Nadu", "age": 67, "bpl": True, "ration_card": "AAY"},
    {"state": "Maharashtra", "age": 30, "gender": "female", "pregnant": True, "children": 1, "girl_children": 1},
]
SLUGS = ["pm-kisan", "pmuy", "ksy", "pmjdy", "apy", "pmsby", "pmjjby", "sui", "pmegp", "ignwps"]
PLACES = [("Bihar", "Patna"), ("Uttar Pradesh", "Lucknow"), ("Maharashtra", "Pune"), ("Tamil Nadu", "Madurai"),
          ("Rajasthan", "Jaipur")]
CHECKS = ["PM Kisan: pay Rs 500 registration fee and share OTP to get 6000",
          "Pradhan Mantri Ujjwala Yojana free gas connection for BPL women, apply at your LPG distributor"]
WITH_CHAT = os.environ.get("LOCUST_CHAT") == "1"


class Citizen(HttpUser):
    wait_time = between(2, 6)

    @task(6 if WITH_CHAT else 0)
    def chat(self):
        self.client.post("/chat", json={"message": random.choice(QUESTIONS), "stream": False}, name="/chat")

    @task(4)
    def eligibility(self):
        self.client.post("/eligibility", json={"profile": random.choice(PROFILES)}, name="/eligibility")

    @task(2)
    def search(self):
        self.client.post("/search", json={"query": random.choice(QUESTIONS), "k": 5, "mode": "hybrid"},
                         name="/search (hybrid)")

    @task(3)
    def scheme(self):
        self.client.get(f"/schemes/{random.choice(SLUGS)}", name="/schemes/{slug}")

    @task(1)
    def reminder(self):
        with self.client.get(f"/schemes/{random.choice(SLUGS)}/reminder.ics", name="/schemes/{slug}/reminder.ics",
                             catch_response=True) as r:
            if r.status_code == 404:      # no published deadline is a normal answer
                r.success()

    @task(2)
    def offices(self):
        state, district = random.choice(PLACES)
        self.client.get("/offices", params={"state": state, "district": district}, name="/offices")

    @task(1)
    def check(self):
        self.client.post("/check", json={"text": random.choice(CHECKS)}, name="/check")

    @task(1)
    def coverage(self):
        self.client.get("/coverage", name="/coverage")

    @task(1)
    def health(self):
        self.client.get("/health", name="/health")
