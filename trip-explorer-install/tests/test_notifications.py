from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cmux_observer import WORKSPACE_ID_PATTERN, launch, notify_completion, parse_workspace


class CompletionNoticesTest(unittest.TestCase):
    def test_invalid_observer_workspace_never_delivers_a_role(self):
        with patch("cmux_observer.cmux_command") as send, patch("cmux_observer.result", return_value=0) as result:
            for workspace in ("7", "current", "workspace:7bad", "01234567-" + "a" * 27):
                self.assertEqual(launch(Namespace(workspace=workspace), "cmux"), 0)
                result.assert_called_with(False, reason="invalid-workspace")
            send.assert_not_called()
        for workspace in ("workspace:7", "11111111-2222-4333-8444-555555555555"):
            self.assertEqual(parse_workspace("OK " + workspace + "\n"), workspace)
            self.assertIsNotNone(WORKSPACE_ID_PATTERN.fullmatch(workspace))
        self.assertIsNone(parse_workspace("workspace:7bad"))

    def test_receipt_bound_notice_is_explicit_and_attempted_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / "completed.json"
            with patch("cmux_observer.available", return_value=("cmux", None)), patch(
                "cmux_observer.cmux_command", return_value=subprocess.CompletedProcess([], 0)
            ) as send:
                self.assertFalse(notify_completion(receipt, "workspace:7")["active"])
                send.assert_not_called()
                receipt.write_text(json.dumps({"role": "implementer", "status": "completed", "exit_code": 0,
                                               "ended_at": "2026-10-02T00:00:00Z", "result": "private text"}))
                self.assertTrue(notify_completion(receipt, "workspace:7")["active"])
                args = send.call_args.args
                self.assertEqual(args[1:4], ("notify", "--workspace", "workspace:7"))
                self.assertNotIn("private text", str(args))
                self.assertFalse(notify_completion(receipt, "workspace:7")["active"])
                self.assertEqual(send.call_count, 1)

    def test_timeout_and_invalid_receipts_do_not_retry_or_change_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / "failed.json"
            value = {"role": "code_reviewer", "status": "failed", "exit_code": 1, "ended_at": "now"}
            receipt.write_text(json.dumps(value))
            before = receipt.read_bytes()
            with patch("cmux_observer.available", return_value=("cmux", None)), patch(
                "cmux_observer.cmux_command", side_effect=subprocess.TimeoutExpired("cmux", 5)
            ) as send:
                self.assertEqual(notify_completion(receipt, "workspace:7")["reason"], "delivery-unknown")
                self.assertEqual(notify_completion(receipt, "workspace:7")["reason"], "notice-already-attempted")
                self.assertEqual(send.call_count, 1)
                self.assertEqual(receipt.read_bytes(), before)
                self.assertEqual(notify_completion(receipt, "current")["reason"], "invalid-workspace")
