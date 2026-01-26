import os
import logging
import re
from typing import Dict, Optional

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

from application.graph.GraphState import GraphState

logger = logging.getLogger("SmallTalkNode")

WORDCHAIN_KEYWORDS = ["끝말잇기", "끝말", "끝말잇기해", "끝말 잇기"]
WORDCHAIN_WORDS = [
    "기차",
    "차표",
    "표정",
    "정답",
    "답장",
    "장미",
    "미소",
    "소금",
    "금빛",
    "빛깔",
    "깔끔",
    "끔찍",
    "찍기",
    "기린",
    "린스",
    "스위치",
    "치약",
    "약속",
    "속담",
    "담요",
    "요정",
    "정리",
    "리본",
    "본능",
    "능력",
    "이불",
    "사자",
    "자전거",
    "거울",
    "울림",
    "림프",
    "프린트",
    "트럼펫",
    "펫병",
]


def internalLastHangulWord(text: str) -> Optional[str]:
    words = re.findall(r"[가-힣]+", text or "")
    if not words:
        return None
    return words[-1]


def internalIsWordChainRequest(q: str, history: list[dict]) -> bool:
    if any(k in (q or "") for k in WORDCHAIN_KEYWORDS):
        return True
    for item in reversed(history[-6:]):
        content = str(item.get("content") or "")
        if any(k in content for k in WORDCHAIN_KEYWORDS):
            return True
    return False


def internalPickWordChainResponse(lastWord: Optional[str]) -> Optional[str]:
    if not lastWord:
        return None
    lastChar = lastWord[-1]
    for candidate in WORDCHAIN_WORDS:
        if candidate.startswith(lastChar) and candidate != lastWord:
            return candidate
    return None


class SmallTalkNode:
    def __init__(self, model: str = "gemini-2.5-flash-lite") -> None:
        apiKey = os.getenv("GOOGLE_API_KEY", "").strip()
        if not apiKey:
            raise RuntimeError("GOOGLE_API_KEY is missing")
        self.client = genai.Client(api_key=apiKey)
        self.model = model

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history") or []
        recent = history[-6:] if len(history) > 6 else history
        isWordChain = internalIsWordChainRequest(q, history)
        lastWord = internalLastHangulWord(q)

        if isWordChain:
            if not lastWord or any(k in (q or "") for k in WORDCHAIN_KEYWORDS):
                return {"answerDraft": "좋아요! 끝말잇기 시작해볼게요. 제가 먼저 할게요: 기차"}
            nextWord = internalPickWordChainResponse(lastWord)
            if nextWord:
                return {"answerDraft": f"{nextWord}"}
            return {"answerDraft": f"'{lastWord[-1]}'로 시작하는 단어가 바로 떠오르지 않네요. 다른 단어로 이어주실래요?"}

        prompt = (
            "너는 사내 챗봇의 잡담 모드다.\n"
            "친근하고 짧게 1~2문장으로 존댓말로 답해라.\n"
            "사용자가 간단한 게임/농담/잡담을 원하면 자연스럽게 응하고 이어가라.\n"
            "업무 정책/규정 질문으로 전환은 가능하지만, 잡담 흐름을 끊거나 거절하지 마라.\n\n"
            f"[최근 대화]\n{recent}\n\n"
            f"[사용자]\n{q}\n"
        )

        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    temperature=0.7,
                    max_output_tokens=200,
                ),
            )
            text = (resp.text or "").strip()
            if not text:
                return {"answerDraft": "안녕하세요! 가볍게 질문해 주셔도 괜찮습니다. 규정/급여/출장 관련도 도와드릴게요."}
            return {"answerDraft": text}
        except genaiErrors.ClientError as e:
            logger.warning(f"[SmallTalkNode] ClientError: {e}")
        except Exception as e:
            logger.exception(f"[SmallTalkNode] unexpected: {e}")

        return {"answerDraft": "안녕하세요! 가볍게 질문해 주셔도 괜찮습니다. 규정/급여/출장 관련도 도와드릴게요."}
