import os
from importlib.util import find_spec

import pytest


def test_intent_router_trip_cost():
    if find_spec("google.genai") is None:
        pytest.skip("google.genai not available")
    from application.nodes.IntentRouterNode import IntentRouterNode
    os.environ["GOOGLE_API_KEY"] = "test"
    node = IntentRouterNode()
    result = node.run({"userQuestion": "구미 출장비 알려줘", "sessionId": "s1"})
    assert result["intentType"] == "TRIP_COST"
    assert result["routeType"] == "RAG_ONLY"


def test_intent_router_payroll():
    if find_spec("google.genai") is None:
        pytest.skip("google.genai not available")
    from application.nodes.IntentRouterNode import IntentRouterNode
    os.environ["GOOGLE_API_KEY"] = "test"
    node = IntentRouterNode()
    result = node.run({"userQuestion": "연봉 3550 월급 계산해줘", "sessionId": "s2"})
    assert result["intentType"] == "PAYROLL"
    assert result["routeType"] == "PAYROLL_ONLY"
