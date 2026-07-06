from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import Difficulty, GameResult


class DeviceRegisterRequest(BaseModel):
    device_uuid: str = Field(min_length=8, max_length=64)


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_uuid: str
    created_at: datetime


class GameCreate(BaseModel):
    device_uuid: str = Field(min_length=8, max_length=64)
    difficulty: Difficulty
    result: GameResult
    duration_seconds: int | None = Field(default=None, ge=0)
    cells_revealed: int = Field(ge=0)
    mines_flagged_correctly: int = Field(ge=0)


class GameResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    difficulty: Difficulty
    result: GameResult
    duration_seconds: int | None
    cells_revealed: int
    mines_flagged_correctly: int
    created_at: datetime


class DifficultyStats(BaseModel):
    difficulty: Difficulty
    games: int
    wins: int
    win_rate: float
    best_time_seconds: int | None


class DailyCount(BaseModel):
    date: str  # YYYY-MM-DD
    games: int
    wins: int


class StatsResponse(BaseModel):
    total_games: int
    total_wins: int
    current_streak: int
    per_difficulty: list[DifficultyStats]
    games_over_time: list[DailyCount]


class GameHistoryPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[GameResponse]
