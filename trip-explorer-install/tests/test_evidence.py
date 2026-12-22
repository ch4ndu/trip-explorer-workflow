from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_evidence import check_ledger


class EvidenceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.project = Path(self.temporary.name).resolve()
        (self.project / "source.txt").write_text("candidate\n")
        (self.project / "proof.txt").write_text("Observed the requested outcome.\n")
        self.inputs = {"source.txt": hashlib.sha256((self.project / "source.txt").read_bytes()).hexdigest()}
        self.ledger = {
            "schema_version": 1,
            "criteria": [{"id": "A1", "description": "Activity is visible before the final answer", "state": "implemented"}],
            "evidence": [{
                "id": "E1", "kind": "outcome", "status": "pass", "criteria": ["A1"],
                "artifact": "proof.txt", "inputs": self.inputs,
                "check": "Inspect the recorded event ordering", "scope": "focused",
            }],
            "findings": [],
            "gaps": [],
        }

    def test_decisions_preserve_unresolved_findings_and_missing_evidence(self) -> None:
        decision = {
            "id": "D1", "user": "owner", "instruction": "Accept this version despite F1",
            "scope": "all remaining reviews", "revision": "snapshot-2", "reason": "known risk",
            "gate": "acceptance", "outcome": "Accepted without independent verification",
            "verdict": "REQUEST_CHANGES", "review_deliveries": 13, "review_cap": 13, "evidence": ["E1"],
        }
        self.ledger["decisions"] = [decision]
        self.ledger["findings"] = [{"id": "F1", "disposition": "open"}]
        self.ledger["evidence"][0]["status"] = "blocked"
        report = check_ledger(self.project, self.ledger)
        self.assertEqual(report["decisions"], [decision])
        self.assertEqual(report["unresolved_findings"], ["F1"])
        self.assertEqual(self.codes(report), {"unresolved_finding", "acceptance_gap"})
        self.assertFalse(report["ledger_checks_passed"])

    def test_decisions_validate_task_spend_and_explicit_grant(self) -> None:
        grant = {
            "id": "D1", "user": "owner", "instruction": "Allow 25 more reviews",
            "scope": "retained reviewer", "revision": "plan-6", "reason": "new evidence",
            "gate": "plan_review", "outcome": "extended", "verdict": "missing",
            "evidence": [], "review_deliveries": 5, "extra_rounds": 25,
        }
        self.ledger["decisions"] = [grant]
        self.assertTrue(check_ledger(self.project, self.ledger)["ledger_checks_passed"])
        self.ledger["decisions"].append(dict(grant, id="D2", instruction="", evidence=["unknown"],
                                             review_deliveries=0, review_cap=4, extra_rounds=True))
        self.assertEqual(self.codes(check_ledger(self.project, self.ledger)),
                         {"schema", "unknown_reference", "review_spend", "review_cap", "review_grant"})

    def codes(self, report: dict) -> set[str]:
        return {problem["code"] for problem in report["problems"]}

    def run_cli(self, contents: str, *extra: str) -> subprocess.CompletedProcess[str]:
        (self.project / "ledger.json").write_text(contents)
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "check_evidence.py"), "--project", str(self.project), "--ledger", "ledger.json", *extra],
            capture_output=True, text=True, check=False,
        )

    def test_complete_ledger_passes_cli_without_mutating_evidence(self) -> None:
        before = {path.name: path.read_bytes() for path in self.project.iterdir()}
        result = self.run_cli(json.dumps(self.ledger), "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["ledger_checks_passed"])
        self.assertEqual(report["request_verification"][0]["status"], "evidenced")
        self.assertEqual(report["build_test_verification"], [])
        self.assertNotIn("ready", report)
        for name, contents in before.items():
            self.assertEqual((self.project / name).read_bytes(), contents)
        self.assertEqual({path.name for path in self.project.iterdir()}, set(before) | {"ledger.json"})

    def test_successful_builds_and_tests_do_not_replace_outcome_evidence(self) -> None:
        for kind in ("build", "test"):
            with self.subTest(kind=kind):
                self.ledger["evidence"][0]["kind"] = kind
                report = check_ledger(self.project, self.ledger)
                self.assertFalse(report["ledger_checks_passed"])
                self.assertEqual(report["request_verification"][0]["status"], "missing-outcome-evidence")
                self.assertEqual(report["build_test_verification"][0]["status"], "pass")

    def test_stale_or_missing_evidence_cannot_cover_outcome(self) -> None:
        for mutation, expected in (("stale", "stale_input"), ("missing-artifact", "artifact"), ("missing-input", "input"), ("failed", "acceptance_gap")):
            with self.subTest(mutation=mutation):
                ledger = copy.deepcopy(self.ledger)
                evidence = ledger["evidence"][0]
                if mutation == "stale":
                    evidence["inputs"]["source.txt"] = "0" * 64
                elif mutation == "missing-artifact":
                    evidence["artifact"] = "missing.txt"
                elif mutation == "missing-input":
                    evidence["inputs"] = {"missing.txt": "0" * 64}
                else:
                    evidence["status"] = "fail"
                report = check_ledger(self.project, ledger)
                self.assertFalse(report["ledger_checks_passed"])
                self.assertIn(expected, self.codes(report))
                self.assertEqual(report["request_verification"][0]["outcome_evidence"], [])

    def test_findings_require_disposition_and_evidence_or_accepted_deferral(self) -> None:
        for finding, expected in (
            ({"id": "F1", "disposition": "open"}, False),
            ({"id": "F1", "disposition": "fixed", "reason": "Repaired ordering", "evidence": ["E1"]}, True),
            ({"id": "F1", "disposition": "fixed", "reason": "Repaired ordering"}, False),
            ({"id": "F1", "disposition": "rejected", "reason": "Evidence shows the path cannot occur"}, True),
            ({"id": "F1", "disposition": "deferred", "reason": "Device unavailable", "accepted": False}, False),
            ({"id": "F1", "disposition": "deferred", "reason": "Device unavailable", "accepted": True, "approval": "User accepted the device gap"}, True),
        ):
            with self.subTest(finding=finding):
                self.ledger["findings"] = [finding]
                report = check_ledger(self.project, self.ledger)
                self.assertEqual(report["ledger_checks_passed"], expected)
                self.assertEqual(report["unresolved_findings"], [] if expected else ["F1"])

    def test_manual_gap_remains_explicit_after_user_accepts_deferral(self) -> None:
        self.ledger["criteria"][0]["state"] = "deferred"
        self.ledger["evidence"] = []
        self.ledger["gaps"] = [{"id": "G1", "kind": "manual", "criteria": ["A1"], "description": "Visual check pending", "accepted": False}]
        report = check_ledger(self.project, self.ledger)
        self.assertFalse(report["ledger_checks_passed"])
        self.assertIn("unaccepted_gap", self.codes(report))
        self.ledger["gaps"][0].update(accepted=True, approval="User explicitly accepted deferring visual verification")
        report = check_ledger(self.project, self.ledger)
        self.assertTrue(report["ledger_checks_passed"])
        self.assertEqual(report["request_verification"][0]["status"], "accepted-gap")
        self.assertEqual(report["accepted_gaps"][0]["description"], "Visual check pending")
        del self.ledger["gaps"][0]["approval"]
        self.assertFalse(check_ledger(self.project, self.ledger)["ledger_checks_passed"])

    def test_duplicate_broad_check_warns_unless_reason_is_recorded(self) -> None:
        evidence = self.ledger["evidence"][0]
        evidence.update(scope="broad", platform="macOS")
        duplicate = copy.deepcopy(evidence)
        duplicate["id"] = "E2"
        self.ledger["evidence"].append(duplicate)
        report = check_ledger(self.project, self.ledger)
        self.assertTrue(report["ledger_checks_passed"])
        self.assertIn("repeated_broad_check", self.codes(report))
        duplicate["invalidation_reason"] = "External service state changed; inputs alone do not capture it"
        self.assertNotIn("repeated_broad_check", self.codes(check_ledger(self.project, self.ledger)))
        del duplicate["invalidation_reason"]
        duplicate["platform"] = "Linux"
        self.assertNotIn("repeated_broad_check", self.codes(check_ledger(self.project, self.ledger)))

    def test_escaping_and_symlinked_evidence_paths_fail(self) -> None:
        (self.project / "link.txt").symlink_to(self.project / "proof.txt")
        (self.project / "linked-dir").symlink_to(self.project, target_is_directory=True)
        for path in ("../proof.txt", str(self.project.parent / "outside.txt"), "link.txt", "linked-dir/proof.txt"):
            for field in ("artifact", "inputs"):
                with self.subTest(path=path, field=field):
                    ledger = copy.deepcopy(self.ledger)
                    ledger["evidence"][0][field] = path if field == "artifact" else {path: "0" * 64}
                    report = check_ledger(self.project, ledger)
                    self.assertFalse(report["ledger_checks_passed"])
                    self.assertIn("artifact" if field == "artifact" else "input", self.codes(report))

    def test_bad_schemas_and_references_never_pass(self) -> None:
        variants = [None, {}, [], {**self.ledger, "schema_version": True}, {**self.ledger, "criteria": []}]
        for field, value in (("status", "ok"), ("criteria", ["unknown"]), ("inputs", {}), ("kind", "anything"), ("elapsed_seconds", float("inf"))):
            ledger = copy.deepcopy(self.ledger)
            ledger["evidence"][0][field] = value
            variants.append(ledger)
        duplicate = copy.deepcopy(self.ledger)
        duplicate["evidence"].append(copy.deepcopy(duplicate["evidence"][0]))
        variants.append(duplicate)
        for ledger in variants:
            with self.subTest(ledger=ledger):
                self.assertFalse(check_ledger(self.project, ledger)["ledger_checks_passed"])

    def test_malformed_json_is_reported_cleanly_and_commands_are_not_executed(self) -> None:
        for contents in ("{", '{"schema_version":NaN}', '{"schema_version":0,"schema_version":1}', "[]"):
            with self.subTest(contents=contents):
                result = self.run_cli(contents, "--json")
                self.assertEqual(result.returncode, 1)
                self.assertFalse(json.loads(result.stdout)["ledger_checks_passed"])
                self.assertNotIn("Traceback", result.stderr)
        self.ledger["evidence"][0]["check"] = f"touch {self.project / 'must-not-exist'}"
        result = self.run_cli(json.dumps(self.ledger))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Outcome A1: evidenced", result.stdout)
        self.assertFalse((self.project / "must-not-exist").exists())

    def test_ledger_itself_must_be_contained_and_not_symlinked(self) -> None:
        (self.project / "ledger.json").write_text(json.dumps(self.ledger))
        (self.project / "alias.json").symlink_to(self.project / "ledger.json")
        for value in ("../outside.json", "alias.json", "missing.json"):
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "check_evidence.py"), "--project", str(self.project), "--ledger", value, "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertFalse(json.loads(result.stdout)["ledger_checks_passed"])
            self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
