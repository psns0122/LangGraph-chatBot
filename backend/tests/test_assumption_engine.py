from application.nodes.AssumptionEngineNode import AssumptionEngineNode


def test_assumption_engine_generates_two_scenarios():
    node = AssumptionEngineNode()
    state = {
        "userQuestion": "모르겠고 그냥 계산해줘",
        "sessionId": "s1",
        "payrollSlots": {"trip": {"days": 14}},
    }
    result = node.run(state)
    scenarios = result.get("assumptionScenarios")
    assert scenarios
    assert len(scenarios) == 2
    assert scenarios[0]["days"] == 14
