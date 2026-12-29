"""Content-based activity recommender for the Berri project.

This is the initial, transparent recommender from parent_oriented_hybrid_recommender_plan.md.
It uses child skill gaps and the reviewed activity-skill relevance catalog. It does not use
skill scores as activity ratings or infer educational outcomes from parent feedback.
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence


DEFAULT_TARGET_SCORE = 80.0
RECOMMENDER_VERSION = "content-v1"
VALID_RELEVANCE_SCORES = {0.25, 0.5, 0.75, 1.0}
VALID_DIFFICULTIES = {"Easy", "Medium", "Hard"}

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data" / "activity_dataset_MASTER_ONLY_ACT001-ACT100"
ACTIVITIES_CSV = DATA_DIR / "activities.csv"
ACTIVITY_SKILLS_CSV = DATA_DIR / "activity_skills.csv"
SKILLS_CSV = DATA_DIR / "skills.csv"


@dataclass(frozen=True)
class Activity:
    activity_id: str
    title: str
    description: str
    parent_instructions: str
    target_age_min: int
    target_age_max: int
    difficulty: str
    estimated_duration_min: int
    required_materials: str
    category: str
    setting: str
    number_of_participants: str
    safety_notes: str
    active: bool


@dataclass(frozen=True)
class Recommendation:
    activity: Activity
    score: float
    reason: str
    matched_skills: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "activity_id": self.activity.activity_id,
            "title": self.activity.title,
            "score": round(self.score, 4),
            "reason": self.reason,
            "matched_skills": list(self.matched_skills),
            "difficulty": self.activity.difficulty,
            "estimated_duration_min": self.activity.estimated_duration_min,
            "category": self.activity.category,
            "setting": self.activity.setting,
            "required_materials": self.activity.required_materials,
            "safety_notes": self.activity.safety_notes,
            "parent_instructions": self.activity.parent_instructions,
        }


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_skills(path: Path = SKILLS_CSV) -> dict[str, dict[str, str]]:
    skills = {}
    for row in _read_csv(path):
        skill_id = row["skill_id"].strip()
        if skill_id:
            skills[skill_id] = {
                "skill_id": skill_id,
                "skill_name": row["skill_name"].strip(),
                "definition": row["definition"].strip(),
            }
    return skills


def load_activities(path: Path = ACTIVITIES_CSV) -> dict[str, Activity]:
    activities = {}
    for row in _read_csv(path):
        difficulty = row["difficulty"].strip()
        if difficulty not in VALID_DIFFICULTIES:
            raise ValueError(
                f"Invalid difficulty {difficulty!r} for {row['activity_id']}"
            )

        activity_id = row["activity_id"].strip()
        activities[activity_id] = Activity(
            activity_id=activity_id,
            title=row["title"].strip(),
            description=row["description"].strip(),
            parent_instructions=row["parent_instructions"].strip(),
            target_age_min=int(row["target_age_min"]),
            target_age_max=int(row["target_age_max"]),
            difficulty=difficulty,
            estimated_duration_min=int(row["estimated_duration_min"]),
            required_materials=row["required_materials"].strip(),
            category=row["category"].strip(),
            setting=row["setting"].strip(),
            number_of_participants=row["number_of_participants"].strip(),
            safety_notes=row["safety_notes"].strip(),
            active=row["active"].strip().upper() == "TRUE",
        )
    return activities


def load_activity_skill_map(
    path: Path = ACTIVITY_SKILLS_CSV,
) -> dict[str, dict[str, float]]:
    mapping: dict[str, dict[str, float]] = {}
    for row in _read_csv(path):
        relevance = float(row["relevance_score"])
        if relevance not in VALID_RELEVANCE_SCORES:
            raise ValueError(
                f"Invalid relevance score {relevance} for "
                f"{row['activity_id']} / {row['skill_id']}"
            )
        mapping.setdefault(row["activity_id"].strip(), {})[
            row["skill_id"].strip()
        ] = relevance
    return mapping


def calculate_skill_gaps(
    skill_scores: Mapping[str, float],
    target_scores: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Normalize assessed scores and calculate target-level gaps in 0-1."""
    gaps = {}
    for skill_id, raw_score in skill_scores.items():
        score = float(raw_score)
        if not 0 <= score <= 100:
            raise ValueError(f"Skill score for {skill_id} must be between 0 and 100")
        target = (
            float(target_scores[skill_id])
            if target_scores and skill_id in target_scores
            else DEFAULT_TARGET_SCORE
        )
        if not 0 < target <= 100:
            raise ValueError(f"Target score for {skill_id} must be between 0 and 100")
        gaps[skill_id] = max(0.0, (target - score) / target)
    return gaps


class ContentRecommender:
    def __init__(
        self,
        activities: Mapping[str, Activity] | None = None,
        activity_skill_map: Mapping[str, Mapping[str, float]] | None = None,
        skills: Mapping[str, Mapping[str, str]] | None = None,
    ) -> None:
        self.activities = (
            dict(load_activities()) if activities is None else dict(activities)
        )
        self.activity_skill_map = (
            dict(load_activity_skill_map())
            if activity_skill_map is None
            else {key: dict(value) for key, value in activity_skill_map.items()}
        )
        self.skills = dict(load_skills()) if skills is None else dict(skills)

    def recommend(
        self,
        skill_scores: Mapping[str, float],
        *,
        age: int,
        top_n: int = 5,
        target_scores: Mapping[str, float] | None = None,
        excluded_activity_ids: Iterable[str] = (),
        max_per_category: int = 2,
        max_per_dominant_skill: int = 2,
        positive_only: bool = False,
    ) -> list[Recommendation]:
        if not 0 < age:
            raise ValueError("Age must be positive")
        if top_n < 1:
            raise ValueError("top_n must be at least 1")

        gaps = calculate_skill_gaps(skill_scores, target_scores)
        gap_total = sum(gaps.values())
        if positive_only:
            if not skill_scores.keys() <= self.skills.keys():
                raise ValueError("Unknown skill ID")
            if not gap_total:
                return []
        excluded = set(excluded_activity_ids)
        ranked: list[Recommendation] = []

        for activity_id, activity in self.activities.items():
            if not activity.active:
                continue
            if activity_id in excluded:
                continue
            if not activity.target_age_min <= age <= activity.target_age_max:
                continue

            relevance = self.activity_skill_map.get(activity_id, {})
            if not relevance:
                continue

            if gap_total == 0:
                # The documented cold-start fallback for no current gaps.
                score = sum(relevance.values()) / len(relevance)
            else:
                score = sum(
                    gaps.get(skill_id, 0.0) * relevance_score
                    for skill_id, relevance_score in relevance.items()
                ) / gap_total
            if positive_only and score <= 0:
                continue

            ranked_matches = sorted(
                (
                    (skill_id, gaps.get(skill_id, 0.0) * relevance_score)
                    for skill_id, relevance_score in relevance.items()
                ),
                key=lambda item: item[1],
                reverse=True,
            )
            matches = [skill_id for skill_id, contribution in ranked_matches
                       if not positive_only or contribution > 0]
            matched_skills = tuple(matches[:3])

            if matched_skills:
                names = [
                    self.skills.get(skill_id, {}).get("skill_name", skill_id)
                    for skill_id in matched_skills
                ]
                reason = (
                    "Suggested because this activity supports "
                    + ", ".join(names[:2])
                    + ", which are areas identified for further practice."
                )
            else:
                reason = "Suggested as a varied, age-appropriate activity."

            ranked.append(Recommendation(activity, score, reason, matched_skills))

        ranked.sort(key=lambda item: (-item.score, item.activity.activity_id))

        selected: list[Recommendation] = []
        category_counts: dict[str, int] = {}
        dominant_skill_counts: dict[str, int] = {}

        for recommendation in ranked:
            dominant = recommendation.matched_skills[0] if recommendation.matched_skills else ""
            category = recommendation.activity.category
            if category_counts.get(category, 0) >= max_per_category:
                continue
            if dominant and dominant_skill_counts.get(dominant, 0) >= max_per_dominant_skill:
                continue
            selected.append(recommendation)
            category_counts[category] = category_counts.get(category, 0) + 1
            if dominant:
                dominant_skill_counts[dominant] = dominant_skill_counts.get(dominant, 0) + 1
            if len(selected) == top_n:
                break

        selected_ids = {item.activity.activity_id for item in selected}
        if len(selected) < top_n:
            for recommendation in ranked:
                if recommendation.activity.activity_id in selected_ids:
                    continue
                selected.append(recommendation)
                if len(selected) == top_n:
                    break

        selected.sort(key=lambda item: (-item.score, item.activity.activity_id))
        return selected


class FeedbackStore:
    """Small SQLite store for tried/usefulness/engagement feedback."""

    SCHEMA_VERSION = 1

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            self._initialize_database(connection)
        finally:
            connection.close()

    @staticmethod
    def _create_parent_feedback(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE parent_feedback (
                feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
                child_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                tried INTEGER NOT NULL CHECK (tried IN (0, 1)),
                usefulness_rating INTEGER CHECK (
                    usefulness_rating IS NULL OR usefulness_rating BETWEEN 1 AND 5
                ),
                child_engagement_rating INTEGER CHECK (
                    child_engagement_rating IS NULL OR child_engagement_rating BETWEEN 1 AND 5
                ),
                perceived_improvement TEXT,
                comments TEXT,
                submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    @classmethod
    def _initialize_database(cls, connection: sqlite3.Connection) -> None:
        """Create the base schema and apply each pending migration atomically."""
        connection.execute("BEGIN IMMEDIATE")
        try:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > cls.SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {version} is newer than supported "
                    f"version {cls.SCHEMA_VERSION}"
                )

            if version == 0:
                table = connection.execute(
                    "SELECT type FROM sqlite_master WHERE name = 'parent_feedback'"
                ).fetchone()
                if table is None:
                    cls._create_parent_feedback(connection)
                elif table[0] != "table":
                    raise RuntimeError("parent_feedback exists but is not a table")

                cls._migrate_to_v1(connection)
                connection.execute("PRAGMA user_version = 1")

            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    @staticmethod
    def _migrate_to_v1(connection: sqlite3.Connection) -> None:
        existing_log = connection.execute(
            "SELECT type FROM sqlite_master WHERE name = 'recommendation_logs'"
        ).fetchone()
        if existing_log is not None and existing_log[0] != "table":
            raise RuntimeError("recommendation_logs exists but is not a table")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS recommendation_logs (
                recommendation_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                child_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                rank_position INTEGER NOT NULL,
                content_score REAL NOT NULL,
                model_version TEXT NOT NULL,
                generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(parent_feedback)")
        }
        if "recommendation_id" not in columns:
            connection.execute(
                """
                ALTER TABLE parent_feedback
                ADD COLUMN recommendation_id TEXT NULL
                    REFERENCES recommendation_logs(recommendation_id)
                """
            )

    def add(
        self,
        *,
        child_id: str,
        activity_id: str,
        tried: bool,
        usefulness_rating: int | None = None,
        child_engagement_rating: int | None = None,
        perceived_improvement: str | None = None,
        comments: str | None = None,
        recommendation_id: str | None = None,
    ) -> int:
        if not tried and any(
            value is not None
            for value in (usefulness_rating, child_engagement_rating)
        ):
            raise ValueError("Ratings must be omitted when an activity was not tried")
        if tried and usefulness_rating is not None:
            if not 1 <= usefulness_rating <= 5:
                raise ValueError("Usefulness rating must be between 1 and 5")
        if child_engagement_rating is not None:
            if not 1 <= child_engagement_rating <= 5:
                raise ValueError("Engagement rating must be between 1 and 5")

        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            if recommendation_id is not None:
                recommendation = connection.execute(
                    """
                    SELECT child_id, activity_id
                    FROM recommendation_logs
                    WHERE recommendation_id = ?
                    """,
                    (recommendation_id,),
                ).fetchone()
                if recommendation is None:
                    raise ValueError(
                        f"Unknown recommendation_id: {recommendation_id}"
                    )
                recommendation_child_id, recommendation_activity_id = recommendation
                if recommendation_child_id != child_id:
                    raise ValueError(
                        "Recommendation child_id does not match feedback child_id"
                    )
                if recommendation_activity_id != activity_id:
                    raise ValueError(
                        "Recommendation activity_id does not match feedback activity_id"
                    )

            cursor = connection.execute(
                """
                INSERT INTO parent_feedback (
                    child_id, activity_id, tried, usefulness_rating,
                    child_engagement_rating, perceived_improvement, comments,
                    recommendation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    child_id,
                    activity_id,
                    int(tried),
                    usefulness_rating,
                    child_engagement_rating,
                    perceived_improvement,
                    comments,
                    recommendation_id,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def log_recommendations(
        self,
        *,
        child_id: str,
        recommendations: Sequence[Recommendation],
        model_version: str = RECOMMENDER_VERSION,
    ) -> list[str]:
        if not recommendations:
            return []

        request_id = str(uuid.uuid4())
        recommendation_ids = [str(uuid.uuid4()) for _ in recommendations]
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            connection.executemany(
                """
                INSERT INTO recommendation_logs (
                    recommendation_id, request_id, child_id, activity_id,
                    rank_position, content_score, model_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        recommendation_id,
                        request_id,
                        child_id,
                        recommendation.activity.activity_id,
                        rank_position,
                        recommendation.score,
                        model_version,
                    )
                    for rank_position, (recommendation_id, recommendation)
                    in enumerate(zip(recommendation_ids, recommendations), start=1)
                ],
            )
            connection.commit()
            return recommendation_ids
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _validate_read_limit(limit: int | None) -> None:
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0
        ):
            raise ValueError("limit must be a positive integer or None")

    def get_feedback(
        self,
        *,
        child_id: str | None = None,
        activity_id: str | None = None,
        tried: bool | None = None,
        recommendation_id: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, object]]:
        self._validate_read_limit(limit)
        filters = {
            "child_id": child_id,
            "activity_id": activity_id,
            "tried": None if tried is None else int(tried),
            "recommendation_id": recommendation_id,
        }
        clauses = [f"{column} = ?" for column, value in filters.items() if value is not None]
        parameters = [value for value in filters.values() if value is not None]
        query = """
            SELECT feedback_id, child_id, activity_id, tried, usefulness_rating,
                   child_engagement_rating, perceived_improvement, comments,
                   submitted_at, recommendation_id
            FROM parent_feedback
        """
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY submitted_at DESC, feedback_id DESC"
        if limit is not None:
            query += " LIMIT ?"
            parameters.append(limit)

        connection = sqlite3.connect(self.db_path)
        try:
            cursor = connection.execute(query, parameters)
            columns = [item[0] for item in cursor.description]
            results = []
            for row in cursor.fetchall():
                item = dict(zip(columns, row))
                item["tried"] = bool(item["tried"])
                results.append(item)
            return results
        finally:
            connection.close()

    def get_recommendation_history(
        self,
        *,
        child_id: str | None = None,
        activity_id: str | None = None,
        request_id: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, object]]:
        self._validate_read_limit(limit)
        filters = {
            "child_id": child_id,
            "activity_id": activity_id,
            "request_id": request_id,
        }
        clauses = [f"{column} = ?" for column, value in filters.items() if value is not None]
        parameters = [value for value in filters.values() if value is not None]
        query = """
            SELECT recommendation_id, request_id, child_id, activity_id,
                   rank_position, content_score, model_version, generated_at
            FROM recommendation_logs
        """
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY generated_at DESC, request_id DESC, rank_position ASC"
        if limit is not None:
            query += " LIMIT ?"
            parameters.append(limit)

        connection = sqlite3.connect(self.db_path)
        try:
            cursor = connection.execute(query, parameters)
            columns = [item[0] for item in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            connection.close()


def parse_skill_scores(pairs: Sequence[str]) -> dict[str, float]:
    scores = {}
    for pair in pairs:
        if "=" not in pair:
            raise argparse.ArgumentTypeError(
                f"Skill score {pair!r} must use SK01=75 format"
            )
        skill_id, value = pair.split("=", 1)
        scores[skill_id.strip().upper()] = float(value)
    return scores


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Berri parent-oriented activity recommender")
    subparsers = parser.add_subparsers(dest="command", required=True)

    recommend_parser = subparsers.add_parser("recommend", help="Recommend activities")
    recommend_parser.add_argument(
        "--age", type=int, required=True, help="Child age"
    )
    recommend_parser.add_argument(
        "--top", type=int, default=5, help="Number of recommendations"
    )
    recommend_parser.add_argument(
        "--scores",
        nargs="+",
        required=True,
        metavar="SKILL=SCORE",
        help="Skill assessments from 0 to 100, for example SK01=35 SK07=40",
    )
    recommend_parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        metavar="ACTIVITY_ID",
        help="Activities to exclude, such as recently shown items",
    )

    feedback_parser = subparsers.add_parser("feedback", help="Record parent feedback")
    feedback_parser.add_argument(
        "--db", type=Path, default=PROJECT_ROOT / "database" / "feedback.sqlite3"
    )
    feedback_parser.add_argument("--child", required=True)
    feedback_parser.add_argument("--activity", required=True)
    feedback_parser.add_argument("--tried", action="store_true")
    feedback_parser.add_argument("--usefulness", type=int, choices=range(1, 6))
    feedback_parser.add_argument("--engagement", type=int, choices=range(1, 6))
    feedback_parser.add_argument(
        "--improvement", choices=["Yes", "No", "Not sure"]
    )
    feedback_parser.add_argument("--comments")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "recommend":
        scores = parse_skill_scores(args.scores)
        recommendations = ContentRecommender().recommend(
            scores,
            age=args.age,
            top_n=args.top,
            excluded_activity_ids=args.exclude,
        )
        print(json.dumps([item.to_dict() for item in recommendations], indent=2))
        return 0

    store = FeedbackStore(args.db)
    feedback_id = store.add(
        child_id=args.child,
        activity_id=args.activity,
        tried=args.tried,
        usefulness_rating=args.usefulness,
        child_engagement_rating=args.engagement,
        perceived_improvement=args.improvement,
        comments=args.comments,
    )
    print(json.dumps({"feedback_id": feedback_id}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
