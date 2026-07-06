from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Device, Difficulty, Game, GameResult
from ..schemas import (
    DailyCount,
    DifficultyStats,
    GameCreate,
    GameHistoryPage,
    GameResponse,
    StatsResponse,
)

router = APIRouter(prefix="/games", tags=["games"])


def _get_device(db: Session, device_uuid: str) -> Device:
    device = db.scalar(select(Device).where(Device.device_uuid == device_uuid))
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("", response_model=GameResponse, status_code=201)
def submit_game(payload: GameCreate, db: Session = Depends(get_db)) -> Game:
    device = db.scalar(select(Device).where(Device.device_uuid == payload.device_uuid))
    if device is None:
        # A game result is valuable data; register the device on the fly rather
        # than dropping the submission (e.g. queued result after a reinstall).
        device = Device(device_uuid=payload.device_uuid)
        db.add(device)
        db.flush()
    game = Game(
        device_id=device.id,
        difficulty=payload.difficulty,
        result=payload.result,
        duration_seconds=payload.duration_seconds,
        cells_revealed=payload.cells_revealed,
        mines_flagged_correctly=payload.mines_flagged_correctly,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.get("/stats/{device_uuid}", response_model=StatsResponse)
def get_stats(device_uuid: str, db: Session = Depends(get_db)) -> StatsResponse:
    device = _get_device(db, device_uuid)

    total_games = db.scalar(select(func.count(Game.id)).where(Game.device_id == device.id)) or 0
    total_wins = (
        db.scalar(
            select(func.count(Game.id)).where(
                Game.device_id == device.id, Game.result == GameResult.win
            )
        )
        or 0
    )

    # Current streak: consecutive wins counting back from the most recent game.
    current_streak = 0
    recent_results = db.scalars(
        select(Game.result)
        .where(Game.device_id == device.id)
        .order_by(Game.created_at.desc(), Game.id.desc())
    )
    for result in recent_results:
        if result != GameResult.win:
            break
        current_streak += 1

    per_difficulty: list[DifficultyStats] = []
    for difficulty in Difficulty:
        games = (
            db.scalar(
                select(func.count(Game.id)).where(
                    Game.device_id == device.id, Game.difficulty == difficulty
                )
            )
            or 0
        )
        wins = (
            db.scalar(
                select(func.count(Game.id)).where(
                    Game.device_id == device.id,
                    Game.difficulty == difficulty,
                    Game.result == GameResult.win,
                )
            )
            or 0
        )
        best_time = db.scalar(
            select(func.min(Game.duration_seconds)).where(
                Game.device_id == device.id,
                Game.difficulty == difficulty,
                Game.result == GameResult.win,
                Game.duration_seconds.is_not(None),
            )
        )
        per_difficulty.append(
            DifficultyStats(
                difficulty=difficulty,
                games=games,
                wins=wins,
                win_rate=round(wins / games, 4) if games else 0.0,
                best_time_seconds=best_time,
            )
        )

    # Games per day for the last 30 days (including today), zero-filled.
    today = datetime.now(timezone.utc).date()
    window_start = today - timedelta(days=29)
    rows = db.execute(
        select(
            func.date(Game.created_at).label("day"),
            func.count(Game.id),
            func.sum(case((Game.result == GameResult.win, 1), else_=0)),
        ).where(Game.device_id == device.id)
        .group_by("day")
    ).all()
    counts_by_day: dict[str, tuple[int, int]] = {}
    for day, games_count, wins_count in rows:
        counts_by_day[str(day)] = (int(games_count), int(wins_count or 0))
    games_over_time: list[DailyCount] = []
    for offset in range(30):
        day = window_start + timedelta(days=offset)
        key = day.isoformat()
        games_count, wins_count = counts_by_day.get(key, (0, 0))
        games_over_time.append(DailyCount(date=key, games=games_count, wins=wins_count))

    return StatsResponse(
        total_games=total_games,
        total_wins=total_wins,
        current_streak=current_streak,
        per_difficulty=per_difficulty,
        games_over_time=games_over_time,
    )


@router.delete("/{device_uuid}", status_code=204)
def reset_stats(device_uuid: str, db: Session = Depends(get_db)) -> None:
    device = _get_device(db, device_uuid)
    for game in list(device.games):
        db.delete(game)
    db.commit()


@router.get("/history/{device_uuid}", response_model=GameHistoryPage)
def get_history(
    device_uuid: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> GameHistoryPage:
    device = _get_device(db, device_uuid)
    total = db.scalar(select(func.count(Game.id)).where(Game.device_id == device.id)) or 0
    games = (
        db.scalars(
            select(Game)
            .where(Game.device_id == device.id)
            .order_by(Game.created_at.desc(), Game.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return GameHistoryPage(
        total=total,
        page=page,
        page_size=page_size,
        items=[GameResponse.model_validate(g) for g in games],
    )
