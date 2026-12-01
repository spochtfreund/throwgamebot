from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo


BERLIN_TIMEZONE = ZoneInfo("Europe/Berlin")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def berlin_today() -> date:
    return datetime.now(BERLIN_TIMEZONE).date()


@dataclass
class Game:
    game_id: str
    timestamp: str
    challenger_id: int
    opponent_id: int
    challenger_name: str
    opponent_name: str
    score_challenger: int
    score_opponent: int
    status: str = "VALID"
    description: str = ""

    def is_valid(self) -> bool:
        return self.status == "VALID"

    def invalidate(self) -> None:
        if self.status == "INVALID":
            raise ValueError(f"Spiel {self.game_id} ist bereits INVALID.")
        self.status = "INVALID"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Game:
        return cls(**data)


@dataclass
class Series:
    series_name: str
    player1_id: int
    player2_id: int
    player1_name: str
    player2_name: str
    max_games: int
    end_date: str
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    finished_at: str | None = None
    status: str = "ACTIVE"
    games: list[Game] = field(default_factory=list)
    chat_id: int | None = None

    def add_game(self, game: Game) -> None:
        if self.status != "ACTIVE":
            raise ValueError("In einer abgeschlossenen Serie können keine Spiele erfasst werden.")
        if self.is_finished():
            raise ValueError("Die Serie hat ihre Endbedingung bereits erreicht.")
        self.games.append(game)
        if self.games_played() >= self.max_games:
            self.finish()

    def invalidate_game(self, game_id: str) -> bool:
        for game in self.games:
            if game.game_id.casefold() == game_id.casefold():
                game.invalidate()
                return True
        return False

    def current_score(self) -> dict[int, int]:
        scores = {self.player1_id: 0, self.player2_id: 0}
        for game in self.games:
            if not game.is_valid():
                continue
            if game.score_challenger > game.score_opponent:
                scores[game.challenger_id] += game.score_challenger
            else:
                scores[game.opponent_id] += game.score_opponent
        return scores

    def games_played(self) -> int:
        return sum(game.is_valid() for game in self.games)

    def games_remaining(self) -> int:
        return max(0, self.max_games - self.games_played())

    def deadline_has_passed(self, today: date | None = None) -> bool:
        today = today or berlin_today()
        return today > date.fromisoformat(self.end_date)

    def is_finished(self, today: date | None = None) -> bool:
        return (
            self.status == "FINISHED"
            or self.games_played() >= self.max_games
            or self.deadline_has_passed(today)
        )

    def finish(self) -> None:
        self.status = "FINISHED"
        if self.finished_at is None:
            self.finished_at = utc_now().isoformat()

    def winner(self) -> str | None:
        scores = self.current_score()
        if scores[self.player1_id] > scores[self.player2_id]:
            return self.player1_name
        if scores[self.player2_id] > scores[self.player1_id]:
            return self.player2_name
        return None

    def history(self) -> list[Game]:
        return sorted(self.games, key=lambda game: game.timestamp)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["games"] = [game.to_dict() for game in self.games]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Series:
        values = dict(data)
        values["games"] = [Game.from_dict(game) for game in data.get("games", [])]
        return cls(**values)
