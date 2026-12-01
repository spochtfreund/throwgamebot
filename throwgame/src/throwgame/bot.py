from __future__ import annotations

import logging
from datetime import datetime, time
from pathlib import Path

from telegram import BotCommand, Message, MessageEntity, Update
from telegram.error import TelegramError
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from throwgame.models import BERLIN_TIMEZONE, Series, berlin_today
from throwgame.settings import load_settings
from throwgame.storage import VALID_RESULTS, SeriesManager


LOGGER = logging.getLogger(__name__)
MAX_MESSAGE_LENGTH = 3900
GAME_SYNTAX = (
    "Syntax: /spiel <Herausforderer> <Gegner> "
    "<Punkte_Herausforderer> [Punkte_Gegner] [Beschreibung]\n"
    "Nenne zuerst den Herausforderer und danach den Gegner. Die erste "
    "Punktzahl gehört zum Herausforderer, die zweite zum Gegner.\n"
    "Die zweite Punktzahl ist optional, wenn der Gegner 0 Punkte hat; "
    "weglassen entspricht dann 0. Erlaubte Ergebnisse: 1:0, 0:1, 2:0 oder 0:2.\n"
    "Eine optionale Beschreibung kann nach dem Ergebnis folgen. Beginnt sie "
    "mit einer Zahl, setze davor --.\n"
    "Beispiele:\n"
    "/spiel @Christian @Marc 2\n"
    "/spiel @Christian @Marc 0 1\n"
    "/spiel @Christian @Marc 2 0 Spannendes Spiel"
)
SERIES_SYNTAX = (
    "Syntax: /serie [Serienname] <Spieler1> <Spieler2> "
    "<MaxSpiele> <TT.MM.JJJJ>\n"
    "Wähle zuerst Spieler1 und danach Spieler2 über die Telegram-"
    "Vorschlagsliste aus. Der Serienname ist optional und steht vor den "
    "Spieler-Erwähnungen.\n"
    "<MaxSpiele> ist die maximale Anzahl gewerteter Spiele und muss größer "
    "als 0 sein. Das Enddatum muss im Format TT.MM.JJJJ angegeben werden und "
    "darf nicht in der Vergangenheit liegen.\n"
    "Beispiele:\n"
    "/serie @Christian @Marc 5 31.12.2026\n"
    "/serie Winterfinale @Christian @Marc 5 31.12.2026"
)


def game_argument_error(message: str) -> ValueError:
    return ValueError(f"{message}\n\n{GAME_SYNTAX}")


def series_argument_error(message: str) -> ValueError:
    return ValueError(f"{message}\n\n{SERIES_SYNTAX}")


def parse_series_arguments(args: list[str]) -> tuple[str | None, int, str]:
    if len(args) not in (2, 3):
        raise series_argument_error(
            "Es fehlen Angaben oder die Anzahl der Parameter stimmt nicht."
        )

    name_offset = 1 if len(args) == 3 else 0
    series_name = args[0] if name_offset else None
    if series_name and any(character.isspace() for character in series_name):
        raise series_argument_error("Der Serienname darf keine Leerzeichen enthalten.")
    try:
        max_games = int(args[name_offset])
    except ValueError as error:
        raise series_argument_error(
            "Die maximale Anzahl der Spiele muss eine Zahl sein."
        ) from error
    if max_games <= 0:
        raise series_argument_error(
            "Die maximale Anzahl der Spiele muss größer als 0 sein."
        )

    try:
        end_date = datetime.strptime(
            args[name_offset + 1], "%d.%m.%Y"
        ).date()
    except ValueError as error:
        raise series_argument_error(
            "Das Enddatum muss im Format TT.MM.JJJJ angegeben werden."
        ) from error
    if end_date < berlin_today():
        raise series_argument_error("Das Enddatum darf nicht in der Vergangenheit liegen.")
    return series_name, max_games, end_date.isoformat()


async def send_lines(update: Update, lines: list[str]) -> None:
    if update.effective_message is None:
        return
    chunks: list[str] = []
    current = ""
    for line in lines:
        if current and len(current) + len(line) + 1 > MAX_MESSAGE_LENGTH:
            chunks.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    for chunk in chunks:
        await update.effective_message.reply_text(chunk)


def get_manager(context: ContextTypes.DEFAULT_TYPE) -> SeriesManager:
    return context.application.bot_data["manager"]


def utf16_index(text: str, offset: int) -> int:
    return len(text.encode("utf-16-le")[: offset * 2].decode("utf-16-le"))


def resolve_users(
    manager: SeriesManager, message: Message
) -> tuple[list[str], list[int], list[str]]:
    text = message.text or ""
    entities = message.entities or []
    mentions = sorted(
        (
            entity
            for entity in entities
            if entity.type in (MessageEntity.MENTION, MessageEntity.TEXT_MENTION)
        ),
        key=lambda entity: entity.offset,
    )
    command = next(
        (entity for entity in entities if entity.type == MessageEntity.BOT_COMMAND),
        None,
    )
    argument_start = command.offset + command.length if command else 0
    argument_start_index = utf16_index(text, argument_start)
    argument_text = text[argument_start_index:]
    for entity in reversed(mentions):
        if entity.offset < argument_start:
            continue
        start = utf16_index(text, entity.offset) - argument_start_index
        end = utf16_index(text, entity.offset + entity.length) - argument_start_index
        argument_text = f"{argument_text[:start]} {argument_text[end:]}"

    args = argument_text.split()
    ids = []
    names = []
    for entity in mentions:
        if entity.type == MessageEntity.TEXT_MENTION:
            user = entity.user
            if user is None:
                raise ValueError("Die Telegram-Erwähnung enthält keine User-ID.")
            if message.chat.type not in {"group", "supergroup"}:
                raise ValueError(
                    "Nutzer ohne Username können nur über die Vorschlagsliste "
                    "einer gemeinsamen Gruppe ausgewählt werden."
                )
            player = manager.resolve_player_id(user.id)
            username = player.get("username")
            names.append(f"@{username}" if username else player["full_name"])
            ids.append(int(player["user_id"]))
        else:
            username = message.parse_entity(entity)
            player = manager.resolve_player(username)
            ids.append(int(player["user_id"]))
            names.append(username)
    if len(set(ids)) != len(ids):
        raise ValueError("Die Teilnehmer müssen unterschiedlich sein.")
    return args, ids, names


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user is None or update.effective_message is None:
        return
    try:
        get_manager(context).register_player(user.id, user.username, user.full_name)
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return
    if user.username:
        message = (
            f"Du bist als @{user.username} registriert. Andere Spieler müssen "
            "den Bot ebenfalls einmal mit /start registrieren."
        )
    else:
        message = (
            "Du bist registriert. In einer gemeinsamen Gruppe kannst du über "
            "die @-Vorschlagsliste als Teilnehmer ausgewählt werden."
        )
    await update.effective_message.reply_text(message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None:
        return
    await update.effective_message.reply_text(
        "Besserer Werfer – Befehle:\n"
        "/serie [Name] <Spieler1> <Spieler2> <MaxSpiele> <TT.MM.JJJJ>\n"
        "/spiel <Spieler1> <Spieler2> <Punkte1> [Punkte2] [Beschreibung]\n"
        "/stand <Spieler1> <Spieler2> oder /stand <Serienname>\n"
        "/history <Spieler1> <Spieler2> oder /history <Serienname>\n"
        "/ungueltig <Spiel-ID>\n"
        "/serien\n\n"
        "Bei /serie ist der Serienname optional und steht vor den beiden "
        "Spieler-Erwähnungen. Danach folgen maximale Spielanzahl und Enddatum "
        "(TT.MM.JJJJ).\n"
        "Beide Spieler müssen den Bot vorher mit /start registrieren. "
        "Bei der Kurzform von /spiel erhält Spieler 2 null Punkte. "
        "Nach dem Ergebnis kann optional eine Beschreibung folgen."
    )


async def create_series(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None or update.effective_chat is None:
        return
    if update.effective_chat.type not in {"group", "supergroup"}:
        await update.effective_message.reply_text(
            "Serien müssen in einer gemeinsamen Telegram-Gruppe angelegt werden."
        )
        return

    try:
        manager = get_manager(context)
        try:
            args, ids, names = resolve_users(manager, update.effective_message)
        except ValueError as error:
            raise series_argument_error(str(error)) from error
        if len(ids) != 2:
            raise series_argument_error("Es müssen genau zwei Spieler angegeben werden.")
        series_name, max_games, end_date = parse_series_arguments(args)
        series = manager.create_series(
            series_name,
            ids[0],
            ids[1],
            names[0],
            names[1],
            max_games,
            end_date,
            chat_id=update.effective_chat.id,
        )
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return

    await update.effective_message.reply_text(
        f"Serie „{series.series_name}“ angelegt: {series.player1_name} gegen "
        f"{series.player2_name}, maximal {series.max_games} gewertete Spiele, "
        f"Enddatum {datetime.fromisoformat(series.end_date).strftime('%d.%m.%Y')}."
    )


def format_series_completion(series: Series) -> tuple[str, str]:
    scores = series.current_score()
    game_wins = {series.player1_id: 0, series.player2_id: 0}
    for game in series.games:
        if not game.is_valid():
            continue
        winner_id = (
            game.challenger_id
            if game.score_challenger > game.score_opponent
            else game.opponent_id
        )
        game_wins[winner_id] += 1

    winner = series.winner()
    if winner:
        announcement = (
            f"🏁🎉 SERIENFINALE! 🎉🏁\n"
            f"Die Serie „{series.series_name}“ ist entschieden!\n\n"
            f"🏆👑 BESSERER WERFER: {winner}! 👑🏆\n"
            "Applaus für den Champion! 🎯🔥"
        )
    else:
        announcement = (
            f"🏁 SERIENFINALE 🏁\n"
            f"Die Serie „{series.series_name}“ endet unentschieden."
        )

    statistics = (
        f"📊 Serienstatistik: „{series.series_name}“\n"
        f"Endstand: {series.player1_name} {scores[series.player1_id]} – "
        f"{scores[series.player2_id]} {series.player2_name}\n"
        f"Gewonnene Einzelspiele: {series.player1_name} {game_wins[series.player1_id]} – "
        f"{game_wins[series.player2_id]} {series.player2_name}\n"
        f"Gewertete Spiele: {series.games_played()} / {series.max_games}\n"
        f"Ungültige Spiele: {len(series.games) - series.games_played()}"
    )
    return announcement, statistics


def parse_game_arguments(args: list[str]) -> tuple[int, int, str]:
    if not args:
        raise game_argument_error("Die Spielpunkte fehlen.")
    try:
        score_challenger = int(args[0])
    except ValueError as error:
        raise game_argument_error(
            "Die Punktzahl des Herausforderers muss eine Zahl sein."
        ) from error

    score_opponent = 0
    description_start = 1
    if len(args) > 1 and args[1] == "--":
        description_start = 2
    elif len(args) > 1 and args[1].lstrip("+-").isdigit():
        score_opponent = int(args[1])
        description_start = 2
        if len(args) > 2 and args[2] == "--":
            description_start = 3
    if (score_challenger, score_opponent) not in VALID_RESULTS:
        raise game_argument_error("Das angegebene Spielergebnis ist nicht zulässig.")
    description = " ".join(args[description_start:])
    return score_challenger, score_opponent, description


def format_game_history_line(game: Game) -> str:
    timestamp = datetime.fromisoformat(game.timestamp).astimezone().strftime(
        "%d.%m.%Y %H:%M"
    )
    line = (
        f"{game.game_id} | {timestamp} | {game.challenger_name} "
        f"{game.score_challenger}:{game.score_opponent} "
        f"{game.opponent_name} | {game.status}"
    )
    if game.description:
        line += f" | {game.description}"
    return line


async def add_game(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None or update.effective_chat is None:
        return
    try:
        manager = get_manager(context)
        try:
            args, ids, names = resolve_users(manager, update.effective_message)
        except ValueError as error:
            raise game_argument_error(str(error)) from error
        if len(ids) != 2 or not args:
            raise game_argument_error(
                "Es müssen zwei Spieler und mindestens eine Punktzahl angegeben werden."
            )
        series = manager.get_series(ids[0], ids[1])
        if (
            series is not None
            and series.chat_id is not None
            and series.chat_id != update.effective_chat.id
        ):
            raise ValueError(
                "Spiele müssen in der Gruppe eingetragen werden, "
                "in der die Serie angelegt wurde."
            )
        score_challenger, score_opponent, description = parse_game_arguments(args)
        series, game, finished = manager.add_game(
            ids[0],
            ids[1],
            names[0],
            names[1],
            score_challenger,
            score_opponent,
            description,
        )
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return

    if finished:
        announcement, statistics = format_series_completion(series)
        await update.effective_message.reply_text(
            f"Spiel {game.game_id} erfasst.\n\n{announcement}"
        )
        await update.effective_message.reply_text(statistics)
    else:
        await update.effective_message.reply_text(
            f"Spiel {game.game_id} erfasst. Noch {series.games_remaining()} "
            "gewertete Spiele bis zur maximalen Spieleanzahl."
        )


def find_requested_series(manager: SeriesManager, message: Message) -> Series:
    args, ids, _ = resolve_users(manager, message)
    if ids:
        if len(ids) != 2 or args:
            raise ValueError("Bitte genau zwei Spieler oder einen Seriennamen angeben.")
        series = manager.get_series(ids[0], ids[1])
        if series is None:
            raise ValueError("Keine aktive Serie für diese Teilnehmer gefunden.")
        return series
    if len(args) == 1:
        series = manager.find_series_by_name(args[0])
        if series is None:
            raise ValueError(f"Serie „{args[0]}“ wurde nicht gefunden.")
        return series
    raise ValueError("Bitte einen Seriennamen oder zwei Spieler-Erwähnungen angeben.")


async def show_stand(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None:
        return
    try:
        series = find_requested_series(
            get_manager(context), update.effective_message
        )
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return

    scores = series.current_score()
    lines = [
        f"Stand Serie „{series.series_name}“:",
        f"{series.player1_name}: {scores[series.player1_id]} Punkte",
        f"{series.player2_name}: {scores[series.player2_id]} Punkte",
        f"Gewertete Spiele: {series.games_played()} / {series.max_games}",
        f"Enddatum: {datetime.fromisoformat(series.end_date).strftime('%d.%m.%Y')}",
    ]
    if series.status == "FINISHED":
        winner = series.winner()
        lines.append(f"Besserer Werfer: {winner}" if winner else "Ergebnis: Unentschieden")
    await send_lines(update, lines)


async def show_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None:
        return
    try:
        series = find_requested_series(
            get_manager(context), update.effective_message
        )
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return
    lines = [f"Historie Serie „{series.series_name}“:"]
    for game in series.history():
        lines.append(format_game_history_line(game))
    if not series.games:
        lines.append("Noch keine Spiele erfasst.")
    await send_lines(update, lines)


async def invalidate_game(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 1:
        await update.effective_message.reply_text("Syntax: /ungueltig G000017")
        return
    try:
        series, game = get_manager(context).invalidate_game(context.args[0])
    except ValueError as error:
        await update.effective_message.reply_text(f"Fehler: {error}")
        return
    await update.effective_message.reply_text(
        f"Spiel {game.game_id} der Serie „{series.series_name}“ wurde "
        "auf INVALID gesetzt. Es bleibt in der Historie, wird aber nicht gewertet."
    )


async def list_series(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    series_list = get_manager(context).list_active_series()
    if not series_list:
        await update.effective_message.reply_text("Keine aktiven Serien.")
        return
    lines = ["Aktive Serien:"]
    for series in series_list:
        scores = series.current_score()
        lines.append(
            f"{series.series_name}: {series.player1_name} {scores[series.player1_id]} – "
            f"{scores[series.player2_id]} {series.player2_name} "
            f"({series.games_played()}/{series.max_games})"
        )
    await send_lines(update, lines)


async def close_expired_series(context: ContextTypes.DEFAULT_TYPE) -> None:
    closed = get_manager(context).finish_expired_series()
    for series in closed:
        LOGGER.info("Series %s finished and archived.", series.series_name)
        if series.chat_id is None:
            LOGGER.warning(
                "Cannot announce expiration of series %s: no chat ID is stored.",
                series.series_name,
            )
            continue

        announcement, statistics = format_series_completion(series)
        try:
            await context.bot.send_message(
                chat_id=series.chat_id, text=announcement
            )
            await context.bot.send_message(
                chat_id=series.chat_id, text=statistics
            )
        except TelegramError:
            LOGGER.exception(
                "Could not send expiration announcement for series %s to chat %s.",
                series.series_name,
                series.chat_id,
            )


async def post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("start", "Registrieren / Hilfe"),
            BotCommand("serie", "Neue Serie anlegen"),
            BotCommand("spiel", "Spiel eintragen"),
            BotCommand("stand", "Serienstand anzeigen"),
            BotCommand("history", "Spielhistorie anzeigen"),
            BotCommand("ungueltig", "Spiel aus der Wertung nehmen"),
            BotCommand("serien", "Aktive Serien anzeigen"),
        ]
    )
    if application.job_queue is None:
        raise RuntimeError(
            "JobQueue fehlt. Installiere python-telegram-bot mit dem job-queue-Extra."
        )
    application.job_queue.run_once(close_expired_series, when=1)
    application.job_queue.run_daily(
        close_expired_series,
        time=time(0, 0, tzinfo=BERLIN_TIMEZONE),
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    error = context.error
    if error is None:
        LOGGER.error("Unbekannter Fehler bei der Telegram-Update-Verarbeitung.")
        return
    LOGGER.error(
        "Fehler bei der Telegram-Update-Verarbeitung: %s",
        error,
        exc_info=(type(error), error, error.__traceback__),
    )


def create_application(token: str, data_dir: str | Path) -> Application:
    application = ApplicationBuilder().token(token).post_init(post_init).build()
    application.bot_data["manager"] = SeriesManager(data_dir)
    handlers = (
        ("start", start),
        ("help", help_command),
        ("serie", create_series),
        ("spiel", add_game),
        ("stand", show_stand),
        ("history", show_history),
        ("ungueltig", invalidate_game),
        ("serien", list_series),
    )
    for command, callback in handlers:
        application.add_handler(CommandHandler(command, callback))
    application.add_error_handler(error_handler)
    return application


def main() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    application = create_application(settings.bot_token, settings.data_dir)
    LOGGER.info("Starting throwgame bot.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)
