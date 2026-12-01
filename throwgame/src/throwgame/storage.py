from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from datetime import date
from pathlib import Path
from typing import Any

from throwgame.models import Game, Series, berlin_today, utc_now


VALID_RESULTS = {(1, 0), (0, 1), (2, 0), (0, 2)}


class SeriesManager:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.series_dir = self.data_dir / "series"
        self.archive_dir = self.data_dir / "archive"
        self.series_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._players_path = self.data_dir / "players.json"
        self._counter_path = self.data_dir / "game_counter.json"

    @staticmethod
    def pair_filename(player1_id: int, player2_id: int) -> str:
        first, second = sorted((int(player1_id), int(player2_id)))
        return f"{first}_{second}.json"

    def _active_path(self, player1_id: int, player2_id: int) -> Path:
        return self.series_dir / self.pair_filename(player1_id, player2_id)

    @staticmethod
    def _read_json(path: Path) -> Any:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_name, path)
        except Exception:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
            raise

    def register_player(self, user_id: int, username: str | None, full_name: str) -> None:
        with self._lock:
            data = self._read_players()
            players = data["players"]
            user_key = str(user_id)
            existing = players.get(user_key, {"aliases": []})
            previous_username = existing.get("username")
            aliases = set(existing.get("aliases", []))
            if previous_username:
                aliases.add(previous_username.casefold())
            normalized = username.casefold().lstrip("@") if username else None
            if normalized:
                for other_id, other in players.items():
                    if other_id != user_key and (
                        (other.get("username") or "").casefold() == normalized
                        or normalized in other.get("aliases", [])
                    ):
                        raise ValueError("Dieser Telegram-Username ist bereits einem anderen Konto zugeordnet.")
                aliases.discard(normalized)
            players[user_key] = {
                "user_id": int(user_id),
                "username": normalized,
                "full_name": full_name,
                "aliases": sorted(aliases),
            }
            self._write_json(self._players_path, data)

    def _read_players(self) -> dict[str, Any]:
        if not self._players_path.exists():
            return {"players": {}}
        return self._read_json(self._players_path)

    def resolve_player(self, username: str) -> dict[str, Any]:
        normalized = username.casefold().lstrip("@")
        players = self._read_players()["players"]
        for player in players.values():
            if (player.get("username") or "").casefold() == normalized:
                return player
            if normalized in player.get("aliases", []):
                return player
        raise ValueError(
            f"@{normalized} ist nicht registriert. Der Spieler muss zuerst /start an den Bot senden."
        )

    def resolve_player_id(self, user_id: int) -> dict[str, Any]:
        player = self._read_players()["players"].get(str(int(user_id)))
        if player is None:
            raise ValueError(
                "Der ausgewählte Spieler ist nicht registriert. "
                "Er muss zuerst /start an den Bot senden."
            )
        return player

    def create_series(
        self,
        series_name: str | None,
        player1_id: int,
        player2_id: int,
        player1_name: str,
        player2_name: str,
        max_games: int,
        end_date: str,
        chat_id: int,
    ) -> Series:
        with self._lock:
            player1_id, player2_id = int(player1_id), int(player2_id)
            if player1_id == player2_id:
                raise ValueError("Die Teilnehmer müssen unterschiedlich sein.")
            if max_games <= 0:
                raise ValueError("Die maximale Spielanzahl muss größer als 0 sein.")
            try:
                parsed_end_date = date.fromisoformat(end_date)
            except ValueError as error:
                raise ValueError("Ungültiges Enddatum. Erwartetes Format: TT.MM.JJJJ.") from error
            if parsed_end_date < berlin_today():
                raise ValueError("Das Enddatum darf nicht in der Vergangenheit liegen.")

            active = self.get_series(player1_id, player2_id)
            if active is not None:
                raise ValueError("Zwischen diesen Teilnehmern besteht bereits eine aktive Serie.")

            if series_name:
                if not re.fullmatch(r"[^\s]+", series_name):
                    raise ValueError("Der Serienname darf keine Leerzeichen enthalten.")
                if self.series_name_exists(series_name):
                    raise ValueError("Dieser Serienname ist bereits vergeben.")
            else:
                series_name = self.next_series_name()

            series = Series(
                series_name=series_name,
                player1_id=player1_id,
                player2_id=player2_id,
                player1_name=player1_name,
                player2_name=player2_name,
                max_games=max_games,
                end_date=parsed_end_date.isoformat(),
                chat_id=int(chat_id),
            )
            self.save_series(series)
            return series

    def get_series(self, player1_id: int, player2_id: int) -> Series | None:
        with self._lock:
            path = self._active_path(player1_id, player2_id)
            if not path.exists():
                return None
            series = Series.from_dict(self._read_json(path))
            if series.is_finished():
                series.finish()
                self.save_series(series)
            return series

    def save_series(self, series: Series) -> None:
        path = self._active_path(series.player1_id, series.player2_id)
        self._write_json(path, series.to_dict())

    def load_series(self, player1_id: int, player2_id: int) -> Series | None:
        return self.get_series(player1_id, player2_id)

    def close_series(self, series: Series) -> Path:
        with self._lock:
            series.finish()
            active_path = self._active_path(series.player1_id, series.player2_id)
            archive_stem = active_path.stem
            if not active_path.exists():
                for archived_path in self.archive_dir.glob(f"{archive_stem}_closed*.json"):
                    archived = Series.from_dict(self._read_json(archived_path))
                    if (
                        archived.series_name == series.series_name
                        and archived.created_at == series.created_at
                    ):
                        return archived_path
            number = 0
            while True:
                destination = self.archive_dir / f"{archive_stem}_closed{number}.json"
                if not destination.exists():
                    break
                number += 1
            if active_path.exists():
                self._write_json(active_path, series.to_dict())
                os.replace(active_path, destination)
            else:
                self._write_json(destination, series.to_dict())
            return destination

    def list_active_series(self) -> list[Series]:
        with self._lock:
            series_list = []
            for path in sorted(self.series_dir.glob("*.json")):
                series = Series.from_dict(self._read_json(path))
                if series.is_finished():
                    series.finish()
                    self.save_series(series)
                else:
                    series_list.append(series)
            return series_list

    def list_archived_series(self) -> list[Series]:
        with self._lock:
            return [
                Series.from_dict(self._read_json(path))
                for path in sorted(self.archive_dir.glob("*.json"))
            ]

    def find_series_by_name(self, series_name: str) -> Series | None:
        wanted = series_name.casefold()
        candidates = self.list_active_series() + self.list_archived_series()
        for series in candidates:
            if series.series_name.casefold() == wanted:
                return series
        return None

    def series_name_exists(self, series_name: str) -> bool:
        return self.find_series_by_name(series_name) is not None

    def next_series_name(self) -> str:
        number = 1
        while self.series_name_exists(f"Serie{number}"):
            number += 1
        return f"Serie{number}"

    def add_game(
        self,
        player1_id: int,
        player2_id: int,
        player1_name: str,
        player2_name: str,
        score_challenger: int,
        score_opponent: int,
        description: str = "",
    ) -> tuple[Series, Game, bool]:
        with self._lock:
            if (score_challenger, score_opponent) not in VALID_RESULTS:
                raise ValueError("Ungültiges Ergebnis. Erlaubt sind 1:0, 0:1, 2:0 und 0:2.")
            series = self.get_series(player1_id, player2_id)
            if series is None:
                raise ValueError("Keine aktive Serie für diese Teilnehmer gefunden.")
            game = Game(
                game_id=self._next_game_id(),
                timestamp=utc_now().isoformat(),
                challenger_id=int(player1_id),
                opponent_id=int(player2_id),
                challenger_name=player1_name,
                opponent_name=player2_name,
                score_challenger=score_challenger,
                score_opponent=score_opponent,
                description=description,
            )
            series.add_game(game)
            if series.status == "FINISHED":
                self.close_series(series)
                return series, game, True
            self.save_series(series)
            return series, game, False

    def _next_game_id(self) -> str:
        state = self._read_json(self._counter_path) if self._counter_path.exists() else {}
        next_number = int(state.get("next_id", 1))
        for directory in (self.series_dir, self.archive_dir):
            for path in directory.glob("*.json"):
                for game in self._read_json(path).get("games", []):
                    match = re.fullmatch(r"G(\d+)", str(game.get("game_id", "")))
                    if match:
                        next_number = max(next_number, int(match.group(1)) + 1)
        self._write_json(self._counter_path, {"next_id": next_number + 1})
        return f"G{next_number:06d}"

    def invalidate_game(self, game_id: str) -> tuple[Series, Game]:
        with self._lock:
            game_id = game_id.upper()
            for directory in (self.series_dir, self.archive_dir):
                for path in sorted(directory.glob("*.json")):
                    series = Series.from_dict(self._read_json(path))
                    for game in series.games:
                        if game.game_id.upper() == game_id:
                            game.invalidate()
                            self._write_json(path, series.to_dict())
                            return series, game
            raise ValueError(f"Spiel {game_id} wurde nicht gefunden.")

    def finish_expired_series(self) -> list[Series]:
        with self._lock:
            finished = []
            for path in sorted(self.series_dir.glob("*.json")):
                series = Series.from_dict(self._read_json(path))
                if series.is_finished():
                    series.finish()
                    self.close_series(series)
                    finished.append(series)
            return finished
