# from __future__ import annotations
#
# import re
# from pathlib import Path
# from typing import Dict, Any, List, Optional, Tuple
#
# from application.graph.GraphState import GraphState
#
#
# def internalFormatWon(n: int) -> str:
#     return f"{n:,}원"
#
#
# def internalRoundWon(n: float, unit: int = 1000) -> int:
#     if unit <= 0:
#         return int(n)
#     return int(round(n / unit) * unit)
#
#
# def internalDetectIntent(q: str) -> Dict[str, bool]:
#     qLower = (q or "").lower()
#     askNet = ("세후" in q) or ("실수령" in q) or ("net" in qLower)
#     askGross = ("세전" in q) or ("gross" in qLower)
#     askMonthly = ("월" in q) or ("월급" in q)
#     askAnnual = ("연봉" in q)
#     mentionTrip = ("출장" in q) or ("출장비" in q) or ("일비" in q) or ("숙박" in q) or ("식대" in q)
#     return {
#         "askNet": askNet,
#         "askGross": askGross,
#         "askMonthly": askMonthly,
#         "askAnnual": askAnnual,
#         "mentionTrip": mentionTrip,
#     }
#
#
# def internalParseDigitAmounts(q: str) -> List[Tuple[float, Optional[str]]]:
#     # ex) 5,000 / 5000만원 / 5천 / 50,000,000원
#     pattern = re.compile(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(억|천만|백만|만|천|원|만원)?")
#     out: List[Tuple[float, Optional[str]]] = []
#     for m in pattern.finditer(q or ""):
#         numStr = m.group(1)
#         unit = m.group(2)
#         try:
#             num = float(numStr.replace(",", ""))
#         except Exception:
#             continue
#         if num == 0:
#             continue
#         out.append((num, unit))
#     return out
#
#
# def internalKoreanNumberToInt(text: str) -> Optional[int]:
#     """
#     한글 숫자 간단 파서 (예: 오천만원, 삼백이십만, 일억이천만 등)
#     - 지원: 일/이/삼/사/오/육/칠/팔/구, 십/백/천, 만/억
#     """
#     if not text:
#         return None
#
#     digitMap = {"영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
#     smallUnit = {"십": 10, "백": 100, "천": 1000}
#     bigUnit = {"만": 10000, "억": 100000000}
#
#     s = text.replace("원", "").strip()
#     if not s:
#         return None
#
#     total = 0
#     current = 0
#     temp = 0
#
#     for ch in s:
#         if ch in digitMap:
#             temp = digitMap[ch]
#         elif ch in smallUnit:
#             mul = smallUnit[ch]
#             if temp == 0:
#                 temp = 1
#             current += temp * mul
#             temp = 0
#         elif ch in bigUnit:
#             mul = bigUnit[ch]
#             current += temp
#             temp = 0
#             if current == 0:
#                 current = 1
#             total += current * mul
#             current = 0
#         else:
#             # 숫자 관련 아닌 글자는 중단 (만원 같은 경우 만 처리됨)
#             continue
#
#     current += temp
#     total += current
#     return total if total > 0 else None
#
#
# def internalExtractHangulAmount(q: str) -> Optional[int]:
#     # 흔한 케이스만: "오천만원", "삼천만", "일억" 등
#     m = re.search(r"([일이삼사오육칠팔구십백천만억영]+)\s*원?", q or "")
#     if not m:
#         return None
#     return internalKoreanNumberToInt(m.group(1))
#
#
# def internalInferAnnualGross(q: str) -> Optional[int]:
#     """
#     연봉을 최대한 안전하게 추정
#     - '연봉 5000' → 보통 5000만원으로 말하는 경우가 많으니 50,000,000원 처리
#     - '5000만원' / '50,000,000원' 등 명시 단위는 그대로
#     - 한글 '오천만원'도 처리
#     """
#     intent = internalDetectIntent(q)
#
#     # 1) 한글 금액 우선
#     hangulVal = internalExtractHangulAmount(q)
#     if hangulVal:
#         # '오천만원'은 파서에서 50,000,000처럼 나옴
#         # 단, '오천'만 잡히는 등 애매하면 다음 단계에서 보완
#         return hangulVal
#
#     # 2) 숫자+단위
#     candidates = internalParseDigitAmounts(q)
#     if not candidates:
#         return None
#
#     bestWon: Optional[int] = None
#     for num, unit in candidates:
#         won: Optional[int] = None
#         if unit == "원":
#             won = int(num)
#         elif unit == "만원" or unit == "만":
#             won = int(num * 10_000)
#         elif unit == "천":
#             # '5천'이 연봉 문맥이면 5천만원일 때가 많음(=50,000,000)
#             # 너무 공격적으로 해석하지 않기 위해 '연봉' 있을 때만 '천만원' 취급
#             if intent["askAnnual"] or ("연봉" in q):
#                 won = int(num * 10_000_000)  # 천만원
#             else:
#                 won = int(num * 1000)
#         elif unit == "백만":
#             won = int(num * 1_000_000)
#         elif unit == "천만":
#             won = int(num * 10_000_000)
#         elif unit == "억":
#             won = int(num * 100_000_000)
#         else:
#             # 단위 미기재: 연봉 문맥이면 '만원' 관행 처리(5000→5000만원)
#             if intent["askAnnual"] or ("연봉" in q):
#                 # 5000 같은 값은 대개 만원 단위
#                 if 500 <= num <= 50_000:
#                     won = int(num * 10_000)
#             else:
#                 # 월급 문맥이면 그냥 숫자만으론 해석 불가
#                 won = None
#
#         if won is None:
#             continue
#
#         # "연봉"이면 너무 작은 값은 배제
#         if intent["askAnnual"] or ("연봉" in q):
#             if won < 10_000_000:
#                 continue
#
#         if bestWon is None or won > bestWon:
#             bestWon = won
#
#     return bestWon
#
#
# def internalExtractTripDays(q: str) -> Optional[int]:
#     # 3박4일 → 4일로
#     m = re.search(r"(\d+)\s*박\s*(\d+)\s*일", q or "")
#     if m:
#         try:
#             return int(m.group(2))
#         except Exception:
#             pass
#
#     # 5일 / 7일
#     m = re.search(r"(\d+)\s*일", q or "")
#     if m:
#         try:
#             d = int(m.group(1))
#             if 1 <= d <= 60:
#                 return d
#         except Exception:
#             pass
#     return None
#
#
# def internalExtractWonHintsFromContext(context: str) -> List[Dict[str, Any]]:
#     """
#     ragContext에서 'xx원' 숫자들을 뽑고, 근처 단어로 태깅(식대/숙박 등)
#     """
#     if not context:
#         return []
#
#     hits: List[Dict[str, Any]] = []
#     for m in re.finditer(r"(\d{1,3}(?:,\d{3})+|\d+)\s*원", context):
#         raw = m.group(1).replace(",", "")
#         try:
#             won = int(raw)
#         except Exception:
#             continue
#         start = max(0, m.start() - 14)
#         end = min(len(context), m.end() + 14)
#         window = context[start:end]
#
#         tag = "기타"
#         if any(k in window for k in ["중식", "식대", "조식", "석식", "야근", "식비"]):
#             tag = "식대"
#         elif any(k in window for k in ["숙박", "숙소"]):
#             tag = "숙박"
#         elif any(k in window for k in ["교통", "택시", "철도", "버스"]):
#             tag = "교통"
#         elif any(k in window for k in ["일비", "수당"]):
#             tag = "일비/수당"
#
#         hits.append({"won": won, "tag": tag, "window": window.strip()})
#
#     # 중복/정렬(큰 금액 우선)
#     hits.sort(key=lambda x: x["won"], reverse=True)
#     return hits[:20]
#
#
# def internalFormatSourcesMini(sources: List[Dict[str, Any]], limit: int = 5) -> str:
#     seen = set()
#     out: List[str] = []
#     for s in sources or []:
#         src = str(s.get("source") or "").strip()
#         page = s.get("page", None)
#         if not src:
#             continue
#         key = (src, page)
#         if key in seen:
#             continue
#         seen.add(key)
#         out.append(f"{Path(src).name} p.{page}")
#         if len(out) >= limit:
#             break
#     return " / ".join(out)
#
#
# class GeneratePayrollStubNode:
#     def run(self, state: GraphState) -> Dict:
#         q = state.get("userQuestion", "")
#         routeType = state.get("routeType", "RAG_ONLY")
#         context = (state.get("ragContext") or "").strip()
#         sources = state.get("sources") or []
#
#         intent = internalDetectIntent(q)
#
#         annualGross = internalInferAnnualGross(q)
#         if not annualGross:
#             # 금액이 없으면: 무엇이 필요한지 바로 요구
#             draft = (
#                 "급여 계산을 하려면 기준 금액이 필요해.\n"
#                 "- 예: 연봉 5000(만원) / 연봉 50,000,000원 / 월급 350만원 등\n"
#                 "그리고 '세전/세후' 중 어떤 기준인지도 알려주면 정확해져."
#             )
#             return {"answerDraft": draft, "payrollSlots": {"annualGross": None, "routeType": routeType}}
#
#         monthlyGross = annualGross / 12.0
#
#         # 한국 실무에서 공제(세금+4대보험)가 케이스별로 커서 "범위"로 제공
#         # (정확 계산은 부양가족/비과세/공제액 필요)
#         netHigh = monthlyGross * 0.92  # 공제 8% 가정(상대적으로 공제 적은 케이스)
#         netLow = monthlyGross * 0.88   # 공제 12% 가정(상대적으로 공제 큰 케이스)
#
#         monthlyGrossR = internalRoundWon(monthlyGross, 1000)
#         netLowR = internalRoundWon(netLow, 1000)
#         netHighR = internalRoundWon(netHigh, 1000)
#
#         lines: List[str] = []
#         lines.append("급여(추정) 계산 결과야. (정확 계산은 공제조건 필요)")
#         lines.append("")
#         lines.append(f"- 입력 해석: 연봉 {internalFormatWon(annualGross)}")
#         lines.append(f"- 월 세전(추정): {internalFormatWon(monthlyGrossR)}")
#
#         if intent["askNet"] and not intent["askGross"]:
#             lines.append(f"- 월 세후(추정 범위): {internalFormatWon(netLowR)} ~ {internalFormatWon(netHighR)}")
#         elif intent["askGross"] and not intent["askNet"]:
#             lines.append("- 요청이 세전 기준이면 위 ‘월 세전’이 기준이야.")
#         else:
#             lines.append(f"- 월 세후(추정 범위): {internalFormatWon(netLowR)} ~ {internalFormatWon(netHighR)}")
#
#         # 출장비 합산(PAYROLL_TRIP일 때, ragContext에서 힌트 추출)
#         tripLines: List[str] = []
#         if routeType == "PAYROLL_TRIP":
#             wonHints = internalExtractWonHintsFromContext(context)
#             days = internalExtractTripDays(q)
#
#             if wonHints:
#                 # 태그별로 대표값(최대) 뽑기
#                 bestByTag: Dict[str, int] = {}
#                 for h in wonHints:
#                     tag = h["tag"]
#                     bestByTag[tag] = max(bestByTag.get(tag, 0), int(h["won"]))
#
#                 tripLines.append("")
#                 tripLines.append("출장비(근거에서 금액 힌트 추출)")
#                 for tag in ["일비/수당", "식대", "숙박", "교통", "기타"]:
#                     if tag in bestByTag:
#                         tripLines.append(f"- {tag} 관련 금액 후보: {internalFormatWon(bestByTag[tag])}")
#
#                 if days and ("식대" in bestByTag or "일비/수당" in bestByTag):
#                     # '상한치' 관점으로 단순 합산(정책이 실비/한도일 수 있어 최대치로만)
#                     daily = 0
#                     if "일비/수당" in bestByTag:
#                         daily = max(daily, bestByTag["일비/수당"])
#                     if "식대" in bestByTag:
#                         daily = max(daily, bestByTag["식대"])
#                     estTripMax = internalRoundWon(daily * days, 1000)
#                     tripLines.append(f"- 질문에서 추정한 출장기간: {days}일")
#                     tripLines.append(f"- (단순 상한 추정) 출장비 최대치 예시: 약 {internalFormatWon(estTripMax)}")
#                     totalLow = internalRoundWon(netLow + estTripMax, 1000)
#                     totalHigh = internalRoundWon(netHigh + estTripMax, 1000)
#                     tripLines.append(f"- 세후+출장비(상한) 합산 예시: {internalFormatWon(totalLow)} ~ {internalFormatWon(totalHigh)}")
#                 else:
#                     tripLines.append("- 출장 기간(예: 3박4일/5일)과 지역/등급이 있으면 합산 추정이 더 정확해져.")
#             else:
#                 tripLines.append("")
#                 tripLines.append("출장비 합산을 하려면 ‘출장비 지급 규정’ 근거가 더 필요해. (현재 근거에서 금액 힌트를 못 찾았어)")
#
#         # 근거 표시
#         srcMini = internalFormatSourcesMini(sources, limit=5)
#         if routeType == "PAYROLL_TRIP" and srcMini:
#             tripLines.append("")
#             tripLines.append(f"근거: {srcMini}")
#
#         # 마무리(정확 계산용 질문)
#         lines.append("")
#         lines.append("정확 계산에 필요한 정보(있으면 알려줘)")
#         lines.append("- 부양가족 수, 비과세(식대/차량유지비 등), 국민연금/건보 기준, 연말정산/세액공제 여부")
#         if routeType == "PAYROLL_TRIP":
#             lines.append("- 출장기간(일수/박수), 지역/등급, 숙박 제공 여부, 교통(실비/한도)")
#
#         answer = "\n".join(lines + tripLines)
#
#         return {
#             "answerDraft": answer,
#             "payrollSlots": {
#                 "routeType": routeType,
#                 "annualGross": annualGross,
#                 "monthlyGross": monthlyGrossR,
#                 "netLow": netLowR,
#                 "netHigh": netHighR,
#             },
#         }

from __future__ import annotations

import re
from typing import Dict, Any, Optional, Tuple, List

from application.graph.GraphState import GraphState


def internalFormatWon(n: int) -> str:
    return f"{n:,}원"


def internalRoundWon(n: float, unit: int = 1000) -> int:
    if unit <= 0:
        return int(n)
    return int(round(n / unit) * unit)


def internalDetectAskNet(q: str) -> bool:
    qLower = (q or "").lower()
    return ("세후" in q) or ("실수령" in q) or ("net" in qLower)


def internalDetectMentionTrip(q: str) -> bool:
    return any(k in (q or "") for k in ["출장", "출장비", "일비", "숙박", "식대", "교통"])


def internalParseAnnualFromCompositeNumeric(q: str) -> Optional[int]:
    """
    숫자 조합 케이스:
    - "연봉 3천 550만원" -> 3,550만원
    - "연봉 3550만원" -> 3,550만원
    - "3,550만원" -> 3,550만원
    - "50,000,000원" -> 그대로
    """
    text = (q or "").replace(",", "").strip()

    # 1) 3천 550만원
    m = re.search(r"(?:연봉\s*)?(\d+)\s*천\s*(\d+)\s*만\s*원?", text)
    if m:
        a = int(m.group(1))
        b = int(m.group(2))
        man = a * 1000 + b  # 만원 단위
        return man * 10_000

    # 2) 3550만원
    m = re.search(r"(?:연봉\s*)?(\d{3,5})\s*만\s*원?", text)
    if m:
        man = int(m.group(1))
        return man * 10_000

    # 3) 50,000,000원 형태(이미 comma 제거됨)
    m = re.search(r"(?:연봉\s*)?(\d{7,12})\s*원", text)
    if m:
        return int(m.group(1))

    return None


def internalKoreanNumberToInt(text: str) -> Optional[int]:
    """
    한글 숫자 파서 (단, 단위가 포함된 '금액 표현'에서만 호출될 것)
    """
    digitMap = {"영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
    smallUnit = {"십": 10, "백": 100, "천": 1000}
    bigUnit = {"만": 10000, "억": 100000000}

    s = (text or "").strip()
    if not s:
        return None

    total = 0
    current = 0
    temp = 0

    for ch in s:
        if ch in digitMap:
            temp = digitMap[ch]
        elif ch in smallUnit:
            mul = smallUnit[ch]
            if temp == 0:
                temp = 1
            current += temp * mul
            temp = 0
        elif ch in bigUnit:
            mul = bigUnit[ch]
            current += temp
            temp = 0
            if current == 0:
                current = 1
            total += current * mul
            current = 0
        else:
            # 한글 숫자/단위가 아닌 문자는 무시
            continue

    current += temp
    total += current
    return total if total > 0 else None


def internalParseAnnualFromHangul(q: str) -> Optional[int]:
    """
    한글 금액은 반드시 단위(억/만/원/만원)가 있는 경우만 금액으로 취급한다.
    => 조사 '이' 같은 걸 2로 오인하는 버그 방지
    """
    text = (q or "").strip()

    # 예: "삼천오백오십만원", "오천만원", "일억"
    m = re.search(r"([일이삼사오육칠팔구영십백천만억]+)\s*(만원|만|억|원)", text)
    if not m:
        return None

    core = m.group(1)
    unit = m.group(2)

    val = internalKoreanNumberToInt(core)
    if not val:
        return None

    if unit == "억":
        # core에서 억이 이미 처리됐을 수 있으나, 안전하게 '억' 단독 케이스 보정
        return val
    if unit in ["만", "만원"]:
        # '삼천오백오십' -> 3550(만) -> 35,500,000원
        # internalKoreanNumberToInt는 '만' 단위까지 처리할 수 있지만
        # 여기서는 unit이 '만/만원'으로 끝난 케이스도 커버
        # core에 '만'이 없으면 만원 단위로 해석해야 함
        if "만" not in core and "억" not in core:
            return val * 10_000
        return val
    if unit == "원":
        # core에 만/억이 없으면 '원' 단위로 해석
        if "만" not in core and "억" not in core:
            return val
        return val

    return None


def internalInferAnnualGross(q: str, history: List[Dict[str, str]]) -> Optional[int]:
    """
    연봉 추정:
    1) 조합 숫자(3천 550만원 등)
    2) 한글 금액(오천만원 등)
    3) "연봉 5000" 관행(=5000만원) - 단 '연봉' 단어가 있을 때만
    """
    # 1) composite numeric
    v = internalParseAnnualFromCompositeNumeric(q)
    if v:
        return v

    # 2) hangul amount with unit
    v = internalParseAnnualFromHangul(q)
    if v:
        return v

    # 3) 관행: "연봉 5000" -> 5000만원
    text = (q or "").replace(",", "").strip()
    if "연봉" in text:
        m = re.search(r"연봉\s*(\d{3,5})(?!\d)\b", text)
        if m:
            man = int(m.group(1))
            return man * 10_000

    # 4) 아무것도 못 찾으면 None
    return None


class GeneratePayrollStubNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history", []) or []
        routeType = state.get("routeType", "RAG_ONLY")

        annualGross = internalInferAnnualGross(q, history)
        if not annualGross:
            # ✅ 0원 찍지 말고 안내로 종료
            hint = "연봉/월급 기준 금액을 알려줘. 예) '연봉 3550만원', '연봉 50,000,000원', '월급 350만원'"
            if internalDetectMentionTrip(q) or routeType == "PAYROLL_TRIP":
                hint += " + 출장 기간(예: 5일/3박4일)도 있으면 출장비 합산까지 가능해."
            return {"answerDraft": hint}

        monthlyGross = annualGross / 12.0
        monthlyGrossR = internalRoundWon(monthlyGross, 1000)

        # 공제율은 케이스가 커서 범위로
        netHigh = internalRoundWon(monthlyGross * 0.92, 1000)
        netLow = internalRoundWon(monthlyGross * 0.88, 1000)

        askNet = internalDetectAskNet(q)

        lines = []
        lines.append("급여(추정) 계산 결과야. (정확 계산은 공제조건 필요)")
        lines.append("")
        lines.append(f"- 입력 해석: 연봉 {internalFormatWon(annualGross)}")
        lines.append(f"- 월 세전(추정): {internalFormatWon(monthlyGrossR)}")
        if askNet:
            lines.append(f"- 월 세후(추정 범위): {internalFormatWon(netLow)} ~ {internalFormatWon(netHigh)}")
        else:
            lines.append(f"- 월 세후(추정 범위): {internalFormatWon(netLow)} ~ {internalFormatWon(netHigh)}")

        lines.append("")
        lines.append("정확 계산에 필요한 정보(있으면 알려줘)")
        lines.append("- 부양가족 수, 비과세(식대/차량유지비 등), 국민연금/건보 기준, 연말정산/세액공제 여부")

        # (출장 합산 계산은 다음 슬라이스에서 “정확 계산”으로 올리자)
        if routeType == "PAYROLL_TRIP" or internalDetectMentionTrip(q):
            lines.append("- 출장기간(일수/박수), 지역/등급, 숙박 제공 여부, 교통(실비/한도)")

        return {"answerDraft": "\n".join(lines)}
