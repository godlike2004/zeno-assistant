import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import doctor
from core.config import Config, ConfigError, redact, setup_logging

ROOT = Path(__file__).resolve().parent.parent


class ConfigTests(unittest.TestCase):
    def test_missing_and_invalid_files_give_friendly_errors(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ConfigError, "not found"):
                Config.load(Path(d) / "nope.yaml")
            bad = Path(d) / "bad.yaml"
            bad.write_text("a: [unclosed", encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "valid YAML"):
                Config.load(bad)
            lst = Path(d) / "list.yaml"
            lst.write_text("- a\n- b\n", encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "top level"):
                Config.load(lst)

    def test_shipped_config_loads_and_has_every_documented_section(self):
        cfg = Config.load(ROOT / "config.yaml")
        for key in ("brain.provider", "wake.phrases", "files.allowed_folders", "apps.allowed", "vision.enabled",
                    "memory.persistent", "data.memory_db", "privacy.audit_log", "logging.file"):
            self.assertIsNotNone(cfg.get(key), key)
        self.assertEqual(cfg.get("files.allowed_folders"), ["zeno_workspace"])  # single default folder


class LoggingTests(unittest.TestCase):
    def tearDown(self):
        logging.getLogger().handlers.clear()

    def test_redacts_key_patterns_and_the_real_key(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "abcd-REALKEY-12345"}):
            out = redact("failed with sk-ant-api03-ABCDEFGH12345 and abcd-REALKEY-12345")
        self.assertNotIn("ABCDEFGH", out)
        self.assertNotIn("REALKEY", out)

    def test_traceback_and_args_are_redacted_in_the_file(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "abcd-REALKEY-12345"}):
            path = Path(d) / "logs" / "z.log"
            setup_logging(Config({"logging": {"file": str(path)}}))
            try:
                raise RuntimeError("auth failed for abcd-REALKEY-12345")
            except RuntimeError:
                logging.getLogger("t").exception("call with %s", "sk-ant-SECRETSECRET99")
            for h in list(logging.getLogger().handlers):
                h.flush()
                h.close()
            logging.getLogger().handlers.clear()
            text = path.read_text(encoding="utf-8")
        self.assertIn("call with", text)
        self.assertNotIn("REALKEY", text)
        self.assertNotIn("SECRETSECRET", text)


class DoctorTests(unittest.TestCase):
    def cfg(self, tmp):
        return Config({"brain": {"provider": "ollama"}, "ollama": {"model": "llama3.1:8b"},
                       "files": {"workspace": str(Path(tmp) / "ws")}})

    def test_reports_ollama_states(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(doctor, "_ollama_models", return_value=None):
                res = doctor.run_checks(self.cfg(d))
            self.assertTrue(any(l == doctor.FAIL and "Ollama isn't reachable" in m for l, m in res))
            with mock.patch.object(doctor, "_ollama_models", return_value=["llama3:latest"]):
                res = doctor.run_checks(self.cfg(d))
            self.assertTrue(any(l == doctor.FAIL and "ollama pull llama3.1:8b" in m for l, m in res))
            with mock.patch.object(doctor, "_ollama_models", return_value=["llama3.1:8b"]):
                res = doctor.run_checks(self.cfg(d))
            self.assertTrue(any(l == doctor.OK and "llama3.1:8b" in m for l, m in res))
            self.assertTrue(any(l == doctor.WARN and "llava" in m for l, m in res))

    def test_claude_needs_a_key(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "your-key-here"}):
            res = doctor.run_checks(Config({"brain": {"provider": "claude"}, "files": {"workspace": str(Path(d) / "ws")}}))
        self.assertTrue(any(l == doctor.FAIL and "ANTHROPIC_API_KEY" in m for l, m in res))


class RepoHygieneTests(unittest.TestCase):
    def test_gitignore_covers_private_data(self):
        ignored = (ROOT / ".gitignore").read_text()
        for item in (".env", "logs/", "data/", "*.db", "zeno_workspace/", ".venv/"):
            self.assertIn(item, ignored)

    def test_env_example_has_only_placeholders(self):
        text = (ROOT / ".env.example").read_text()
        self.assertIn("your-key-here", text)
        self.assertNotRegex(text, r"sk-[A-Za-z0-9_\-]{8,}")

    def test_launchers_and_docs_exist(self):
        for f in ("run.bat", "run.sh", "README.md", "docs/demo_script.md", "requirements.txt", "requirements-optional.txt"):
            self.assertTrue((ROOT / f).exists(), f)
        self.assertIn("What data leaves your PC", (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
