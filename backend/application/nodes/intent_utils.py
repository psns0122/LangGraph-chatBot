from __future__ import annotations

import re
from typing import Iterable

TRIP_KEYWORDS = ["출장", "출장비", "출장 수당", "출장수당", "일비", "여비", "숙박비", "교통비", "사이트비"]
PAYROLL_KEYWORDS = ["연봉", "월급", "급여", "세전", "세후", "실수령", "공제", "국민연금", "건보", "보험"]
POLICY_KEYWORDS = ["규정", "정책", "매뉴얼", "복리후생", "취업규칙", "보안", "교육", "법인카드", "경비", "카드"]
SITE_FEE_KEYWORDS = ["사이트비"]
CHAT_HINTS = ["안녕", "안녕하세요", "하이", "고마워", "감사", "심심", "잡담", "뭐해", "농담", "재밌는"]


def normalize_text(text: str) -> str:
    normalized = (text or "").strip().lower()
    return normalized.replace("우러급", "월급").replace("우월급", "월급")


def contains_any(text: str, keywords: Iterable[str]) -> bool:
    return any(k in (text or "") for k in keywords)


def looks_like_trip_intent(text: str) -> bool:
    return contains_any(text, TRIP_KEYWORDS)


def looks_like_payroll_intent(text: str) -> bool:
    return contains_any(text, PAYROLL_KEYWORDS)


def looks_like_policy_intent(text: str) -> bool:
    return contains_any(text, POLICY_KEYWORDS)


def looks_like_site_fee(text: str) -> bool:
    return contains_any(text, SITE_FEE_KEYWORDS)


def looks_like_chat(text: str) -> bool:
    return contains_any(text, CHAT_HINTS)


def looks_like_trip_detail(text: str) -> bool:
    if re.search(r"\d+\s*박", text or ""):
        return True
    if re.search(r"\d+\s*일", text or ""):
        return True
    if re.search(r"\d+\s*주", text or ""):
        return True
    return False
