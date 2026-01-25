from typing import Literal, Optional, List
from pydantic import BaseModel, Field

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    sessionId: Optional[str] = Field(default=None, description="Client session id (optional)")
    message: str = Field(min_length=1)

class ChatResponse(BaseModel):
    sessionId: str
    answer: str
    historySize: int

class IntentRouteResult(BaseModel):
    intentType: Literal[
        "TRIP_COST",
        "PAYROLL",
        "FLEXIBLE_WORK",
        "WELFARE",
        "POLICY",
        "SMALL_TALK",
        "UNKNOWN",
    ]
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    requiredActions: List[str] = Field(default_factory=list)

class AssumptionScenario(BaseModel):
    name: str
    days: int
    nights: int
    description: str

class TripCostEstimate(BaseModel):
    location: Optional[str] = None
    dailyRateNormal: Optional[int] = None
    dailyRateCaution: Optional[int] = None
    lodgingCap: Optional[int] = None
    mealCap: Optional[int] = None
    evidenceSpans: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)
    evidenceOk: bool = False
    missingReason: Optional[str] = None

class PayrollEstimate(BaseModel):
    monthlyGross: Optional[int] = None
    monthlyNetLow: Optional[int] = None
    monthlyNetHigh: Optional[int] = None
    deductionHint: Optional[int] = None

class AggregatedEstimate(BaseModel):
    grossMin: Optional[int] = None
    grossMax: Optional[int] = None
    netMin: Optional[int] = None
    netMax: Optional[int] = None
