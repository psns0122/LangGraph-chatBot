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
        userQuestion = state.get("userQuestion", "")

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

        trip = slots.get("trip") if isinstance(slots.get("trip"), dict) else {}
        tripLocation = (trip or {}).get("location")
        tripDays = (trip or {}).get("days")
        tripNights = (trip or {}).get("nights")
        tripIntent = bool(state.get("tripIntent"))
        hasTripIntent = tripIntent or any(
            k in (userQuestion or "") for k in ["출장", "출장비", "출장 수당", "출장수당", "일비", "여비", "숙박비", "교통비", "사이트비"]
        )

        if not monthlyGross:
            if trip or hasTripIntent:
                lines = []
                lines.append("출장비 계산을 하려면 규정(일비/숙박비/교통비)과 출장 정보가 필요해.")
                if tripLocation:
                    lines.append(f"- 출장 지역: {tripLocation} (확인)")
                else:
                    lines.append("- 출장 지역: (예: 구미)")

                if isinstance(tripDays, (int, float)) or isinstance(tripNights, (int, float)):
                    dayText = f"{int(tripDays)}일" if isinstance(tripDays, (int, float)) else "?일"
                    nightText = f"{int(tripNights)}박" if isinstance(tripNights, (int, float)) else "?박"
                    lines.append(f"- 출장 기간: {dayText} {nightText}")
                else:
                    lines.append("- 출장 기간: ?일 ?박")

                lines.append("- 직급/등급/숙박 기준: ?")
                lines.append("- 교통비 포함 여부: ?")
                lines.append("")
                lines.append("월급(세전/세후) 계산도 가능해. 연봉/월급과 공제액 힌트를 알려주면 더 정확해져.")
                return {"answerDraft": "\n".join(lines), "payrollSlots": slots}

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

        if routeType == "PAYROLL_TRIP" or trip or hasTripIntent:
            lines.append("")
            lines.append("출장비 계산을 하려면 규정(일비/숙박비/교통비)과 출장 정보가 필요해.")
            if tripLocation:
                lines.append(f"- 출장 지역: {tripLocation} (확인)")
            else:
                lines.append("- 출장 지역: (예: 구미)")

            if isinstance(tripDays, (int, float)) or isinstance(tripNights, (int, float)):
                dayText = f"{int(tripDays)}일" if isinstance(tripDays, (int, float)) else "?일"
                nightText = f"{int(tripNights)}박" if isinstance(tripNights, (int, float)) else "?박"
                lines.append(f"- 출장 기간: {dayText} {nightText}")
            else:
                lines.append("- 출장 기간: ?일 ?박")

            lines.append("- 직급/등급/숙박 기준: ?")
            lines.append("- 교통비 포함 여부: ?")

        return {"answerDraft": "\n".join(lines), "payrollSlots": slots}
