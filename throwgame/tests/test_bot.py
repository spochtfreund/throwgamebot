from __future__ import annotations

import tempfile
import unittest
from datetime import date, time, timedelta
from types import SimpleNamespace

from throwgame.bot import (
    close_expired_series,
    format_game_history_line,
    format_series_completion,
    parse_game_arguments,
    parse_series_arguments,
    post_init,
    resolve_users,
)
from throwgame.models import BERLIN_TIMEZONE, Game, Series, berlin_today
from throwgame.storage import SeriesManager
from telegram import MessageEntity


class SeriesCompletionFormattingTests(unittest.TestCase):
    def make_series(self, games: list[Game]) -> Series:
        series = Series(
            "Finale",
            101,
            202,
            "@Christian",
            "@Marc",
            2,
            (date.today() + timedelta(days=1)).isoformat(),
            games=games,
        )
        series.finish()
        return series

    def test_winner_announcement_and_statistics_include_valid_and_invalid_games(self) -> None:
        series = self.make_series(
            [
                Game(
                    "G000001",
                    "2026-01-01T10:00:00+00:00",
                    101,
                    202,
                    "@Christian",
                    "@Marc",
                    1,
                    0,
                ),
                Game(
                    "G000002",
                    "2026-01-02T10:00:00+00:00",
                    202,
                    101,
                    "@Marc",
                    "@Christian",
                    2,
                    0,
                ),
                Game(
                    "G000003",
                    "2026-01-03T10:00:00+00:00",
                    101,
                    202,
                    "@Christian",
                    "@Marc",
                    1,
                    0,
                    status="INVALID",
                ),
            ]
        )

        announcement, statistics = format_series_completion(series)

        self.assertIn("BESSERER WERFER: @Marc!", announcement)
        self.assertIn("Endstand: @Christian 1 – 2 @Marc", statistics)
        self.assertIn("Gewonnene Einzelspiele: @Christian 1 – 1 @Marc", statistics)
        self.assertIn("Gewertete Spiele: 2 / 2", statistics)
        self.assertIn("Ungültige Spiele: 1", statistics)

    def test_tied_series_does_not_announce_a_winner(self) -> None:
        series = self.make_series(
            [
                Game(
                    "G000001",
                    "2026-01-01T10:00:00+00:00",
                    101,
                    202,
                    "@Christian",
                    "@Marc",
                    1,
                    0,
                ),
                Game(
                    "G000002",
                    "2026-01-02T10:00:00+00:00",
                    101,
                    202,
                    "@Christian",
                    "@Marc",
                    0,
                    1,
                ),
            ]
        )

        announcement, statistics = format_series_completion(series)

        self.assertIn("endet unentschieden", announcement)
        self.assertNotIn("BESSERER WERFER", announcement)
        self.assertIn("Endstand: @Christian 1 – 1 @Marc", statistics)


class ExpirationNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_series_sends_completion_messages_to_creation_chat(self) -> None:
        with tempfile.TemporaryDirectory() as data_dir:
            manager = SeriesManager(data_dir)
            series = Series(
                "Abgelaufen",
                101,
                202,
                "@Christian",
                "@Marc",
                5,
                (berlin_today() - timedelta(days=1)).isoformat(),
                games=[
                    Game(
                        "G000001",
                        "2026-01-01T10:00:00+00:00",
                        101,
                        202,
                        "@Christian",
                        "@Marc",
                        1,
                        0,
                    )
                ],
                chat_id=-1001234567890,
            )
            manager.save_series(series)

            class RecordingBot:
                def __init__(self) -> None:
                    self.messages: list[tuple[int, str]] = []

                async def send_message(self, *, chat_id: int, text: str) -> None:
                    self.messages.append((chat_id, text))

            bot = RecordingBot()
            context = SimpleNamespace(
                application=SimpleNamespace(bot_data={"manager": manager}),
                bot=bot,
            )

            await close_expired_series(context)

            self.assertEqual("Abgelaufen", manager.list_archived_series()[0].series_name)

        self.assertEqual(2, len(bot.messages))
        self.assertTrue(all(chat_id == -1001234567890 for chat_id, _ in bot.messages))
        self.assertIn("BESSERER WERFER: @Christian!", bot.messages[0][1])
        self.assertIn("Serienstatistik", bot.messages[1][1])


class ExpirationSchedulingTests(unittest.IsolatedAsyncioTestCase):
    async def test_expiration_runs_at_berlin_midnight_and_once_after_startup(self) -> None:
        class FakeJobQueue:
            def run_once(self, callback, when):
                self.startup_job = (callback, when)

            def run_daily(self, callback, *, time):
                self.daily_job = (callback, time)

        class FakeBot:
            async def set_my_commands(self, commands):
                self.commands = commands

        job_queue = FakeJobQueue()
        application = SimpleNamespace(bot=FakeBot(), job_queue=job_queue)

        await post_init(application)

        self.assertEqual((close_expired_series, 1), job_queue.startup_job)
        self.assertEqual(
            (close_expired_series, time(0, 0, tzinfo=BERLIN_TIMEZONE)),
            job_queue.daily_job,
        )


class DeadlineSemanticsTests(unittest.TestCase):
    def test_end_date_is_inclusive_and_deadline_is_following_midnight(self) -> None:
        series = Series(
            "Deadline",
            101,
            202,
            "@Christian",
            "@Marc",
            5,
            "2026-12-31",
        )

        self.assertFalse(series.is_finished(date(2026, 12, 31)))
        self.assertTrue(series.is_finished(date(2027, 1, 1)))


class GameDescriptionTests(unittest.TestCase):
    def test_game_arguments_allow_description_with_short_or_full_score(self) -> None:
        self.assertEqual(
            (2, 0, "Ein spannendes Spiel!"),
            parse_game_arguments(["2", "Ein", "spannendes", "Spiel!"]),
        )
        self.assertEqual(
            (0, 1, "Entscheidung am letzten Wurf"),
            parse_game_arguments(["0", "1", "Entscheidung", "am", "letzten", "Wurf"]),
        )
        self.assertEqual(
            (2, 0, "1. Wurf entscheidet"),
            parse_game_arguments(["2", "--", "1.", "Wurf", "entscheidet"]),
        )
        self.assertEqual(
            (2, 0, "1. Wurf entscheidet"),
            parse_game_arguments(["2", "0", "--", "1.", "Wurf", "entscheidet"]),
        )

    def test_history_line_shows_description_only_when_present(self) -> None:
        game = Game(
            "G000001",
            "2026-01-01T10:00:00+00:00",
            101,
            202,
            "@Christian",
            "@Marc",
            1,
            0,
            description="Treffer im letzten Versuch",
        )

        self.assertIn(" | Treffer im letzten Versuch", format_game_history_line(game))

    def test_invalid_game_arguments_include_full_syntax_and_score_order(self) -> None:
        for args in ([], ["falsch"], ["3", "0"]):
            with self.subTest(args=args):
                with self.assertRaises(ValueError) as raised:
                    parse_game_arguments(args)

                message = str(raised.exception)
                self.assertIn("Syntax: /spiel", message)
                self.assertIn("zuerst den Herausforderer", message)
                self.assertIn("zweite Punktzahl ist optional", message)
                self.assertIn("Erlaubte Ergebnisse", message)


class SeriesArgumentTests(unittest.TestCase):
    def test_series_arguments_allow_optional_name(self) -> None:
        self.assertEqual(
            (None, 5, "2099-12-31"),
            parse_series_arguments(["5", "31.12.2099"]),
        )
        self.assertEqual(
            ("Winterfinale", 5, "2099-12-31"),
            parse_series_arguments(["Winterfinale", "5", "31.12.2099"]),
        )

    def test_invalid_series_arguments_include_full_syntax_and_explanation(self) -> None:
        for args in (
            [],
            ["falsch", "31.12.2099"],
            ["5", "31-12-2099"],
            ["Winter Finale", "5", "31.12.2099"],
            ["0", "31.12.2099"],
            ["5", "01.01.2000"],
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError) as raised:
                    parse_series_arguments(args)

                message = str(raised.exception)
                self.assertIn("Syntax: /serie", message)
                self.assertIn("Spieler1 und danach Spieler2", message)
                self.assertIn("Serienname ist optional", message)
                self.assertIn("TT.MM.JJJJ", message)


class MentionParsingTests(unittest.TestCase):
    def test_text_mention_resolves_registered_user_without_username(self) -> None:
        class FakeMessage:
            def __init__(self, text, entities):
                self.text = text
                self.entities = entities
                self.chat = SimpleNamespace(type="supergroup")

            def parse_entity(self, entity):
                encoded = self.text.encode("utf-16-le")
                start = entity.offset * 2
                end = (entity.offset + entity.length) * 2
                return encoded[start:end].decode("utf-16-le")

        def utf16_length(value: str) -> int:
            return len(value.encode("utf-16-le")) // 2

        text = "/serie Finale Alice 🏹 Example @Marc 5 31.12.2026"
        alice = "Alice 🏹 Example"
        marc = "@Marc"
        alice_offset = utf16_length(text[: text.index(alice)])
        marc_offset = utf16_length(text[: text.index(marc)])
        entities = [
            SimpleNamespace(
                type=MessageEntity.BOT_COMMAND,
                offset=0,
                length=utf16_length("/serie"),
            ),
            SimpleNamespace(
                type=MessageEntity.TEXT_MENTION,
                offset=alice_offset,
                length=utf16_length(alice),
                user=SimpleNamespace(id=303),
            ),
            SimpleNamespace(
                type=MessageEntity.MENTION,
                offset=marc_offset,
                length=utf16_length(marc),
            ),
        ]

        with tempfile.TemporaryDirectory() as data_dir:
            manager = SeriesManager(data_dir)
            manager.register_player(303, None, alice)
            manager.register_player(202, "Marc", "Marc")

            message = FakeMessage(text, entities)
            args, ids, names = resolve_users(manager, message)
            message.chat.type = "private"
            with self.assertRaisesRegex(ValueError, "gemeinsamen Gruppe"):
                resolve_users(manager, message)

        self.assertEqual(["Finale", "5", "31.12.2026"], args)
        self.assertEqual([303, 202], ids)
        self.assertEqual([alice, marc], names)


if __name__ == "__main__":
    unittest.main()
