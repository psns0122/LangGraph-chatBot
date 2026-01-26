import re
from typing import Dict, Any, Optional

from application.graph.GraphState import GraphState
from application.nodes.intent_utils import looks_like_trip_detail, looks_like_trip_intent


def internalFormatWon(n: int) -> str:
    return f"{n:,}원"


def internalRoundWon(n: float, unit: int = 1000) -> int:
    if unit <= 0:
        return int(n)
    return int(round(n / unit) * unit)


class GeneratePayrollStubNode:
    def run(self, state: GraphState) -> Dict:
        slots: Dict[str, Any] = state.get("payrollSlots") or {}
        history = state.get("history") or []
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
        tripDailyRate = slots.get("tripDailyRateWon")
        tripIntent = bool(state.get("tripIntent"))
        qLower = (userQuestion or "").lower()
        hasTripIntent = tripIntent or looks_like_trip_intent(qLower) or looks_like_trip_detail(qLower)

        defaultMonthDays = 30
        defaultBusinessDays = 22

        if not monthlyGross:
            if trip or hasTripIntent:
                lines = []
                lines.append("출장비 계산을 하려면 출장 정보와 일비 기준이 필요합니다.")
                if tripLocation:
                    lines.append(f"- 출장 지역: {tripLocation} (확인)")
                else:
                    lines.append("- 출장 지역: (예: 구미)")

                if isinstance(tripDays, (int, float)) or isinstance(tripNights, (int, float)):
                    dayText = f"{int(tripDays)}일" if isinstance(tripDays, (int, float)) else "?일"
                    nightText = f"{int(tripNights)}박" if isinstance(tripNights, (int, float)) else "?박"
                    lines.append(f"- 출장 기간: {dayText} {nightText}")
                else:
                    lines.append(f"- 출장 기간: (없으면 기본값 {defaultMonthDays}일 기준 영업일로 계산)")

                lines.append("- 일비 기준 금액(예: 7만원)")
                lines.append("")
                lines.append("월급(세전/세후) 계산도 가능합니다. 연봉/월급과 공제액 힌트를 알려주시면 더 정확합니다.")
                return {"answerDraft": "\n".join(lines), "payrollSlots": slots}

            draft = (
                "월급(세전/세후)을 계산하려면 기준 금액이 필요합니다.\n"
                "- 예: '연봉 3550만원', '월급 300만원'\n"
                "세후 추정을 원하시면 대략 공제액(4대보험+세금) 힌트가 있으면 더 정확합니다."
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
        lines.append("급여(추정) 계산 결과입니다.")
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
            if not tripLocation:
                lines.append("출장비 계산을 위해 출장 지역을 알려주세요. (예: 구미)")
            else:
                if isinstance(tripDays, (int, float)):
                    dayCount = int(tripDays)
                elif isinstance(tripNights, (int, float)):
                    dayCount = int(tripNights) + 1
                else:
                    dayCount = defaultBusinessDays
                def internalExtractTripRate(text: str) -> Optional[int]:
                    if not text:
                        return None
                    m = re.search(r"(출장\s*수당|사이트비)[^\d]*(\d[\d,]*)\s*원", text)
                    if not m:
                        return None
                    return int(m.group(2).replace(",", ""))

                extractedDailyRate: Optional[int] = None
                if not (isinstance(tripDailyRate, (int, float)) and tripDailyRate > 0):
                    for entry in reversed(history[-8:]):
                        content = str(entry.get("content") or entry.get("answerDraft") or entry.get("answer") or "")
                        extractedDailyRate = internalExtractTripRate(content)
                        if extractedDailyRate:
                            break

                effectiveDailyRate = tripDailyRate if isinstance(tripDailyRate, (int, float)) and tripDailyRate > 0 else extractedDailyRate

                if isinstance(effectiveDailyRate, (int, float)) and effectiveDailyRate > 0:
                    tripDailyRateR = internalRoundWon(float(effectiveDailyRate), 1000)
                    tripTotal = internalRoundWon(tripDailyRateR * dayCount, 1000)
                    if extractedDailyRate and not tripDailyRate:
                        lines.append(f"- 일비 기준: 이전에 안내된 출장 수당 {internalFormatWon(int(tripDailyRateR))}")
                    lines.append(
                        f"- 출장수당(추정): {internalFormatWon(int(tripDailyRateR))} × {dayCount}영업일(30일 기준) = {internalFormatWon(int(tripTotal))}"
                    )
                    grossCombined = internalRoundWon(monthlyGross + tripTotal, 1000)
                    lines.append(f"- 출장수당 합산 월 세전(추정): {internalFormatWon(grossCombined)}")
                else:
                    lines.append(
                        f"- 계산 방식: {tripLocation} 기준 일비 × {dayCount}영업일(30일 기준)"
                    )
                    lines.append("- 일비 기준 금액을 알려주시면 바로 계산해 드립니다.")

        return {"answerDraft": "\n".join(lines), "payrollSlots": slots}
