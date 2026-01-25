import logging
from typing import Dict, Any, List, Optional

from application.graph.GraphState import GraphState
from application.nodes.GeneratePayrollStubNode import internalFormatWon

logger = logging.getLogger("ResponseComposerNode")


def internalFormatRange(low: Optional[int], high: Optional[int]) -> str:
    if low is None or high is None:
        return "-"
    if low == high:
        return internalFormatWon(low)
    return f"{internalFormatWon(low)} ~ {internalFormatWon(high)}"


def internalBuildEvidenceLines(estimate: Dict[str, Any]) -> List[str]:
    sources = estimate.get("sources") or []
    spans = estimate.get("evidenceSpans") or []
    lines: List[str] = []
    for src in sources[:3]:
        lines.append(f"- {src}")
    if spans:
        for span in spans[:3]:
            lines.append(f"  - 인용: {span}")
    return lines


class ResponseComposerNode:
    def run(self, state: GraphState) -> Dict[str, Any]:
        intentType = state.get("intentType", "UNKNOWN")
        q = state.get("userQuestion", "")
        sessionId = state.get("sessionId", "-")
        sessionVars = state.get("sessionVars") or {}
        lastBlocks = sessionVars.get("lastResponseBlocks") or []

        responseBlocks: List[str] = []
        lines: List[str] = []

        if intentType == "TRIP_COST":
            tripEstimate = state.get("tripCostEstimate") or {}
            payrollEstimate = state.get("payrollEstimate") or {}
            aggregatedEstimate = state.get("aggregatedEstimate") or {}
            assumptionScenarios = state.get("assumptionScenarios") or []

            location = tripEstimate.get("location") or "출장지"
            normalRate = tripEstimate.get("dailyRateNormal")
            cautionRate = tripEstimate.get("dailyRateCaution")
            appliedRate = normalRate or cautionRate

            if not tripEstimate.get("evidenceOk"):
                lines.append(f"결론: {location} 출장 수당 금액을 문서 근거에서 확인하지 못했습니다.")
            else:
                if normalRate and cautionRate:
                    lines.append(
                        f"결론: {location} 출장 수당은 정상 {internalFormatWon(normalRate)}, 주의 {internalFormatWon(cautionRate)}입니다."
                    )
                elif normalRate:
                    lines.append(f"결론: {location} 출장 수당은 {internalFormatWon(normalRate)}입니다.")
                else:
                    lines.append(f"결론: {location} 출장 수당 기준을 확인했습니다.")

            responseBlocks.append("trip_summary")

            # 계산/가정
            lines.append("")
            lines.append("계산/가정:")
            if assumptionScenarios:
                for scenario in assumptionScenarios:
                    lines.append(f"- {scenario.get('name')}: {scenario.get('description')}")
            else:
                tripDays = (state.get("payrollSlots") or {}).get("trip", {}).get("days")
                if isinstance(tripDays, (int, float)) and int(tripDays) > 0:
                    lines.append(f"- 제공된 기간: {int(tripDays)}일 기준")
                else:
                    lines.append("- 일정 정보가 부족하여 합산 계산은 생략했습니다.")

            # 상세 내역 표
            lines.append("")
            lines.append("상세 내역:")
            tableLines = ["| 시나리오 | 출장수당 | 합산 월 세전 | 합산 월 세후(범위) |", "| --- | --- | --- | --- |"]
            if appliedRate:
                if assumptionScenarios:
                    for scenario in assumptionScenarios:
                        days = int(scenario.get("days") or 0)
                        totalTrip = appliedRate * days
                        grossMin = aggregatedEstimate.get("grossMin")
                        grossMax = aggregatedEstimate.get("grossMax")
                        netMin = aggregatedEstimate.get("netMin")
                        netMax = aggregatedEstimate.get("netMax")
                        grossRange = internalFormatRange(grossMin, grossMax)
                        netRange = internalFormatRange(netMin, netMax)
                        tableLines.append(
                            f"| {scenario.get('name')} | {internalFormatWon(totalTrip)} | {grossRange} | {netRange} |"
                        )
                else:
                    tripDays = (state.get("payrollSlots") or {}).get("trip", {}).get("days")
                    if isinstance(tripDays, (int, float)) and int(tripDays) > 0:
                        totalTrip = appliedRate * int(tripDays)
                        grossRange = internalFormatRange(
                            aggregatedEstimate.get("grossMin"), aggregatedEstimate.get("grossMax")
                        )
                        netRange = internalFormatRange(aggregatedEstimate.get("netMin"), aggregatedEstimate.get("netMax"))
                        tableLines.append(
                            f"| 제공된 기간 | {internalFormatWon(totalTrip)} | {grossRange} | {netRange} |"
                        )
                    else:
                        tableLines.append("| - | - | - | - |")
            else:
                tableLines.append("| - | - | - | - |")
            lines.extend(tableLines)

            # 근거
            lines.append("")
            lines.append("근거:")
            evidenceLines = internalBuildEvidenceLines(tripEstimate)
            if evidenceLines:
                lines.extend(evidenceLines)
            else:
                lines.append("- 확인 불가 (근거 부족)")

            # 정확하게 하려면
            lines.append("")
            lines.append("정확하게 하려면:")
            lines.append("- 출장 기간(예: 2/1~2/15 또는 4박5일)")
            if not payrollEstimate.get("monthlyGross"):
                lines.append("- 연봉 또는 월급(세전)")
            lines.append("- 근무일 기준(달력일/영업일)")

        elif intentType == "PAYROLL":
            payrollEstimate = state.get("payrollEstimate") or {}
            if not payrollEstimate.get("monthlyGross"):
                lines.append("결론: 연봉/월급 정보가 부족해 급여 추정을 계산할 수 없습니다.")
                lines.append("")
                lines.append("정확하게 하려면:")
                lines.append("- 연봉 또는 월급(세전)")
                lines.append("- 월 공제액 힌트(대략)")
            else:
                lines.append("결론: 요청하신 월급 추정 결과입니다.")
                lines.append("")
                lines.append("계산/가정:")
                lines.append("- 공제 조건이 없어서 범위로 추정했습니다.")
                lines.append("")
                lines.append("상세 내역:")
                lines.append("| 항목 | 금액 |")
                lines.append("| --- | --- |")
                lines.append(f"| 월 세전 | {internalFormatWon(int(payrollEstimate.get('monthlyGross')))} |")
                lines.append(
                    f"| 월 세후(범위) | {internalFormatRange(payrollEstimate.get('monthlyNetLow'), payrollEstimate.get('monthlyNetHigh'))} |"
                )
                lines.append("")
                lines.append("근거:")
                lines.append("- 내부 계산 로직(연봉/월급 기준 추정)")
                lines.append("")
                lines.append("정확하게 하려면:")
                lines.append("- 월 공제액 힌트(대략)")

            responseBlocks.append("payroll_summary")

        elif intentType in ["FLEXIBLE_WORK", "WELFARE", "POLICY"]:
            ragAnswer = state.get("ragAnswer", "").strip()
            summaryText = ragAnswer or "관련 규정 요약을 찾지 못했습니다."
            lines.append("결론:")
            lines.append(summaryText.splitlines()[0] if summaryText else "관련 규정 요약을 찾지 못했습니다.")
            lines.append("")
            lines.append("계산/가정:")
            lines.append("- 해당 없음")
            lines.append("")
            lines.append("상세 내역:")
            lines.append(summaryText)
            lines.append("")
            lines.append("근거:")
            if "근거:" in summaryText:
                lines.append("- 위 내용의 근거 항목 참고")
            else:
                lines.append("- 근거 정보 없음")
            lines.append("")
            lines.append("정확하게 하려면:")
            lines.append("- 적용 대상(팀/직무/근무지)을 알려주세요.")
            responseBlocks.append("rag_summary")

        elif intentType == "SMALL_TALK":
            lines.append(state.get("answerDraft", "").strip())
            responseBlocks.append("small_talk")

        else:
            lines.append("결론: 질문 의도를 정확히 파악하지 못했습니다.")
            lines.append("")
            lines.append("정확하게 하려면:")
            lines.append("- 어떤 항목을 알고 싶은지 알려주세요. (출장비/급여/규정 등)")
            responseBlocks.append("fallback")

        # 중복 블록 억제
        if lastBlocks and responseBlocks and responseBlocks == lastBlocks and intentType not in ["PAYROLL", "TRIP_COST"]:
            logger.info(f"[ResponseComposerNode] sessionId={sessionId} suppressed duplicate blocks")
            return {"answerDraft": "같은 내용이 반복될 수 있어 간단히 정리했어요. 다른 질문을 알려주세요.", "responseBlocks": responseBlocks}

        logger.info(f"[ResponseComposerNode] sessionId={sessionId} blocks={responseBlocks}")

        return {"answerDraft": "\n".join([line for line in lines if line is not None]), "responseBlocks": responseBlocks}
