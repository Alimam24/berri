"""Resolve only approved objectives against Central's recorded observations."""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select

from ...core.exceptions import PathInvalidResponse
from ...database.models import ProgressRecord
from ...schemas.execution import PathQueryRequest

Score = Annotated[float, Field(strict=True, ge=0, le=100, allow_inf_nan=False)]
Weight = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
Text = Annotated[str, Field(min_length=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Skill(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    catalogue_id: Text
    display_name: Text
    source_objectives: list[Annotated[str, Field(pattern=r"^skill\.[a-z][a-z0-9_]*$", max_length=100)]]


class Registry(Strict):
    version: Text
    skills: list[Skill]

    @model_validator(mode="after")
    def unique(self):
        for values in (
            [s.id for s in self.skills],
            [s.catalogue_id for s in self.skills],
            [o for s in self.skills for o in s.source_objectives],
        ):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate skill or objective mapping")
        return self


def load_registry(settings):
    file = Path(settings.skill_registry_file)
    registry = (
        Registry.model_validate_json(file.read_bytes())
        if file.exists()
        else Registry(version="unconfigured", skills=[])
    )
    if settings.environment == "production" and len(registry.skills) != 7:
        raise RuntimeError("The complete Path 3 skill registry is required")
    return registry


class Measurement(Strict):
    skill_id: str
    score: Score | None = None
    status: Literal["assessed", "unassessed"] = "unassessed"
    source_path: Literal["path_1", "path_2"] | None = None
    objective: str | None = None
    updated_at: datetime | None = None
    scoring_version: Text | None = None
    execution_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def consistent(self):
        if any(
            (v is not None) != (self.status == "assessed")
            for v in (self.score, self.source_path, self.objective, self.updated_at, self.scoring_version,
                      self.execution_id)
        ):
            raise ValueError("Inconsistent measurement")
        return self


class Profile(Strict):
    registry_version: str
    skills: list[Measurement]


async def profile(db, child_id, registry):
    mapped = {o: s.id for s in registry.skills for o in s.source_objectives}
    latest = {}
    p = ProgressRecord
    rows = await db.scalars(
        select(p)
        .where(
            p.child_id == child_id,
            p.path.in_(("path_1", "path_2")),
            p.execution_id.is_not(None),
            p.objective.in_(mapped.keys()),
            p.score.between(0, 100),
        )
        .order_by(p.recorded_at.desc(), p.id.desc())
    )
    for r in rows:
        key = mapped[r.objective]
        version = r.details.get("scoring_version")
        if key not in latest and isinstance(version, str) and version.strip() and r.details.get("source"):
            latest[key] = Measurement(
                skill_id=key,
                score=r.score,
                status="assessed",
                source_path=r.path,
                objective=r.objective,
                updated_at=r.recorded_at,
                scoring_version=version,
                execution_id=r.execution_id,
            )
    return Profile(
        registry_version=registry.version,
        skills=[latest.get(s.id) or Measurement(skill_id=s.id) for s in registry.skills],
    )


class Activity(Strict):
    activity_id: Text
    title: Text
    description: str | None
    score: Weight
    targeted_skills: list[str] = Field(min_length=1)
    reason: Text


class ActivityDetails(Strict):
    parent_instructions: Text
    target_age_min: int = Field(strict=True, ge=1, le=17)
    target_age_max: int = Field(strict=True, ge=1, le=17)
    difficulty: Literal["Easy", "Medium", "Hard"]
    estimated_duration_min: int = Field(strict=True, gt=0)
    required_materials: str
    category: str
    setting: str
    number_of_participants: str
    safety_notes: str
    source_name: str
    source_url_or_reference: str
    adaptation_notes: str


class DetailedActivity(Activity):
    activity_id: str = Field(pattern=r"^ACT[0-9]{3}$")
    score: Weight = Field(gt=0)
    details: ActivityDetails


class Recommendations(Strict):
    status: Literal["ok", "no_positive_gaps", "no_matching_activities", "insufficient_assessment_data", "missing_age"]
    target_score: Score = Field(gt=0)
    assessed_skill_ids: list[str]
    skill_gaps: dict[str, Weight]
    recommendations: list[Activity]


class DetailedRecommendations(Recommendations):
    recommendations: list[DetailedActivity]


async def recommend(paths, request_id, child_id, *, scores, target, age, excluded, top_k):
    gaps = {k: max(0, (target - v) / target) for k, v in scores.items()}
    if not scores:
        empty = "insufficient_assessment_data"
    elif not any(gaps.values()):
        empty = "no_positive_gaps"
    elif age is None:
        empty = "missing_age"
    else:
        empty = None
    if empty:
        return DetailedRecommendations(
            status=empty, target_score=target, assessed_skill_ids=sorted(scores), skill_gaps=gaps, recommendations=[],
        )
    request = PathQueryRequest(
        request_id=request_id,
        child_id=child_id,
        child_profile={"age_years": age},
        query="recommend_activities",
        params={"skill_scores": scores, "top_k": top_k, "excluded_activity_ids": excluded},
    )
    response = await paths.get("path_3").query(request)
    try:
        result = DetailedRecommendations.model_validate(response.result)
    except ValidationError:
        raise PathInvalidResponse("Invalid recommendation payload.") from None
    items = result.recommendations
    positive = {k for k, v in gaps.items() if v > 0}
    expected = "ok" if items else "no_matching_activities"
    if (
        result.target_score != target
        or sorted(result.assessed_skill_ids) != sorted(scores)
        or result.skill_gaps.keys() != scores.keys()
        or result.status != expected
        or any(abs(result.skill_gaps[k] - value) > 1e-6 for k, value in gaps.items())
        or len(items) > top_k
        or len({a.activity_id for a in items}) != len(items)
        or any(
            not set(a.targeted_skills) <= positive
            or len(a.targeted_skills) != len(set(a.targeted_skills))
            or a.activity_id in excluded
            or not a.details.target_age_min <= age <= a.details.target_age_max
            for a in items
        )
        or any((-a.score, a.activity_id) > (-b.score, b.activity_id) for a, b in zip(items, items[1:]))
    ):
        raise PathInvalidResponse("Inconsistent recommendations.")
    return result
