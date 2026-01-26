import os
import json
import re
import logging
from typing import Dict, Any, Optional

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

from application.graph.GraphState import GraphState
from application.nodes.intent_utils import TRIP_KEYWORDS

logger = logging.getLogger("SlotExtractNode")


def internalStripJson(text: str) -> Optional[str]:
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?", "", t).strip()
    t = re.sub(r"```$", "", t).strip()
    m = re.search(r"\{[\s\S]*\}", t)
    return m.group(0) if m else None


def internalMergeSlots(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base or {})
    for k, v in (patch or {}).items():
        if v is None:
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out.get(k) or {})
            for kk, vv in v.items():
                if vv is None:
                    continue
                merged[kk] = vv
            out[k] = merged
        else:
            out[k] = v
    return out


def internalExtractSalaryContext(history: list[dict]) -> Optional[str]:
    for item in reversed(history or []):
        if str(item.get("role") or "") != "assistant":
            continue
        content = str(item.get("content") or "")
        if "연봉" in content:
            return "annual"
        if "월급" in content:
            return "monthly"
    return None


def internalParseUnitAmount(raw: str) -> Optional[int]:
    cleaned = (raw or "").replace(",", "").strip()
    m = re.fullmatch(r"(\d+)\s*(천만원|만원|원)?", cleaned)
    if not m:
        return None
    value = int(m.group(1))
    unit = m.group(2)
    if unit == "천만원":
        return value * 10_000_000
    if unit == "만원":
        return value * 10_000
    if unit == "원":
        return value
    if value >= 1_000_000:
        return value
    return value * 10_000


def internalInferNumericSalary(q: str, history: list[dict]) -> Optional[tuple[str, int]]:
    if re.search(r"(연봉|월급|급여)", q or ""):
        return None
    m = re.fullmatch(r"\D*(\d[\d,]*)\s*(천만원|만원|원)?\D*", (q or "").strip())
    if not m:
        return None
    context = internalExtractSalaryContext(history)
    if not context:
        return None
    amount = internalParseUnitAmount(f"{m.group(1)}{m.group(2) or ''}")
    if not amount:
        return None
    return (context, amount)


def internalIsReasonableTripDays(value: int) -> bool:
    return 1 <= value <= 366


def internalRegexFallback(
    q: str,
    baseSlots: Dict[str, Any],
    forceTrip: bool = False,
    history: Optional[list[dict]] = None,
) -> Dict[str, Any]:
    patch: Dict[str, Any] = {}
    txt = (q or "").replace(",", "")

    if any(k in (q or "") for k in ["국민연금", "건보", "건강보험", "보험", "연금", "공제"]):
        m = re.search(r"(\d+)\s*만\s*원", txt)
        if m:
            patch["monthlyDeductionHintWon"] = int(m.group(1)) * 10_000

    if "연봉" in (q or ""):
        m = re.search(r"연봉\s*(\d+)\s*천\s*(\d+)\s*만\s*원", txt)
        if m:
            man = int(m.group(1)) * 1000 + int(m.group(2))
            patch["annualGrossWon"] = man * 10_000
        else:
            m = re.search(r"연봉\s*(\d{3,5})\s*만\s*원", txt)
            if m:
                patch["annualGrossWon"] = int(m.group(1)) * 10_000
            else:
                m = re.search(r"연봉\s*(\d{3,5})", txt)
                if m:
                    patch["annualGrossWon"] = int(m.group(1)) * 10_000
    if "월급" in (q or ""):
        m = re.search(r"월급\s*(\d+)\s*만\s*원", txt)
        if m:
            patch["monthlyGrossWon"] = int(m.group(1)) * 10_000

    m = re.search(r"부양가족\s*(\d+)\s*명", q or "")
    if m:
        patch["dependents"] = int(m.group(1))

    qLower = (q or "").lower()
    if "세후" in q or "실수령" in q or "net" in qLower:
        patch["askNet"] = True
    if "세전" in q or "gross" in qLower:
        patch["askGross"] = True

    m = re.search(r"(일비|출장\s*수당|출장수당|사이트비)\s*(\d+)\s*만\s*원", txt)
    if m:
        patch["tripDailyRateWon"] = int(m.group(2)) * 10_000
    else:
        m = re.search(r"(일비|출장\s*수당|출장수당|사이트비)\s*(\d[\d,]*)\s*원", txt)
        if m:
            patch["tripDailyRateWon"] = int(m.group(2).replace(",", ""))

    hasTripKeyword = any(k in (q or "") for k in TRIP_KEYWORDS)
    if hasTripKeyword or forceTrip or isinstance(baseSlots.get("trip"), dict):
        trip = baseSlots.get("trip") if isinstance(baseSlots.get("trip"), dict) else {}
        trip = dict(trip or {})
        if not trip.get("location"):
            m = re.search(r"([가-힣]{2,})\s*로\s*출장", q or "")
            if not m:
                m = re.search(r"([가-힣]{2,})\s*출장", q or "")
            if not m:
                m = re.search(r"([가-힣]{2,})\s*(?:으로|로)\s*(?:가|가게|가면|가요|간다|간다고|갈)\b", q or "")
            if m:
                trip["location"] = m.group(1)

        m = re.search(r"(\d+)\s*주", q or "")
        if m:
            days = int(m.group(1)) * 7
            if internalIsReasonableTripDays(days):
                trip["days"] = days

        m = re.search(r"(\d+)\s*일", q or "")
        if m:
            days = int(m.group(1))
            if internalIsReasonableTripDays(days):
                trip["days"] = days

        m = re.search(r"(\d+)\s*박", q or "")
        if m:
            nights = int(m.group(1))
            if internalIsReasonableTripDays(nights):
                trip["nights"] = nights

    if trip:
        patch["trip"] = trip

    if not any(k in patch for k in ["annualGrossWon", "monthlyGrossWon"]):
        inferred = internalInferNumericSalary(q, history or [])
        if inferred:
            field, amount = inferred
            if field == "annual":
                patch["annualGrossWon"] = amount
            else:
                patch["monthlyGrossWon"] = amount

    return internalMergeSlots(baseSlots, patch)


class SlotExtractNode:
    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history") or []
        baseSlots: Dict[str, Any] = state.get("payrollSlots") or {}

        recent = history[-8:] if len(history) > 8 else history

        prompt = (
            "너는 급여/출장비 질문에서 필요한 값만 JSON으로 추출하는 파서다.\n"
            "반드시 JSON만 출력. 설명 금지.\n\n"
            "핵심 규칙:\n"
            "1) '10만원' 같은 공제/보험료는 절대 연봉으로 해석하지 마라.\n"
            "2) annualGrossWon은 '연봉/급여/월급' 문맥에서만 채워라.\n"
            "3) monthlyDeductionHintWon은 '공제/보험/연금' 문맥에서만 채워라.\n\n"
            "출력 JSON 스키마:\n"
            "{\n"
            "  \"annualGrossWon\": number|null,\n"
            "  \"monthlyGrossWon\": number|null,\n"
            "  \"askNet\": boolean|null,\n"
            "  \"askGross\": boolean|null,\n"
            "  \"dependents\": number|null,\n"
            "  \"monthlyDeductionHintWon\": number|null,\n"
            "  \"tripDailyRateWon\": number|null,\n"
            "  \"trip\": {\"location\": string|null, \"days\": number|null, \"nights\": number|null} | null,\n"
            "  \"confidence\": number,\n"
            "  \"notes\": string|null\n"
            "}\n\n"
            f"[기존 slots]\n{json.dumps(baseSlots, ensure_ascii=False)}\n\n"
            f"[최근 대화]\n{json.dumps(recent, ensure_ascii=False)}\n\n"
            f"[사용자 입력]\n{q}\n"
        )

        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=450,
                ),
            )

            raw = (resp.text or "").strip()
            jsonText = internalStripJson(raw)
            if not jsonText:
                merged = internalRegexFallback(q, baseSlots, history=history)
                return {"payrollSlots": merged, "slotExtractFailed": True, "slotsUpdated": True}

            data = json.loads(jsonText)
            if not isinstance(data, dict):
                merged = internalRegexFallback(q, baseSlots, history=history)
                return {"payrollSlots": merged, "slotExtractFailed": True, "slotsUpdated": True}

            confVal = 0.0
            try:
                confVal = float(data.get("confidence"))
            except Exception:
                confVal = 0.0

            merged = internalMergeSlots(baseSlots, data)
            if confVal < 0.45:
                merged = internalRegexFallback(q, merged, history=history)
                return {"payrollSlots": merged, "slotExtractLowConfidence": True, "slotsUpdated": True}

            return {"payrollSlots": merged, "slotExtractFailed": False, "slotsUpdated": True}

        except genaiErrors.ClientError as e:
            logger.warning(f"[SlotExtractNode] ClientError: {e}")
            merged = internalRegexFallback(q, baseSlots, history=history)
            return {"payrollSlots": merged, "slotExtractFailed": True, "slotsUpdated": True}
        except Exception as e:
            logger.exception(f"[SlotExtractNode] unexpected: {e}")
            merged = internalRegexFallback(q, baseSlots, history=history)
            return {"payrollSlots": merged, "slotExtractFailed": True, "slotsUpdated": True}
