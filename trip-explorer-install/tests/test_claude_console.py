from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from claude_console import ClaudeConsole, terminal_text


SESSION = "11111111-1111-4111-8111-111111111111"


class ClaudeConsoleTest(unittest.TestCase):
    def feed(self, events: list[object]) -> tuple[ClaudeConsole, str]:
        console = ClaudeConsole(SESSION)
        output = io.StringIO()
        with redirect_stdout(output):
            for event in events:
                console.accept(json.dumps(event).encode())
            console.finish()
        return console, output.getvalue()

    def result(self, **changes: object) -> dict:
        return dict(type="result", subtype="success", is_error=False, session_id=SESSION, result="FINAL", **changes)

    def test_public_activity_and_clean_final_with_private_blocks_omitted(self) -> None:
        console, output = self.feed([
            dict(type="system", subtype="init", session_id=SESSION, model="exact-model", apiKeySource="PRIVATE_METADATA"),
            dict(type="assistant", message=dict(content=[dict(type="thinking", thinking="PRIVATE_REASONING"), dict(type="text", text="Checking the file."), dict(type="tool_use", id="r", name="Read", input=dict(file_path="sample.txt"))])),
            dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="r", content="FILE_CONTENTS")])),
            dict(type="assistant", message=dict(content=[dict(type="tool_use", id="b", name="Bash", input=dict(command="printf check"))])),
            dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="b", content="check")])),
            dict(type="assistant", message=dict(content=[dict(type="text", text="FINAL")])),
            self.result(),
        ])
        self.assertIsNone(console.error)
        self.assertEqual(console.result, "FINAL")
        self.assertEqual(console.session_id, SESSION)
        self.assertIn("[Tool start] Read | file_path: sample.txt", output)
        self.assertIn("[Tool done] Read", output)
        self.assertIn("command: printf check", output)
        self.assertIn("[Tool done] Bash\ncheck", output)
        self.assertEqual(output.count("FINAL"), 1)
        for private in ("PRIVATE_REASONING", "PRIVATE_METADATA", "FILE_CONTENTS"):
            self.assertNotIn(private, output)

    def test_protocol_errors_never_become_success(self) -> None:
        failed_result = self.result()
        failed_result.update(is_error=True, subtype="error_during_execution")
        wrong_session = self.result()
        wrong_session["session_id"] = "22222222-2222-4222-8222-222222222222"
        empty = self.result()
        empty["result"] = ""
        for events in ([], [failed_result], [wrong_session], [empty], [self.result(), self.result()], [[], self.result()]):
            with self.subTest(events=events):
                console, _ = self.feed(events)
                self.assertIsNotNone(console.error)

    def test_malformed_raw_event_is_not_echoed_and_tool_errors_are_visible(self) -> None:
        console = ClaudeConsole(SESSION)
        output = io.StringIO()
        with redirect_stdout(output):
            console.accept(b'{"thinking":"PRIVATE_MALFORMED"')
            console.accept(json.dumps(dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="unknown", is_error=True, content="permission denied")]))).encode())
        self.assertIsNotNone(console.error)
        self.assertNotIn("PRIVATE_MALFORMED", output.getvalue())
        self.assertIn("[Tool failed] tool\npermission denied", output.getvalue())

    def test_terminal_controls_removed_and_long_output_bounded(self) -> None:
        self.assertEqual(terminal_text("\x1b[31mred\x1b[0m\x00\x1b]0;title\x07"), "red")
        self.assertEqual(terminal_text("abcdef", 3), "abc\n[output truncated]")

    def test_result_usage_is_numeric_allowlisted_and_never_added_to_final_answer(self) -> None:
        result = self.result(total_cost_usd=0.25, modelUsage={"model": {"inputTokens": 5, "outputTokens": 8}},
                             usage={"input_tokens": 3, "output_tokens": 8, "metadata": "PRIVATE"})
        console, output = self.feed([result])
        self.assertEqual(console.result, "FINAL")
        self.assertEqual(output.strip(), "FINAL")
        self.assertEqual(console.usage["estimated_cost_usd"], 0.25)
        self.assertEqual(console.usage["scope"], "session-cumulative")
        self.assertEqual(console.usage["tokens"], {"input_tokens": 5, "output_tokens": 8})
        self.assertNotIn("PRIVATE", json.dumps(console.usage))
        result["session_id"] = "wrong"
        console, _ = self.feed([result])
        self.assertFalse(console.usage["available"])

    def test_failed_result_can_report_usage_but_crash_and_duplicate_are_unknown(self) -> None:
        result = self.result(total_cost_usd=0.3)
        result.update(is_error=True, subtype="error_max_turns")
        console, _ = self.feed([result])
        self.assertIsNotNone(console.error)
        self.assertEqual(console.usage["estimated_cost_usd"], 0.3)
        result["subtype"] = "error_during_execution"
        console, _ = self.feed([result])
        self.assertFalse(console.usage["available"])
        console, _ = self.feed([self.result(total_cost_usd=0.3), self.result(total_cost_usd=0.3)])
        self.assertFalse(console.usage["available"])


if __name__ == "__main__":
    unittest.main()
