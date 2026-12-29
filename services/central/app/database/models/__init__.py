"""Import every model here so Base.metadata (and Alembic) sees all tables."""

from .challenges import Challenge
from .children import Child, ChildGuardian
from .delivery import Deletion, Event
from .executions import Execution
from .recommendations import ActivityCompletion, ActivityFeedback, RecommendationItem, RecommendationRequest
from .results import ProgressRecord, Result
from .sessions import ActivitySession
from .users import RefreshToken, User

__all__ = [
    "Event",
    "Deletion",
    "User",
    "RefreshToken",
    "Child",
    "ChildGuardian",
    "Challenge",
    "ActivitySession",
    "Execution",
    "Result",
    "ProgressRecord",
    "ActivityCompletion",
    "ActivityFeedback",
    "RecommendationItem",
    "RecommendationRequest",
]
