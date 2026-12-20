"""Central challenge catalog: common identifiers, Path mapping, activation and versioning."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import Conflict, InvalidRequest, NotFound
from ...database.models import Challenge
from .schemas import ChallengeCreate, ChallengeUpdate


async def list_challenges(
    db: AsyncSession, *, path: str | None = None, include_inactive: bool = False
) -> list[Challenge]:
    query = select(Challenge)
    if path:
        query = query.where(Challenge.path == path)
    if not include_inactive:
        query = query.where(Challenge.is_active.is_(True))
    return list((await db.scalars(query.order_by(Challenge.path, Challenge.sort_order, Challenge.id))).all())


async def get(db: AsyncSession, challenge_id: str, *, include_inactive: bool = False) -> Challenge:
    challenge = await db.get(Challenge, challenge_id)
    if challenge is None or (not challenge.is_active and not include_inactive):
        raise NotFound("Challenge not found.")
    return challenge


async def require_active_for_path(db: AsyncSession, challenge_id: str, path: str) -> Challenge:
    challenge = await db.get(Challenge, challenge_id)
    if challenge is None or not challenge.is_active:
        raise InvalidRequest("This challenge is not available.", details={"challenge_id": challenge_id})
    if challenge.path != path:
        raise InvalidRequest(
            "This challenge belongs to a different path.",
            details={"challenge_id": challenge_id, "challenge_path": challenge.path},
        )
    return challenge


async def create(db: AsyncSession, body: ChallengeCreate) -> Challenge:
    if body.path == "path_3":
        raise InvalidRequest("Recommendations have no challenges.")
    if await db.get(Challenge, body.id):
        raise Conflict("A challenge with this id already exists.")
    challenge = Challenge(**body.model_dump(), version=1)
    db.add(challenge)
    await db.commit()
    await db.refresh(challenge)
    return challenge


async def update(db: AsyncSession, challenge_id: str, body: ChallengeUpdate) -> Challenge:
    """A change to the content (title or path_metadata) increases the version.
    Turning a challenge on or off, or reordering it, does not."""
    challenge = await get(db, challenge_id, include_inactive=True)
    changes = body.model_dump(exclude_unset=True)
    content_changed = any(k in changes and changes[k] != getattr(challenge, k) for k in ("title", "path_metadata"))
    for key, value in changes.items():
        if value is not None:
            setattr(challenge, key, value)
    if content_changed:
        challenge.version += 1
    await db.commit()
    await db.refresh(challenge)
    return challenge


async def seed_from_file(db: AsyncSession, file: Path) -> tuple[int, int]:
    """Insert or update challenges from a JSON file: {"challenges": [ChallengeCreate, ...]}."""
    data = json.loads(file.read_text(encoding="utf-8"))
    if file.name == "challenges.json":
        if data.get("version") != "1.0.0":
            raise ValueError("Invalid catalogue version")
        drawing = file.parent.parent / "contracts" / "path-2-challenges.json"
        if drawing.exists():
            export = json.loads(drawing.read_text(encoding="utf-8"))
            if export["version"] != "1.0.0" or not export["challenges"]:
                raise ValueError("Invalid Path 2 catalogue")
            local_ids = set()
            for row in export["challenges"]:
                if (
                    not all(
                        isinstance(row[k], str) and row[k].strip()
                        for k in ("id", "central_id", "scene", "title", "instruction", "asset_key")
                    )
                    or row["id"] in local_ids
                ):
                    raise ValueError("Invalid drawing catalogue entry")
                local_ids.add(row["id"])
                data["challenges"].append(
                    dict(
                        id=row["central_id"],
                        path="path_2",
                        title=row["title"],
                        sort_order=row["sort_order"],
                        path_metadata=dict(
                            challenge_id=row["id"],
                            scene=row["scene"],
                            instruction=row["instruction"],
                            asset_key=row["asset_key"],
                        ),
                    )
                )
        ids = [r["id"] for r in data["challenges"]]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate catalogue id")
        provided = {r["path"] for r in data["challenges"]}
        for old in await db.scalars(select(Challenge).where(~Challenge.id.in_(ids))):
            if (
                old.path not in provided
                and old.path != "path_3"
                and old.id
                not in {
                    "p2.river",
                    "p2.garden",
                    "p2.kite",
                    "p2.rain",
                    "p2.ball",
                    "p2.box",
                    "p1.cooperation",
                    "p1.respecting_opinions",
                    "p1.assertiveness",
                    "p1.conflict_resolution",
                }
            ):
                continue
            old.is_active = False
    created = updated = 0
    for raw in data.get("challenges", []):
        item = ChallengeCreate.model_validate(raw)
        if item.path == "path_3":
            raise ValueError("Path 3 has no challenges")
        existing = await db.get(Challenge, item.id)
        if existing is None:
            db.add(Challenge(**item.model_dump(), version=1))
            created += 1
        else:
            if existing.path != item.path:
                raise InvalidRequest(f"Challenge {item.id} cannot move from {existing.path} to {item.path}.")
            if (existing.title, existing.path_metadata) != (item.title, item.path_metadata):
                existing.version += 1
                updated += 1
            existing.title, existing.path_metadata = item.title, item.path_metadata
            existing.is_active, existing.sort_order = item.is_active, item.sort_order
    await db.commit()
    return created, updated
