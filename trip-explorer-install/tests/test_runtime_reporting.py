from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from run_report import RUNNER_STAGING, RuntimeStatus, aggregate, atomic_json, claude_usage, read_runs, status_path, timestamp
import run_report
import test_package as fixtures


SESSION = "11111111-1111-4111-8111-111111111111"


class RuntimeReportingTest(unittest.TestCase):
    def receipt(self, project: Path, name: str, *, session: str = SESSION, cost: object = 1.0,
                tokens: object = 10, role: str = "code_reviewer", day: int = 1) -> tuple[Path, dict]:
        project = project.resolve()
        path = project / ".local/trip-explorer" / (name + ".json")
        status = RuntimeStatus(path, dict(project=str(project), role=role, profile="profile", provider="anthropic",
                                         adapter="claude-cli", model="exact"), structured_tools=True)
        status.activity("tool_start", "Read")
        record = {**status.finish("completed"), "status": "completed", "exit_code": 0,
                  "native_session_id": session, "ended_at": f"2026-10-{day:02d}T00:00:00+00:00",
                  "usage": claude_usage({"total_cost_usd": cost, "modelUsage": {"exact": {"inputTokens": tokens}}})}
        atomic_json(path, record)
        status.publish()
        return path, record

    def test_targeted_attempt_binds_caller_uuid_and_result_without_history(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project = root / "project"
            args, env, _, _ = fixtures.PackageTest().runner_fixture(root, "claude", "final('FINAL')\n")
            helper = Path(run_report.__file__).with_name("prepare_launch.py")
            prepared = subprocess.run([sys.executable, str(helper), "--project", str(project),
                                       "--role", "code_reviewer", "--prompt-file", args[args.index("--prompt-file") + 1]],
                                      env=env, capture_output=True, check=True, timeout=10)
            launch = json.loads(prepared.stdout)
            source, digest = Path(launch["expect"]), launch["expect_sha256"]
            attempts = run_report.load_expectations(project, source, digest)
            expected, = attempts
            result, receipt = Path(expected["result_file"]), Path(expected["completion_file"])
            self.assertFalse(receipt.exists())
            subprocess.run(launch["argv"], env=env, capture_output=True, check=True, timeout=10)
            self.assertEqual(json.loads(receipt.read_text())["invocation_id"], expected["invocation_id"])
            with patch.object(run_report, "runtime_records", side_effect=AssertionError):
                # Hold back publication while the foreground manager wait is interrupted.
                pending = receipt.rename(receipt.with_name("pending.json"))
                argv = ["run_report.py", "--project", str(project), "--expect", str(source),
                        "--expect-sha256", digest, "--wait-seconds", "30"]
                with patch.object(sys, "argv", argv), patch.object(run_report.time, "sleep", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        run_report.main()
                self.assertFalse(receipt.exists())
                pending.rename(receipt)
                self.assertEqual(run_report.wait_for_attempts(attempts, 0)[0]["exit_code"], 0)
                source.write_bytes(source.read_bytes() + b" ")
                self.assertEqual(run_report.load_expectations(project, source), attempts)
                with patch.object(sys, "argv", argv), patch.object(run_report, "wait_for_attempts", side_effect=AssertionError):
                    self.assertEqual(run_report.main(), 2)
                status_path(receipt).unlink()
                self.assertEqual(run_report.inspect_attempt(expected)["exit_code"], 0)
                stale = dict(expected, invocation_id="22222222-2222-4222-8222-222222222222")
                self.assertEqual(run_report.inspect_attempt(stale)["exit_code"], 2)
                result.write_text("changed")
                row = run_report.inspect_attempt(expected)
                self.assertEqual((row["exit_code"], row["artifact"]), (2, "invalid"))

    def test_activity_is_durable_before_final_and_contains_no_tool_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fixture = fixtures.PackageTest()
            body = "emit(dict(type='assistant',message=dict(content=[dict(type='thinking',thinking='PRIVATE_THOUGHT'),dict(type='tool_use',id='t',name='Read',input=dict(file_path='PRIVATE_PATH',secret='PRIVATE_ARGUMENT'))])))\nsys.stdin.readline()\nemit(dict(type='user',message=dict(content=[dict(type='tool_result',tool_use_id='t',content='PRIVATE_CONTENT')])))\nfinal('FINAL')\n"
            args, env, result, receipt = fixture.runner_fixture(root, "claude", body)
            project = root / "project"
            with subprocess.Popen([sys.executable, *args], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(process.stdout, selectors.EVENT_READ)
                        output = b""
                        while b"[Tool start]" not in output:
                            self.assertTrue(selector.select(timeout=5))
                            output += os.read(process.stdout.fileno(), 4096)
                    self.assertFalse(receipt.exists())
                    self.assertFalse(result.exists())
                    state = json.loads(status_path(receipt).read_text())
                    self.assertEqual(state["tool_counts"]["Read"]["started"], 1)
                    self.assertEqual(state["delivery_state"], "dispatched")
                    self.assertIsNotNone(state["dispatched_at"])
                    self.assertIsNone(state["provider_exited_at"])
                    self.assertIsNotNone(state["first_activity_at"])
                    self.assertGreaterEqual(state["last_activity_seconds"], state["first_activity_seconds"])
                    self.assertEqual(read_runs(project)[0]["status"], "unknown")
                    for marker in ("PRIVATE_PATH", "PRIVATE_ARGUMENT", "PRIVATE_CONTENT", "PRIVATE_THOUGHT"):
                        self.assertNotIn(marker, json.dumps(state))
                    stdout, stderr = process.communicate(input=b"continue\n", timeout=5)
                    self.assertEqual(process.returncode, 0, stderr)
                    self.assertIn(b"[TRIP completion]", stdout)
                    self.assertEqual(result.read_text(), "FINAL")
                    run = read_runs(project)[0]
                    self.assertEqual(run["status"], "completed")
                    self.assertTrue(run["completion_authoritative"])
                    self.assertEqual(run["delivery_state"], "exited")
                    self.assertEqual(run["provider_exit_code"], 0)
                    self.assertEqual(run["tool_counts"]["Read"]["completed"], 1)
                    self.assertGreaterEqual(run["duration_seconds"], run["last_activity_seconds"])
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()

    def test_final_receipt_is_authoritative_and_missing_or_mismatched_receipt_is_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, record = self.receipt(project, "run")
            state = json.loads(status_path(receipt).read_text())
            state.update(state="failed", duration_seconds=999)
            atomic_json(status_path(receipt), state)
            self.assertEqual(read_runs(project)[0]["status"], "completed")
            self.assertNotEqual(read_runs(project)[0]["duration_seconds"], 999)
            receipt.unlink()
            self.assertEqual(read_runs(project)[0]["status"], "unknown")
            self.assertFalse(read_runs(project)[0]["usage"]["available"])
            record["invocation_id"] = "22222222-2222-4222-8222-222222222222"
            atomic_json(receipt, record)
            self.assertEqual(read_runs(project)[0]["status"], "unknown")

    def test_history_keeps_terminal_receipt_when_status_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, record = self.receipt(project, "run")
            for key in ("delivery_state", "dispatched_at", "provider_exited_at"):
                del record[key]
            record["provider_exit_code"] = 0
            atomic_json(receipt, record)
            status_path(receipt).unlink()
            (receipt.parent / "unrelated.json").write_text(json.dumps({"private": "DO_NOT_REPORT"}))
            runs = read_runs(project)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["status"], "completed")
            self.assertTrue(runs[0]["completion_authoritative"])
            self.assertEqual(runs[0]["delivery_state"], "unknown")
            self.assertIsNone(runs[0]["provider_exit_code"])
            self.assertEqual(runs[0]["last_observed_state"], "status-file-unavailable")
            self.assertNotIn("DO_NOT_REPORT", json.dumps(runs))
            for name in ("extensionless-receipt", "review.adapter", "review.direct", "review.provider-result"):
                with self.subTest(name=name):
                    receipt = receipt.rename(receipt.with_name(name))
                    run, = read_runs(project)
                    self.assertEqual(run["status"], "completed")
                    self.assertTrue(run["completion_authoritative"])
                    self.assertEqual(run["completion_file"], str(receipt))
                    self.assertTrue(run["usage"]["available"])

    def test_history_ignores_private_adapter_output_even_with_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, record = self.receipt(project, "run")
            status_path(receipt).unlink()
            staged = receipt.parent / RUNNER_STAGING / record["invocation_id"] / "attempt/review.adapter"
            atomic_json(staged, record)
            atomic_json(status_path(staged), {**record, "record_type": "trip-role-status"})
            self.assertEqual([run["completion_file"] for run in read_runs(project)], [str(receipt)])
            status_path(staged).unlink()
            self.assertEqual([run["completion_file"] for run in read_runs(project)], [str(receipt)])

    def test_pre_dispatch_rejection_requires_persisted_terminal_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary).resolve()
            receipt = project / ".local/trip-explorer/receipt.json"
            tracker = RuntimeStatus(receipt, dict(project=str(project), role="plan_reviewer", profile="profile",
                                                  provider="openai", adapter="codex-cli", model="exact"),
                                    structured_tools=False)
            tracker.rejected_before_dispatch()
            record = {**tracker.finish("failed"), "status": "failed", "exit_code": 1}
            tracker.publish()
            run = read_runs(project)[0]
            self.assertEqual(run["delivery_state"], "unknown")
            self.assertIn("ambiguous", run["guidance"])
            atomic_json(receipt, record)
            self.assertEqual(read_runs(project)[0]["delivery_state"], "pre-dispatch-failed")
            atomic_json(receipt, {**record, "status_persistence": "failed"})
            run = read_runs(project)[0]
            self.assertEqual(run["delivery_state"], "unknown")
            self.assertIn("ambiguous", run["guidance"])

    def test_incomplete_persistence_leaves_delivery_unknown_after_exit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, record = self.receipt(project, "run")
            observations = {"delivery_state": "exited", "dispatched_at": record["started_at"],
                            "provider_exited_at": record["ended_at"], "provider_exit_code": 0}
            receipt.unlink()
            status = status_path(receipt)
            state = json.loads(status.read_text())
            atomic_json(status, {**state, **observations})
            run = read_runs(project)[0]
            self.assertFalse(run["completion_authoritative"])
            self.assertIsNotNone(run["provider_exited_at"])
            self.assertEqual(run["delivery_state"], "unknown")

            atomic_json(receipt, {**record, **observations, "status_persistence": "failed"})
            run = read_runs(project)[0]
            self.assertTrue(run["completion_authoritative"])
            self.assertEqual(run["delivery_state"], "unknown")
            self.assertIsNone(run["provider_exit_code"])

    def test_latest_session_snapshot_is_counted_once_and_scope_remains_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            self.receipt(project, "first", cost=1.0, tokens=10)
            self.receipt(project, "second", cost=3.0, tokens=30, day=2)
            self.receipt(project, "independent", session="22222222-2222-4222-8222-222222222222", cost=0.5, tokens=5)
            summary = aggregate(read_runs(project))
            group = summary["groups"][0]
            self.assertEqual(group["invocations"], 3)
            self.assertEqual(group["estimated_cost_usd"], 3.5)
            self.assertEqual(group["tokens"]["input_tokens"], 35)
            self.assertEqual(group["cost_sessions_known"], 2)
            self.assertEqual(group["token_sessions_known"]["output_tokens"], 0)
            self.assertIn("not workflow wall time", summary["duration_basis"])

    def test_malformed_and_regressing_usage_is_not_invented_or_summed(self) -> None:
        parsed = claude_usage({"total_cost_usd": float("nan"), "modelUsage": {"PRIVATE_MODEL": {
            "inputTokens": True, "outputTokens": -1, "cacheReadInputTokens": "10"}},
            "usage": {"input_tokens": 3, "output_tokens": float("inf"), "private": "PRIVATE"}})
        self.assertNotIn("estimated_cost_usd", parsed)
        self.assertNotIn("tokens", parsed)
        self.assertEqual(parsed["main_loop"]["tokens"], {"input_tokens": 3})
        self.assertEqual(parsed["main_loop"]["scope"], "invocation-main-loop")
        self.assertNotIn("PRIVATE", json.dumps(parsed))
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            self.receipt(project, "first", cost=3, tokens=30)
            self.receipt(project, "second", cost=1, tokens=10, day=2)
            summary = aggregate(read_runs(project))
            self.assertEqual(summary["groups"][0]["cost_sessions_known"], 0)
            self.assertEqual(summary["unattributable_or_uncertain_sessions"], 1)

    def test_cross_role_session_is_not_attributed_and_unknown_provider_metrics_stay_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            self.receipt(project, "first", role="explorer")
            self.receipt(project, "second", role="code_reviewer", day=2)
            summary = aggregate(read_runs(project))
            self.assertEqual(summary["unattributable_or_uncertain_sessions"], 1)
            self.assertTrue(all(group["cost_sessions_known"] == 0 for group in summary["groups"]))
            receipt, record = self.receipt(project, "codex", session="33333333-3333-4333-8333-333333333333")
            record["usage"] = {"available": False, "source": "unavailable", "scope": "unknown"}
            atomic_json(receipt, record)
            self.assertFalse(next(run for run in read_runs(project) if run["completion_file"] == str(receipt))["usage"]["available"])

    def test_report_cli_is_read_only_and_does_not_follow_symlink_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            self.receipt(project, "good")
            runtime = project / ".local/trip-explorer"
            (runtime / "bad.json.status.json").symlink_to(runtime / "good.json.status.json")
            before = {path: path.read_bytes() for path in runtime.iterdir() if not path.is_symlink()}
            result = fixtures.command(str(fixtures.SCRIPTS / "run_report.py"), "--project", str(project), "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)["runs"]), 1)
            self.assertEqual(before, {path: path.read_bytes() for path in runtime.iterdir() if not path.is_symlink()})

    def test_unavailable_cumulative_usage_is_distinct_from_ambiguity_and_main_loop_usage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            self.receipt(project, "valid", cost=2, tokens=20)
            for index, usage in enumerate(({}, {"usage": {"input_tokens": 7}}), start=2):
                receipt, record = self.receipt(project, f"missing-{index}", session=f"00000000-0000-4000-8000-{index:012d}")
                record["usage"] = claude_usage(usage)
                atomic_json(receipt, record)
            shared = "00000000-0000-4000-8000-000000000004"
            self.receipt(project, "ambiguous-first", session=shared, role="explorer", cost=100)
            self.receipt(project, "ambiguous-second", session=shared, cost=200, day=2)
            summary = aggregate(read_runs(project))
            self.assertEqual(summary["unavailable_usage_sessions"], 2)
            self.assertEqual(summary["ambiguous_usage_sessions"], 1)
            self.assertEqual(summary["unattributable_or_uncertain_sessions"], 3)
            group = next(group for group in summary["groups"] if group["role"] == "code_reviewer")
            self.assertEqual(group["estimated_cost_usd"], 2)
            self.assertEqual(group["tokens"]["input_tokens"], 20)
            self.assertEqual(group["session_usage_snapshots"], 1)
            self.assertEqual(group["main_loop_tokens"]["input_tokens"], 7)
            result = fixtures.command(str(fixtures.SCRIPTS / "run_report.py"), "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Sessions with unavailable cumulative usage: 2", result.stdout)
            self.assertIn("Excluded sessions with ambiguous attribution or ordering: 1", result.stdout)

    def test_notice_failure_preserves_success_and_invalid_workspace_prevents_launch(self) -> None:
        for workspace in ("workspace:7", "--other-workspace"):
            with self.subTest(workspace=workspace), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = fixtures.PackageTest().runner_fixture(root, "claude", "final('FINAL')\n")
                env["TRIP_CMUX"] = "off"
                run = fixtures.command(*args, "--notify-workspace=" + workspace, env=env)
                if workspace == "workspace:7":
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(json.loads(receipt.read_text())["status"], "completed")
                    self.assertEqual(result.read_text(), "FINAL")
                    self.assertIn("notification unavailable", run.stderr)
                    notice = json.loads(receipt.with_name(receipt.name + ".notice.json").read_text())
                    self.assertEqual((notice["workspace"], notice["active"]), (workspace, False))
                else:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertFalse((root / "args.json").exists())
                    failed = json.loads(receipt.read_text())
                    self.assertEqual(failed["delivery_state"], "pre-dispatch-failed")
                    self.assertEqual(failed["result_file"], str(result.resolve()))
                    self.assertIsNone(failed["provider_exit_code"])
                    self.assertFalse(result.exists())

    def test_unknown_human_metrics_missing_project_and_symlink_local_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, record = self.receipt(project, "run")
            record["usage"] = {"available": False, "source": "unavailable", "scope": "unknown"}
            atomic_json(receipt, record)
            result = fixtures.command(str(fixtures.SCRIPTS / "run_report.py"), "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("estimated cost unknown (0 sessions known)", result.stdout)
            self.assertIn("output_tokens=unknown", result.stdout)
            result = fixtures.command(str(fixtures.SCRIPTS / "run_report.py"), "--project", str(project / "missing"))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot read project directory", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        with tempfile.TemporaryDirectory() as temporary, tempfile.TemporaryDirectory() as external:
            project = Path(temporary)
            (project / ".local").symlink_to(Path(external), target_is_directory=True)
            with patch.object(Path, "rglob", side_effect=AssertionError("must not traverse symlink .local")):
                self.assertEqual(read_runs(project), [])

    def test_timestamps_normalize_offsets_and_invalid_or_tied_endings_are_uncertain(self) -> None:
        self.assertEqual(timestamp("2026-10-01T23:45:00Z"), "2026-10-01T23:45:00.000000+00:00")
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            first, record1 = self.receipt(project, "first", cost=1, tokens=10)
            second, record2 = self.receipt(project, "second", cost=2, tokens=20)
            record1["ended_at"] = "2026-10-02T00:30:00+01:00"
            record2["ended_at"] = "2026-10-01T23:45:00+00:00"
            atomic_json(first, record1)
            atomic_json(second, record2)
            summary = aggregate(read_runs(project))
            self.assertEqual(summary["groups"][0]["estimated_cost_usd"], 2)
            self.assertEqual(summary["unattributable_or_uncertain_sessions"], 0)
            for ending in ("PRIVATE_TIMESTAMP_NOT_A_DATE", "2026-10-02T00:45:00", "2026-10-02T00:30:00+01:00"):
                with self.subTest(ending=ending):
                    record2["ended_at"] = ending
                    record2["last_activity"] = "PRIVATE_ACTIVITY"
                    atomic_json(second, record2)
                    runs = read_runs(project)
                    self.assertNotIn("PRIVATE", json.dumps(runs))
                    self.assertIsNone(next(run for run in runs if run["completion_file"] == str(second))["last_activity"])
                    summary = aggregate(runs)
                    self.assertIsNone(summary["groups"][0]["estimated_cost_usd"])
                    self.assertEqual(summary["unattributable_or_uncertain_sessions"], 1)

    def test_initial_status_is_an_exclusive_claim_without_overwriting_another_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / "completion.json"
            identity = dict(project=str(Path(temporary).resolve()), role="code_reviewer", profile="profile", provider="anthropic", adapter="claude-cli", model="exact")
            def start() -> str | None:
                try:
                    return RuntimeStatus(receipt, identity, structured_tools=True).value["invocation_id"]
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=2) as pool:
                claims = list(pool.map(lambda _: start(), range(2)))
            winners = [claim for claim in claims if claim is not None]
            self.assertEqual(len(winners), 1)
            before = status_path(receipt).read_bytes()
            self.assertEqual(json.loads(before)["invocation_id"], winners[0])
            self.assertIsNone(start())
            self.assertEqual(status_path(receipt).read_bytes(), before)
            self.assertEqual(list(Path(temporary).iterdir()), [status_path(receipt)])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes are unavailable")
    def test_report_skips_fifo_without_opening_it(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            receipt, _ = self.receipt(project, "good")
            fifo = receipt.parent / "unknown.json"
            os.mkfifo(fifo)
            original = Path.read_text
            def guarded(path: Path, *args, **kwargs):
                self.assertNotEqual(path, fifo, "report must not open a named pipe")
                return original(path, *args, **kwargs)
            with patch.object(Path, "read_text", guarded):
                self.assertEqual(len(read_runs(project)), 1)


if __name__ == "__main__":
    unittest.main()
