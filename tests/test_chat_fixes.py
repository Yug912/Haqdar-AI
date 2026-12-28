"""Chat fixes: never contradict the rule engine, merge follow-up replies, needs route to the rules, cards first."""
import uuid

from backend.agent.flow import Agent, AgentConfig
from backend.agent.router import SchemeIndex, generic_need, route
from backend.providers.llm import FakeLLM
from backend.rag import answer as answer_mod


class RefusingLLM(FakeLLM):
    """An LLM that always says it couldn't find anything (what Gemini did on thin retrieval)."""
    is_fake = False

    def complete(self, prompt, system=None, temperature=0.2, json_mode=False):
        return "{}" if json_mode else answer_mod.REFUSAL["en"]

    def stream(self, prompt, system=None, temperature=0.2):
        yield answer_mod.REFUSAL["en"]

    def complete_json(self, prompt, system=None):
        return {}


def test_refusal_is_replaced_by_the_rule_engine_matches(store):
    agent = Agent(AgentConfig(use_cache=False, use_selfcheck=False), llm=RefusingLLM())
    f = agent.run("I am a 60 year old widow in Uttar Pradesh with a BPL card, which pension can I get?", None, "en")
    assert f["answer"]["refused"] is False and f["answer"]["source"] == "rules"
    assert "Indira Gandhi National Widow Pension Scheme" in f["answer"]["text"]
    assert "couldn't find" not in f["answer"]["text"]
    assert f["schemes"][0]["slug"] == "ignwps"


def test_short_reply_continues_the_last_question(store):
    sid = str(uuid.uuid4())
    agent = Agent(AgentConfig(use_cache=False))
    first = agent.run("mujhe vidhwa pension chahiye", sid, None)
    assert first["intent"] == "find_schemes" and first["lang"] == "hinglish"
    second = Agent(AgentConfig(use_cache=False)).run("Uttar Pradesh", sid, None)
    assert second["profile"]["state"] == "Uttar Pradesh" and second["profile"]["marital_status"] == "widowed"
    assert second["lang"] == "hinglish"                       # the reply keeps the conversation's language
    assert second["intent"] == "find_schemes"
    assert any(c["slug"] == "ignwps" for c in second["schemes"])


def test_needs_route_to_the_rules_but_process_questions_do_not(store):
    idx = SchemeIndex(store)
    assert route("mujhe vidhwa pension chahiye", idx, llm=FakeLLM()).intent == "find_schemes"
    assert route("विधवा पेंशन चाहिए", idx, llm=FakeLLM()).intent == "find_schemes"
    assert route("vidhwa pension ke liye kaun se documents chahiye", idx, llm=FakeLLM()).intent == "scheme_question"
    assert generic_need("vidhwa pension") and not generic_need("Indira Gandhi National Widow Pension")


def test_cards_are_sent_before_the_answer(store):
    events = list(Agent(AgentConfig(use_cache=False)).events("I am a 60 year old widow in UP with BPL card", None, "en"))
    kinds = [e["type"] for e in events]
    assert "cards" in kinds and kinds.index("cards") < kinds.index("final")
    first_token = kinds.index("token") if "token" in kinds else len(kinds)
    assert kinds.index("cards") < first_token
