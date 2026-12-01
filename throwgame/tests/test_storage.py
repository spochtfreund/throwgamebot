from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from throwgame.models import Game, Series, berlin_today
from throwgame.storage import SeriesManager


class SeriesManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.manager = SeriesManager(self.temp_dir.name)
        self.end_date = (date.today() + timedelta(days=30)).isoformat()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def register_players(self) -> None:
        self.manager.register_player(101, "Christian", "Christian")
        self.manager.register_player(202, "Marc", "Marc")

    def create_series(self, max_games: int = 5, name: str | None = None) -> Series:
        self.register_players()
        return self.manager.create_series(
            name,
            101,
            202,
            "@Christian",
            "@Marc",
            max_games,
            self.end_date,
            chat_id=-1001234567890,
        )

    def test_series_uses_sorted_id_filename_and_is_loadable_in_reverse_order(self) -> None:
        self.create_series()

        self.assertTrue((Path(self.temp_dir.name) / "series" / "101_202.json").exists())
        loaded = self.manager.get_series(202, 101)
        self.assertIsNotNone(loaded)
        self.assertEqual("Serie1", loaded.series_name)
        self.assertEqual(-1001234567890, loaded.chat_id)

    def test_legacy_series_without_chat_id_remains_loadable(self) -> None:
        series = self.create_series()
        data = series.to_dict()
        del data["chat_id"]

        loaded = Series.from_dict(data)

        self.assertIsNone(loaded.chat_id)

    def test_game_score_invalidation_and_history_are_persisted(self) -> None:
        self.create_series()
        series, game, finished = self.manager.add_game(
            101,
            202,
            "@Christian",
            "@Marc",
            0,
            2,
            "Spannendes Finale",
        )

        self.assertFalse(finished)
        self.assertEqual("G000001", game.game_id)
        self.assertEqual("Spannendes Finale", game.description)
        self.assertEqual(2, series.current_score()[202])
        self.assertEqual(1, series.games_played())
        loaded = self.manager.get_series(101, 202)
        self.assertIsNotNone(loaded)
        self.assertEqual("Spannendes Finale", loaded.history()[0].description)

        invalid_series, invalid_game = self.manager.invalidate_game(game.game_id)
        self.assertEqual("INVALID", invalid_game.status)
        self.assertEqual(0, invalid_series.current_score()[202])
        self.assertEqual(0, invalid_series.games_played())
        self.assertEqual(1, len(invalid_series.history()))

    def test_legacy_game_without_description_remains_loadable(self) -> None:
        game = Game(
            "G000001",
            "2026-01-01T10:00:00+00:00",
            101,
            202,
            "@Christian",
            "@Marc",
            1,
            0,
        )
        data = game.to_dict()
        del data["description"]

        loaded = Game.from_dict(data)

        self.assertEqual("", loaded.description)

    def test_invalid_game_does_not_count_toward_maximum(self) -> None:
        self.create_series(max_games=2)
        _, first_game, _ = self.manager.add_game(
            101, 202, "@Christian", "@Marc", 1, 0
        )
        self.manager.invalidate_game(first_game.game_id)

        series, second_game, finished = self.manager.add_game(
            101, 202, "@Christian", "@Marc", 0, 1
        )

        self.assertFalse(finished)
        self.assertEqual("G000002", second_game.game_id)
        self.assertEqual(1, series.games_played())
        self.assertEqual(1, series.games_remaining())

    def test_only_allowed_results_are_accepted(self) -> None:
        self.create_series()
        for result in ((0, 0), (1, 1), (2, 2), (1, 2), (2, 1), (3, 0), (0, 3)):
            with self.subTest(result=result):
                with self.assertRaises(ValueError):
                    self.manager.add_game(101, 202, "@Christian", "@Marc", *result)

    def test_maximum_games_archives_series_and_next_game_id_is_not_reused(self) -> None:
        self.create_series(max_games=1)
        series, game, finished = self.manager.add_game(
            101, 202, "@Christian", "@Marc", 1, 0
        )

        self.assertTrue(finished)
        self.assertIsNone(self.manager.get_series(101, 202))
        archive = self.manager.list_archived_series()
        self.assertEqual("FINISHED", archive[0].status)
        self.assertEqual("G000001", game.game_id)

        second = self.manager.create_series(
            "Runde2",
            101,
            202,
            "@Christian",
            "@Marc",
            4,
            self.end_date,
            chat_id=-1001234567890,
        )
        _, next_game, _ = self.manager.add_game(
            101, 202, "@Christian", "@Marc", 0, 1
        )
        self.assertEqual("Runde2", second.series_name)
        self.assertEqual("G000002", next_game.game_id)

    def test_end_date_expiry_is_archived_by_maintenance(self) -> None:
        self.register_players()
        expired = Series(
            "Abgelaufen", 101, 202, "@Christian", "@Marc", 10,
            (berlin_today() - timedelta(days=1)).isoformat()
        )
        self.manager.save_series(expired)

        looked_up = self.manager.get_series(101, 202)
        self.assertIsNotNone(looked_up)
        self.assertEqual("FINISHED", looked_up.status)
        self.assertTrue(
            (Path(self.temp_dir.name) / "series" / "101_202.json").exists()
        )

        closed = self.manager.finish_expired_series()

        self.assertEqual(["Abgelaufen"], [series.series_name for series in closed])
        self.assertEqual([], self.manager.list_active_series())
        self.assertEqual("Abgelaufen", self.manager.list_archived_series()[0].series_name)

    def test_end_date_today_is_allowed_until_following_midnight(self) -> None:
        self.register_players()

        series = self.manager.create_series(
            "Heute",
            101,
            202,
            "@Christian",
            "@Marc",
            5,
            berlin_today().isoformat(),
            chat_id=-1001234567890,
        )

        self.assertEqual(berlin_today().isoformat(), series.end_date)

    def test_username_change_keeps_previous_username_as_alias(self) -> None:
        self.manager.register_player(101, "OldName", "Christian")
        self.manager.register_player(101, "NewName", "Christian")

        self.assertEqual(101, self.manager.resolve_player("@oldname")["user_id"])
        self.assertEqual(101, self.manager.resolve_player("@newname")["user_id"])

    def test_duplicate_active_pair_and_series_name_are_rejected(self) -> None:
        self.create_series(name="Winter")
        with self.assertRaisesRegex(ValueError, "bereits eine aktive Serie"):
            self.manager.create_series(
                "Sommer",
                202,
                101,
                "@Marc",
                "@Christian",
                5,
                self.end_date,
                chat_id=-1001234567890,
            )

        self.manager.register_player(303, "Alex", "Alex")
        with self.assertRaisesRegex(ValueError, "bereits vergeben"):
            self.manager.create_series(
                "winter",
                101,
                303,
                "@Christian",
                "@Alex",
                5,
                self.end_date,
                chat_id=-1001234567890,
            )

    def test_unknown_username_cannot_be_confused_with_a_telegram_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "muss zuerst /start"):
            self.manager.resolve_player("@notregistered")


if __name__ == "__main__":
    unittest.main()
