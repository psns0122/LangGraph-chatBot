from typing import List, Dict, TypedDict, Optional, Literal

RouteType = Literal["RAG_ONLY", "PAYROLL_ONLY", "PAYROLL_TRIP"]

class GraphState(TypedDict, total=False):
    sessionId: str
    userQuestion: str
    history: List[Dict[str, str]]

    routeType: RouteType

    # RAG
    ragContext: str
    sources: List[Dict]

    # C-라우팅
    candidateDocs: List[Dict]          # 후보 문서 카드(요약)
    selectedDocs: List[str]            # fileName 리스트
    selectionReasons: Dict[str, str]   # fileName -> reason
    docQueries: Dict[str, List[str]]   # fileName -> [query1, query2...]

    expandRound: int
    maxExpandRounds: int

    answerDraft: str
    finalAnswer: str
