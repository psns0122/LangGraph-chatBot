import os
import logging
from typing import Dict

from google import genai
from google.genai import types
from google.genai import errors as genaiErrors

from application.graph.GraphState import GraphState

logger = logging.getLogger("SmallTalkNode")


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
