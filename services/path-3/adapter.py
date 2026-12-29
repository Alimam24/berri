from pathlib import Path

from pydantic import BaseModel, ConfigDict

from recommender import (
    ACTIVITIES_CSV, ACTIVITY_SKILLS_CSV, SKILLS_CSV,
    ContentRecommender, _read_csv, calculate_skill_gaps,
)


class Skill(BaseModel):
    id: str
    catalogue_id: str
    display_name: str
    source_objectives: list[str]


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    skills: list[Skill]


class Catalogue:
    def __init__(self, registry_file: Path):
        registry = Registry.model_validate_json(registry_file.read_bytes())
        self.ranker = ContentRecommender()
        expected_activities = {f"ACT{i:03}" for i in range(1, 101)}
        expected_skills = {f"SK{i:02}" for i in range(1, 8)}
        self.by_canonical = {s.id: s.catalogue_id for s in registry.skills}
        self.by_local = {s.catalogue_id: s.id for s in registry.skills}
        if (
            len(registry.skills) != len(expected_skills)
            or len(self.by_canonical) != len(expected_skills)
            or set(self.by_local) != expected_skills
            or set(self.ranker.skills) != expected_skills
            or len(_read_csv(SKILLS_CSV)) != len(expected_skills)
        ):
            raise ValueError("Invalid catalogue skill registry")
        rows = _read_csv(ACTIVITIES_CSV)
        self.sources = {r["activity_id"]: r for r in rows}
        if len(rows) != 100 or set(self.ranker.activities) != expected_activities or set(self.sources) != expected_activities:
            raise ValueError("Invalid activity catalogue IDs")
        for activity in self.ranker.activities.values():
            row = self.sources[activity.activity_id]
            if (
                not 1 <= activity.target_age_min <= activity.target_age_max <= 17
                or activity.estimated_duration_min < 1
                or not all((activity.title, activity.parent_instructions, activity.category))
                or row["active"].upper() not in {"TRUE", "FALSE"}
                or any(not isinstance(row.get(field), str)
                       for field in ("source_name", "source_url_or_reference", "adaptation_notes"))
            ):
                raise ValueError(f"Invalid catalogue activity {activity.activity_id}")
        mappings = self.ranker.activity_skill_map
        if (
            set(mappings) != expected_activities
            or any(not row.keys() <= expected_skills for row in mappings.values())
            or len(_read_csv(ACTIVITY_SKILLS_CSV)) != 311
            or sum(map(len, mappings.values())) != 311
        ):
            raise ValueError("Invalid activity-skill mappings")

    def recommend(self, scores, age, top_k, excluded, target):
        if not scores.keys() <= self.by_canonical.keys():
            raise ValueError("Unknown canonical skill ID.")
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in scores.values()):
            raise ValueError("Skill scores must be numbers.")
        scores = dict(sorted(scores.items()))
        gaps = calculate_skill_gaps(scores, dict.fromkeys(scores, target))
        items = []
        if not scores:
            status = "insufficient_assessment_data"
        elif not any(gaps.values()):
            status = "no_positive_gaps"
        elif age is None:
            status = "missing_age"
        else:
            local_scores = {self.by_canonical[key]: value for key, value in scores.items()}
            for item in self.ranker.recommend(
                local_scores, age=age, top_n=top_k, target_scores=dict.fromkeys(local_scores, target),
                excluded_activity_ids=excluded, positive_only=True,
            ):
                a = item.activity
                source = self.sources[a.activity_id]
                items.append({
                    "activity_id": a.activity_id,
                    "title": a.title,
                    "description": a.description,
                    "score": item.score,
                    "targeted_skills": [self.by_local[s] for s in item.matched_skills],
                    "reason": item.reason,
                    "details": {
                        "parent_instructions": a.parent_instructions,
                        "target_age_min": a.target_age_min,
                        "target_age_max": a.target_age_max,
                        "difficulty": a.difficulty,
                        "estimated_duration_min": a.estimated_duration_min,
                        "required_materials": a.required_materials,
                        "category": a.category,
                        "setting": a.setting,
                        "number_of_participants": a.number_of_participants,
                        "safety_notes": a.safety_notes,
                        "source_name": source["source_name"],
                        "source_url_or_reference": source["source_url_or_reference"],
                        "adaptation_notes": source["adaptation_notes"],
                    },
                })
            status = "ok" if items else "no_matching_activities"
        return dict(status=status, target_score=target, assessed_skill_ids=list(scores),
                    skill_gaps=gaps, recommendations=items)
