from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from throwgame.settings import load_settings


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.ini"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_reads_token_data_path_and_log_level_from_ini(self) -> None:
        self.config_path.write_text(
            "[telegram]\nbot_token = 123:abc\n"
            "[system]\ndata_dir = ./persist\nlog_level = debug\n",
            encoding="utf-8",
        )

        settings = load_settings(self.config_path)

        self.assertEqual("123:abc", settings.bot_token)
        self.assertEqual(Path(self.temp_dir.name) / "persist", settings.data_dir)
        self.assertEqual("DEBUG", settings.log_level)

    def test_rejects_placeholder_token(self) -> None:
        self.config_path.write_text(
            "[telegram]\nbot_token = INSERT_YOUR_TELEGRAM_BOT_TOKEN\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(RuntimeError, "Token in config.ini"):
            load_settings(self.config_path)

    def test_rejects_missing_config_file(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "nicht gefunden"):
            load_settings(Path(self.temp_dir.name) / "missing.ini")


if __name__ == "__main__":
    unittest.main()
