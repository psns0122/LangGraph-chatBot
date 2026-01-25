from application.nodes.ResponseComposerNode import ResponseComposerNode


def test_response_composer_trip_cost_with_aggregate():
    node = ResponseComposerNode()
    state = {
        "intentType": "TRIP_COST",
        "userQuestion": "구미 2주 출장비랑 월급 합산",
        "sessionId": "s1",
        "payrollSlots": {"trip": {"days": 14, "location": "구미"}},
        "tripCostEstimate": {
            "location": "구미",
            "dailyRateNormal": 72000,
            "dailyRateCaution": 67000,
            "evidenceOk": True,
            "evidenceSpans": ["구미 출장 수당 정상 72,000원"],
            "sources": ["출장비지급규정.pdf p.1"],
        },
        "assumptionScenarios": [
            {"name": "달력일 기준", "days": 14, "nights": 13, "description": "14일 13박 가정"}
        ],
        "payrollEstimate": {"monthlyGross": 2958000, "monthlyNetLow": 2603000, "monthlyNetHigh": 2722000},
        "aggregatedEstimate": {"grossMin": 3966000, "grossMax": 3966000, "netMin": 3611000, "netMax": 3730000},
        "sessionVars": {},
    }
    result = node.run(state)
    answer = result["answerDraft"]
    assert "출장수당" in answer
    assert "합산" in answer
