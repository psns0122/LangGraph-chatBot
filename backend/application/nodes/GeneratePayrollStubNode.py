from typing import Dict, Any, Optional

from application.graph.GraphState import GraphState


def internalFormatWon(n: int) -> str:
    return f"{n:,}원"


def internalRoundWon(n: float, unit: int = 1000) -> int:
    if unit <= 0:
        return int(n)
    return int(round(n / unit) * unit)


class GeneratePayrollStubNode:
    def run(self, state: GraphState) -> Dict:
        slots: Dict[str, Any] = state.get("payrollSlots") or {}
        routeType = state.get("routeType", "RAG_ONLY")

        annual: Optional[int] = slots.get("annualGrossWon")
        monthly: Optional[int] = slots.get("monthlyGrossWon")

        askNet = bool(slots.get("askNet")) if slots.get("askNet") is not None else False
        askGross = bool(slots.get("askGross")) if slots.get("askGross") is not None else False
        dependents = slots.get("dependents")
        deductionHint = slots.get("monthlyDeductionHintWon")

        monthlyGross: Optional[int] = None
        if isinstance(monthly, (int, float)) and monthly and monthly > 50_000:
            monthlyGross = int(monthly)
        elif isinstance(annual, (int, float)) and annual and annual > 5_000_000:
            monthlyGross = int(round(float(annual) / 12.0))

        if not monthlyGross:
            draft = (
                "월급(세전/세후)을 계산하려면 기준 금액이 필요해.\n"
                "- 예: '연봉 3550만원', '월급 300만원'\n"
                "세후를 원하면 대략 공제액(4대보험+세금) 힌트가 있으면 더 정확해져."
            )
            return {"answerDraft": draft, "payrollSlots": slots}

        monthlyGrossR = internalRoundWon(monthlyGross, 1000)

        if isinstance(deductionHint, (int, float)) and 0 < float(deductionHint) < 2_000_000:
            net = internalRoundWon(monthlyGross - float(deductionHint), 1000)
            netLine = f"- 월 세후(추정): {internalFormatWon(net)}  (월 공제액 약 {internalFormatWon(int(deductionHint))} 가정)"
        else:
            netLow = internalRoundWon(monthlyGross * 0.88, 1000)
            netHigh = internalRoundWon(monthlyGross * 0.92, 1000)
            netLine = f"- 월 세후(추정 범위): {internalFormatWon(netLow)} ~ {internalFormatWon(netHigh)}"

        lines = []
        lines.append("급여(추정) 계산 결과야. (정확 계산은 공제조건 필요)")
        lines.append("")
        if isinstance(annual, (int, float)) and annual and annual > 5_000_000:
            lines.append(f"- 기준: 연봉 {internalFormatWon(int(annual))}")
        else:
            lines.append("- 기준: (월급 기준으로 계산)")

        lines.append(f"- 월 세전(추정): {internalFormatWon(monthlyGrossR)}")

        if askGross and not askNet:
            lines.append(netLine.replace("월 세후", "월 세후(참고)"))
        else:
            lines.append(netLine)

        if isinstance(dependents, (int, float)) and int(dependents) >= 0:
            lines.append(f"- 참고: 부양가족 {int(dependents)}명(정확 세후 계산 시 반영 가능)")

        if routeType == "PAYROLL_TRIP":
            lines.append("")
            lines.append("출장비 합산은 다음 단계에서(기간/등급/지역 + 규정 근거 기반) 확장 가능해.")

        return {"answerDraft": "\n".join(lines), "payrollSlots": slots}
