from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cmux_observer import WORKSPACE_ID_PATTERN, available, launch, notify_completion, parse_workspace, role_surface, start, main
import run_report
import test_package as fixtures


class RoleLayoutTest(unittest.TestCase):
    def setUp(self):
        self.left = "11111111-1111-4111-8111-111111111111"
        self.right = "22222222-2222-4222-8222-222222222222"
        self.workspace = dict(id="33333333-3333-4333-8333-333333333333", ref="workspace:7",
                              layout={"pane": {"id": self.left}}, panes=[{"id": self.left}])
        self.tabs = []

    def cmux(self, binary, *args, workspace):
        self.assertEqual(workspace, "workspace:7")
        self.assertEqual(args[:3], ("--json", "--id-format", "both"))
        self.assertEqual(args[-2:], ("--workspace", workspace))
        if args[3] == "tree":
            data = {"windows": [{"workspaces": [self.workspace]}]}
        else:
            if not self.tabs:
                self.assertEqual(args[3:6], ("new-pane", "--direction", "right"))
                self.workspace["layout"] = dict(direction="horizontal", children=[
                    {"pane": {"id": self.left}}, {"pane": {"id": self.right}}])
                # Pane enumeration and current focus do not determine layout order.
                self.workspace["panes"].insert(0, dict(id=self.right, surfaces=self.tabs, focused=True))
            else:
                self.assertEqual(args[3:6], ("new-surface", "--pane", self.right))
            self.assertEqual(args[6:-2], ("--type", "terminal", "--focus", "false"))
            ref = f"surface:{len(self.tabs) + 2}"
            self.tabs.append(dict(id=f"tab-{ref}", ref=ref, type="terminal"))
            data = dict(workspace_id=self.workspace["id"], workspace_ref=workspace, type="terminal",
                        pane_id=self.right, surface_ref=ref)
        return subprocess.CompletedProcess([], 0, json.dumps(data), "")

    def test_parallel_launches_share_one_right_split_and_resume_only_the_named_tab(self):
        with patch("cmux_observer.cmux_command", side_effect=self.cmux) as calls:
            with ThreadPoolExecutor(max_workers=2) as pool:
                starts = list(pool.map(lambda _: role_surface("cmux", "workspace:7", None), range(2)))
            self.assertCountEqual(starts, [(self.right, "surface:2"), (self.right, "surface:3")])
            self.assertEqual(role_surface("cmux", "workspace:7", "surface:2"), (self.right, "surface:2"))
            self.assertEqual([call.args[4] for call in calls.call_args_list],
                             ["tree", "new-pane", "tree", "new-surface", "tree"])

    def test_unsafe_layout_or_stale_resume_stops_before_delivery(self):
        with patch("cmux_observer.cmux_command", side_effect=self.cmux) as calls, \
                patch("cmux_observer.result", return_value=0) as report:
            role_surface("cmux", "workspace:7", None)
            self.tabs[0]["type"] = "browser"
            for surface in ("surface:1", "surface:2", "surface:99", None):
                if surface is None:
                    self.workspace["layout"]["direction"] = "vertical"
                calls.reset_mock()
                launch(Namespace(workspace="workspace:7", surface=surface, resume_session=None), "cmux")
                self.assertEqual(report.call_args.kwargs["delivery"], "not-started")
                self.assertEqual([call.args[4] for call in calls.call_args_list], ["tree"])


class CompletionNoticesTest(unittest.TestCase):
    def test_managed_completion_preserves_receipt_without_notice(self):
        invocation = "22222222-2222-4222-8222-222222222222"
        session = "11111111-1111-4111-8111-111111111111"
        for code, outcome in ((0, "completed"), (7, "failed")):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                body = f"final('Assessment')\nsys.exit({code})\n"
                _, env, result, receipt = fixtures.PackageTest().runner_fixture(root, "claude", body)
                args = Namespace(workspace="workspace:7", surface="surface:2", role="code_reviewer",
                                 project=root / "project", prompt_file=receipt.parent / "prompt",
                                 result_file=result, completion_file=receipt, invocation_id=invocation,
                                 resume_session=session)
                env["TRIP_CMUX"] = "off"
                with patch.dict(os.environ, PYTHON=sys.executable, TRIP_CMUX="off"), patch(
                    "cmux_observer.cmux_command", return_value=subprocess.CompletedProcess([], 0)
                ) as calls, patch("cmux_observer.role_surface", return_value=("pane:2", args.surface)):
                    self.assertEqual(launch(args, "cmux"), 0)
                send = next(call.args for call in calls.call_args_list if call.args[1] == "send")
                run = subprocess.run(shlex.split(send[-1]), env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, code, run.stderr)
                record = json.loads(receipt.read_text())
                self.assertEqual((record["invocation_id"], record["native_session_id"]), (invocation, session))
                self.assertEqual((record["status"], record["provider_exit_code"]), (outcome, code))
                self.assertEqual(result.read_text(), "Assessment")
                expected = {key: record[key] for key in run_report.PROFILE_FIELDS}
                expected.update(project=str(args.project), role=args.role, invocation_id=invocation,
                                resume_session=session, result_file=str(result), completion_file=str(receipt))
                row = run_report.inspect_attempt(expected)
                self.assertEqual((row["exit_code"], row["artifact"]), (int(code != 0), "verified"))
                self.assertFalse(receipt.with_name(receipt.name + ".notice.json").exists())
                self.assertNotIn("[TRIP notice]", run.stderr)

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

    def test_blocked_probe_preserves_evidence_and_missing_context_never_creates_workspace(self):
        failure = subprocess.CompletedProcess([], 1, "", "No live cmux socket found")
        with patch.dict(os.environ, {"CODEX_SANDBOX": "seatbelt", "CMUX_SOCKET_PATH": "/tmp/cmux-test.sock"}, clear=True), patch(
            "cmux_observer.shutil.which", return_value="/bin/cmux"
        ), patch("cmux_observer.cmux_command", return_value=failure) as command, patch(
            "cmux_observer.Path.is_socket", return_value=True
        ), patch("cmux_observer.socket.socket") as socket_factory:
            socket_factory.return_value.__enter__.return_value.connect.side_effect = PermissionError(1, "Operation not permitted")
            details = {}
            self.assertEqual(available("auto", details), (None, "cmux-access-denied"))
            self.assertEqual(details["exit_code"], 1)
            self.assertEqual(details["stderr"], failure.stderr)
            self.assertEqual(details["sockets"][0]["errno"], 1)
            with patch.object(sys, "argv", ["observer", "probe"]), patch("cmux_observer.result", return_value=0) as report:
                main()
                self.assertEqual(report.call_args.kwargs["reason"], "cmux-access-denied")
            self.assertTrue(all(call.args == ("/bin/cmux", "ping") for call in command.call_args_list))
            socket_factory.return_value.__enter__.return_value.connect.side_effect = None
            self.assertEqual(available("on", {}), (None, "cmux-connection-failed"))
            command.side_effect = subprocess.TimeoutExpired("cmux", 5)
            self.assertEqual(available("auto", {}), (None, "cmux-probe-timeout"))
            command.side_effect = None
            command.return_value = subprocess.CompletedProcess([], 0, "PONG", "")
            self.assertEqual(available("auto", {}), ("/bin/cmux", None))
            command.reset_mock()
            self.assertEqual(available("off", {}), (None, "disabled"))
            command.assert_not_called()
        with patch.dict(os.environ, {"CMUX_CODEX_HOOKS_DISABLED": "1"}, clear=True), patch(
            "cmux_observer.cmux_command", return_value=subprocess.CompletedProcess([], 0, "OK workspace:7", "")
        ) as command, patch("cmux_observer.result", return_value=0) as report:
            args = Namespace(workspace=None, new_workspace=False, context="test", project=Path.cwd(), ledger=None)
            start(args, "/bin/cmux")
            report.assert_called_with(False, reason="workspace-required")
            command.assert_not_called()
            args.workspace = "workspace:7"
            start(args, "/bin/cmux")
            self.assertTrue(report.call_args.args[0])
            self.assertTrue(all(call.kwargs.get("workspace") == "workspace:7" for call in command.call_args_list))
            self.assertFalse(any(call.args[1] in ("new-workspace", "current-workspace") for call in command.call_args_list))
            command.reset_mock()
            args.workspace = None
            args.new_workspace = True
            start(args, "/bin/cmux")
            self.assertEqual(command.call_args_list[0].args[1], "new-workspace")
