"""Direct engine arguments and the printable alternative to a JSON launch config."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TERMINAL = Path(__file__).resolve().parents[2]
if str(TERMINAL) not in sys.path:
    sys.path.insert(0, str(TERMINAL))

from strata_cli import cli  # noqa: E402
from serve import server  # noqa: E402
from strata_control import runtime  # noqa: E402


class ServeArgs(unittest.TestCase):
    def test_direct_args_bypass_json_derivation(self):
        args = ["--model", "model with spaces.gguf", "--ctx-size", "32768"]
        cfg = {"direct_args": True, "args": args}
        self.assertEqual(server.engine_args(cfg), args)

    def test_direct_start_does_not_add_retry_or_effort_args(self):
        args = ["--model", "m.gguf", "--ctx-size", "32768"]
        cfg = {"exe": "/x/strata.exe", "args": args, "cwd": ".", "direct_args": True}
        with mock.patch.object(server, "StrataEngine") as engine:
            server.start_engine_or_fallback(cfg, "/x/strata.exe", [], {}, True, None)
        call = engine.call_args
        self.assertEqual(call.args[1], args)
        self.assertIsNone(call.kwargs["retry_args"])
        self.assertIsNone(call.kwargs["retry_vram_args"])

    def test_cli_plan_keeps_the_model_argv_after_the_separator(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(["serve-args", "--exe", "/x/strata.exe", "--tokenizer", "/tmp/tok",
                           "--plan", "--output", "json", "--", "--model", "a b", "--ctx-size", "32"])
        self.assertEqual(rc, 0, out.getvalue())
        plan = json.loads(out.getvalue())["plan"]
        self.assertIsNone(plan["source_config"])
        self.assertEqual(plan["server_argv"][-5:], ["--", "--model", "a b", "--ctx-size", "32"])
        self.assertEqual(plan["engine_argv"], ["--model", "a b", "--ctx-size", "32"])

    def test_cli_execute_passes_the_same_argv_to_server_main(self):
        seen = []
        fd = os.open(os.devnull, os.O_RDONLY)

        def main(args, **kwargs):
            seen.append(args)
            return 0

        with mock.patch.object(server, "main", side_effect=main), \
                mock.patch.object(runtime, "acquire_activity_lease", return_value=fd):
            rc = cli.main(["serve-args", "--exe", "/x/strata.exe", "--tokenizer", "/tmp/tok",
                           "--", "--model", "a b", "--ctx-size", "32"])
        self.assertEqual(rc, 0)
        self.assertEqual(seen[-1][-5:], ["--", "--model", "a b", "--ctx-size", "32"])

    def test_json_plan_prints_a_pasteable_direct_command(self):
        tmp_dir = "/tmp/opencode" if os.name != "nt" and os.path.isdir("/tmp/opencode") else None
        tmp = tempfile.TemporaryDirectory(dir=tmp_dir)
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        path = folder / "strata-test.json"
        cfg = {"exe": str(folder / "strata engine.exe"), "cwd": ".",
               "tokenizer": str(folder / "tokenizer pack"), "model_name": "test model",
               "args": ["--model", "model with spaces.gguf", "--ctx-size", "32768"]}
        path.write_text(json.dumps(cfg), encoding="utf-8")
        out = io.StringIO()
        with mock.patch.object(server, "engine_args", side_effect=lambda cfg: list(cfg["args"])), \
                contextlib.redirect_stdout(out):
            rc = cli.main(["serve", "--profile", str(path), "--command-line"])
        self.assertEqual(rc, 0, out.getvalue())
        command = out.getvalue().strip()
        self.assertTrue(command.startswith("strata serve-args "), command)
        self.assertIn("--exe", command)
        self.assertNotIn("--config", command)
        self.assertIn("model with spaces.gguf", command)
        self.assertIn(" -- ", command)
        if os.name == "nt":
            return
        argv = shlex.split(command)
        marker = argv.index("--")
        direct = ["serve-args", *argv[2:marker], "--plan", "--output", "json", "--", *argv[marker + 1:]]
        roundtrip = io.StringIO()
        with mock.patch.object(server, "engine_args", side_effect=lambda cfg: list(cfg["args"])), \
                contextlib.redirect_stdout(roundtrip):
            rc2 = cli.main(direct)
        self.assertEqual(rc2, 0, roundtrip.getvalue())
        plan = json.loads(roundtrip.getvalue())["plan"]
        self.assertIsNone(plan["source_config"])
        self.assertEqual(plan["engine_argv"], cfg["args"])
        self.assertEqual(plan["server_argv"][-len(cfg["args"]) - 1:],
                         ["--", *cfg["args"]])

    def test_direct_host_port_and_unknown_server_options_are_forwarded(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(["serve-args", "--exe", "/x/strata.exe", "--tokenizer", "/tmp/tok",
                           "--host", "0.0.0.0", "--port", "9000", "--api-key", "secret",
                           "--plan", "--output", "json", "--", "--model", "m"])
        self.assertEqual(rc, 0, out.getvalue())
        plan = json.loads(out.getvalue())["plan"]
        argv = plan["server_argv"]
        self.assertEqual(plan["effective"]["host"], "0.0.0.0")
        self.assertEqual(plan["effective"]["port"], 9000)
        self.assertIn("--host", argv)
        self.assertIn("--port", argv)
        self.assertIn("--api-key", argv)
        self.assertNotIn("--cwd", argv, "an omitted --cwd means inherit the caller's directory")
        self.assertEqual(argv[-3:], ["--", "--model", "m"])

    def test_whole_seconds_are_not_printed_as_float(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(["serve-args", "--exe", "/x/strata.exe", "--tokenizer", "/tmp/tok",
                           "--shutdown-timeout", "30", "--plan", "--output", "json", "--", "--model", "m"])
        self.assertEqual(rc, 0, out.getvalue())
        argv = json.loads(out.getvalue())["plan"]["server_argv"]
        self.assertEqual(argv[argv.index("--shutdown-timeout") + 1], "30")


if __name__ == "__main__":
    unittest.main()
