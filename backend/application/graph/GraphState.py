from typing import List, Dict, TypedDict, Optional, Literal

RouteType = Literal["RAG_ONLY", "PAYROLL_TRIP"]

class GraphState(TypedDict, total=False):
    sessionId: str
    userQuestion: str
    history: List[Dict[str, str]]

    routeType: RouteType

    ragContext: str
    sources: List[Dict]

    answerDraft: str
    finalAnswer: str

    errors: List[str]
    meta: Dict[str, str]
    traceId: Optional[str]
