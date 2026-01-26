import os
import time
import logging
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

from application.graph.GraphState import GraphState
from application.nodes.GeneratePayrollStubNode import internalFormatWon, internalRoundWon

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

logger = logging.getLogger("SynthesizeAnswerNode")


def internalFormatSourcesMini(sources: List[Dict[str, Any]], limit: int = 5) -> List[str]:
    seen = set()
    out: List[str] = []
    for s in sources or []:
        src = str(s.get("source") or "").strip()
        page = s.get("page", None)
        if not src:
            continue
        key = (src, page)
        if key in seen:
            continue
        seen.add(key)
        out.append(f"{Path(src).name} p.{page}")
        if len(out) >= limit:
            break
    return out


class SynthesizeAnswerNode:
    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history") or []
        context = (state.get("ragContext") or "").strip()
        sources = state.get("sources") or []
        srcMini = internalFormatSourcesMini(sources, limit=5)
        payrollSlots = state.get("payrollSlots") or {}
        tripIntent = bool(state.get("tripIntent")) or bool(payrollSlots.get("trip"))
        trip = payrollSlots.get("trip") if isinstance(payrollSlots.get("trip"), dict) else {}
        tripLocation = (trip or {}).get("location")
        tripDays = (trip or {}).get("days")
        tripNights = (trip or {}).get("nights")
        annual: Optional[int] = payrollSlots.get("annualGrossWon")
        monthly: Optional[int] = payrollSlots.get("monthlyGrossWon")
        deductionHint = payrollSlots.get("monthlyDeductionHintWon")
        tripKeywords = ["출장", "출장비", "출장 수당", "출장수당", "일비", "여비", "숙박비", "교통비", "사이트비"]

        def internalHasTripKeyword(text: str) -> bool:
            return any(k in (text or "") for k in tripKeywords)

        def internalHasRecentTripIntent() -> bool:
            recent = history[-8:] if len(history) > 8 else history
            return any(internalHasTripKeyword(item.get("content", "")) for item in recent)

        askCombine = any(k in (q or "") for k in ["합산", "다음달", "실수령", "세후", "월급"]) or internalHasRecentTripIntent()
        askTripOnly = any(k in (q or "") for k in ["출장비", "출장 수당", "출장수당", "일비", "여비", "사이트비"])

        def internalBuildPayrollSummary() -> List[str]:
            monthlyGross: Optional[int] = None
            if isinstance(monthly, (int, float)) and monthly and monthly > 50_000:
                monthlyGross = int(monthly)
            elif isinstance(annual, (int, float)) and annual and annual > 5_000_000:
                monthlyGross = int(round(float(annual) / 12.0))

            if not monthlyGross:
                return []

            monthlyGrossR = internalRoundWon(monthlyGross, 1000)
            if isinstance(deductionHint, (int, float)) and 0 < float(deductionHint) < 2_000_000:
                net = internalRoundWon(monthlyGross - float(deductionHint), 1000)
                netLine = f"- 월 세후(추정): {internalFormatWon(net)}  (월 공제액 약 {internalFormatWon(int(deductionHint))} 가정)"
            else:
                netLow = internalRoundWon(monthlyGross * 0.88, 1000)
                netHigh = internalRoundWon(monthlyGross * 0.92, 1000)
                netLine = f"- 월 세후(추정 범위): {internalFormatWon(netLow)} ~ {internalFormatWon(netHigh)}"

            lines = ["급여(추정) 계산 결과야. (정확 계산은 공제조건 필요)"]
            if isinstance(annual, (int, float)) and annual and annual > 5_000_000:
                lines.append(f"- 기준: 연봉 {internalFormatWon(int(annual))}")
            else:
                lines.append("- 기준: (월급 기준으로 계산)")
            lines.append(f"- 월 세전(추정): {internalFormatWon(monthlyGrossR)}")
            lines.append(netLine)
            return lines

        def internalBuildTripFollowup() -> List[str]:
            if not tripIntent:
                return []

            needsTripInfo = not tripLocation or not (isinstance(tripDays, (int, float)) or isinstance(tripNights, (int, float)))
            needsPayroll = not (
                isinstance(monthly, (int, float)) and monthly and monthly > 50_000
            ) and not (
                isinstance(annual, (int, float)) and annual and annual > 5_000_000
            )

            if not (askCombine or not needsPayroll):
                return []

            if not (needsTripInfo or needsPayroll):
                return []

            lines: List[str] = ["추가로 알려주면 출장비 합산이나 다음달 실수령액 계산을 이어갈게."]
            if not tripLocation:
                lines.append("- 출장 지역 (예: 구미)")
            if not (isinstance(tripDays, (int, float)) or isinstance(tripNights, (int, float))):
                lines.append("- 출장 기간 (예: 3박 4일)")
            if needsPayroll:
                lines.append("- 연봉/월급(세전)")
                lines.append("- 월 공제액 힌트(대략)")
            return lines

        def internalParseTripRate() -> Optional[int]:
            if not (context and tripLocation):
                return None

            escaped = re.escape(str(tripLocation))
            patterns = [
                rf"{escaped}[^\n]*?정상[^\d]*?(\d[\d,]{2,})\s*원",
                rf"{escaped}[^\n]*?출장[^\d]*?(\d[\d,]{2,})\s*원",
                rf"{escaped}[^\n]*?(\d[\d,]{2,})\s*원",
            ]
            for pat in patterns:
                m = re.search(pat, context)
                if m:
                    return int(m.group(1).replace(",", ""))
            return None

        def internalBuildTripAndPayrollSummary() -> List[str]:
            if not tripIntent:
                return []
            if not (tripLocation and isinstance(tripDays, (int, float))):
                return []

            rate = internalParseTripRate()
            if not rate:
                return []

            days = int(tripDays)
            totalTrip = rate * days
            lines = [f"출장수당(추정): {internalFormatWon(rate)} × {days}일 = {internalFormatWon(totalTrip)}"]

            payrollSummary = internalBuildPayrollSummary()
            if payrollSummary:
                monthlyGross: Optional[int] = None
                if isinstance(monthly, (int, float)) and monthly and monthly > 50_000:
                    monthlyGross = int(monthly)
                elif isinstance(annual, (int, float)) and annual and annual > 5_000_000:
                    monthlyGross = int(round(float(annual) / 12.0))

                if monthlyGross:
                    grossCombined = internalRoundWon(monthlyGross + totalTrip, 1000)
                    lines.append(f"- 출장수당 합산 월 세전(추정): {internalFormatWon(grossCombined)}")

                    if isinstance(deductionHint, (int, float)) and 0 < float(deductionHint) < 2_000_000:
                        net = internalRoundWon(monthlyGross - float(deductionHint) + totalTrip, 1000)
                        lines.append(f"- 출장수당 합산 월 세후(추정): {internalFormatWon(net)}")
                    else:
                        netLow = internalRoundWon((monthlyGross * 0.88) + totalTrip, 1000)
                        netHigh = internalRoundWon((monthlyGross * 0.92) + totalTrip, 1000)
                        lines.append(f"- 출장수당 합산 월 세후(추정 범위): {internalFormatWon(netLow)} ~ {internalFormatWon(netHigh)}")

            return lines

        def internalBuildFallbackDraft(prefix: str) -> str:
            if not context:
                return (
                    f"{prefix}\n"
                    f"- 질문: {q}\n"
                    "- 자료에서 근거를 찾지 못했습니다. (PDF 적재/인덱스/라우팅 확인 필요)"
                )

            preview = context[:1200]
            srcLine = (" / ".join(srcMini)) if srcMini else "(출처 없음)"
            return (
                f"{prefix}\n\n"
                f"[질문]\n{q}\n\n"
                f"[근거 미리보기]\n{preview}\n\n"
                f"근거: {srcLine}"
            )

        # 근거가 없으면 LLM 호출 자체를 안 함
        if not context:
            return {"answerDraft": internalBuildFallbackDraft("자료에서 관련 근거를 찾지 못했습니다."), "synthesizeFailed": False}

        prompt = (
            "너는 사내 규정 챗봇이다.\n"
            "아래 [근거] 안에서만 답하되, 사람이 읽기 쉽게 짧게 정리해라.\n"
            "- 핵심 항목 3~6개 불릿\n"
            "- 질문이 '얼마'를 묻는 경우 금액/수당을 최우선으로 요약\n"
            "- 불필요한 일반 규정(항공/통신비 등)은 생략 가능\n"
            "- 마지막에 '근거:'로 파일명/페이지를 짧게(절대경로 금지)\n"
            "과장/추측 금지. 공손하게.\n\n"
            f"[질문]\n{q}\n\n"
            f"[근거]\n{context[:3500]}\n\n"
            f"[근거 후보]\n- " + "\n- ".join(srcMini) + "\n"
        )

        lastErr: Exception | None = None

        # 503 같은 서버 과부하는 1~2번만 짧게 재시도
        for attempt in range(2):
            try:
                resp = self.client.models.generate_content(
                    model=self.model,
                    contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        max_output_tokens=700,
                    ),
                )
                text = (resp.text or "").strip()
                if not text:
                    return {"answerDraft": internalBuildFallbackDraft("답변 생성에 실패해서 근거만 제공됩니다."), "synthesizeFailed": True}

                extraBlocks: List[str] = []
                tripAndPayrollSummary = internalBuildTripAndPayrollSummary()
                if tripAndPayrollSummary:
                    extraBlocks.append("\n".join(tripAndPayrollSummary))

                payrollSummary = internalBuildPayrollSummary()
                if payrollSummary and not tripAndPayrollSummary:
                    extraBlocks.append("\n".join(payrollSummary))

                tripFollowup = internalBuildTripFollowup()
                if tripFollowup:
                    extraBlocks.append("\n".join(tripFollowup))

                if askTripOnly and not (annual or monthly):
                    extraBlocks.append("연봉/월급을 알려주면 출장비 합산 월급도 계산해줄게.")

                if extraBlocks:
                    text = f"{text}\n\n" + "\n\n".join(extraBlocks)

                # ⚠️ 근거를 여기서 “또” 붙이면 중복되기 쉬움 → LLM이 이미 '근거:'를 쓰게 했으니, 여기서는 추가로 붙이지 않음
                return {"answerDraft": text, "synthesizeFailed": False}

            except genaiErrors.ClientError as e:
                # 429(RESOURCE_EXHAUSTED) = 쿼터 초과 → 500 던지지 말고 정상 응답으로 끝내기
                status = getattr(e, "status_code", None)
                msg = str(e)
                logger.warning(f"[SynthesizeAnswerNode] ClientError status={status} msg={msg}")

                if status == 429 or "RESOURCE_EXHAUSTED" in msg:
                    return {
                        "answerDraft": internalBuildFallbackDraft("API 토큰이 부족하여 문서 요약 서비스 제공이 어렵습니다.\n 내일 다시 시도해주시기 바랍니다."),
                        "synthesizeFailed": True,
                        "llmQuotaExceeded": True,
                    }

                # 그 외 4xx도 fallback
                return {"answerDraft": internalBuildFallbackDraft("LLM 호출이 거절되어 근거만 제공됩니다."), "synthesizeFailed": True}

            except genaiErrors.ServerError as e:
                # 503 overload → 짧게 재시도 후 fallback
                lastErr = e
                logger.warning(f"[SynthesizeAnswerNode] ServerError attempt={attempt+1} err={e}")
                time.sleep(0.6 * (attempt + 1))
                continue

            except Exception as e:
                lastErr = e
                logger.exception(f"[SynthesizeAnswerNode] unexpected error: {e}")
                break

        # 여기까지 오면(대부분 503 재시도 실패) fallback
        return {
            "answerDraft": internalBuildFallbackDraft(f"LLM 서버가 불안정해서(예: 503) 근거만 제공됩니다. err={type(lastErr).__name__ if lastErr else 'unknown'}"),
            "synthesizeFailed": True,
        }
