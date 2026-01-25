from typing import List, Dict, TypedDict, Literal, Any

RouteType = Literal["RAG_ONLY", "PAYROLL_ONLY", "PAYROLL_TRIP", "CHAT_ONLY"]
IntentType = Literal["TRIP_COST", "PAYROLL", "FLEXIBLE_WORK", "WELFARE", "POLICY", "SMALL_TALK", "UNKNOWN"]

class GraphState(TypedDict, total=False):
    sessionId: str
    userQuestion: str
    history: List[Dict[str, str]]
    errors: List[str]

    sessionVars: Dict[str, Any]
    payrollSlots: Dict[str, Any]

    routeType: RouteType
    tripIntent: bool
    intentType: IntentType
    intentConfidence: float
    requiredActions: List[str]

    assumptionScenarios: List[Dict[str, Any]]
    tripCostEstimate: Dict[str, Any]
    payrollEstimate: Dict[str, Any]
    aggregatedEstimate: Dict[str, Any]
    ragAnswer: str
    responseBlocks: List[str]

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
