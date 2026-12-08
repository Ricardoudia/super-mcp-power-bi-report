from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ProtocolTest(unittest.TestCase):
    """Exercises the stdio JSON-RPC transport end to end."""

    def _session(self, requests: list[dict]) -> list[dict]:
        process = subprocess.Popen(
            [sys.executable, "-m", "spb.server"],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        killed = threading.Event()

        def watchdog() -> None:
            if killed.wait(20):
                return
            process.kill()

        thread = threading.Thread(target=watchdog, daemon=True)
        thread.start()
        responses: list[dict] = []
        try:
            for request in requests:
                assert process.stdin is not None
                process.stdin.write(json.dumps(request) + "\n")
                process.stdin.flush()
                assert process.stdout is not None
                line = process.stdout.readline()
                if line:
                    responses.append(json.loads(line))
        finally:
            killed.set()
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        return responses

    def test_initialize_and_list(self) -> None:
        responses = self._session(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            ]
        )
        self.assertEqual(len(responses), 2)
        init = responses[0]["result"]
        self.assertEqual(init["serverInfo"]["name"], "spb-powerbi")
        self.assertIn("tools", init["capabilities"])
        tools = responses[1]["result"]["tools"]
        names = {tool["name"] for tool in tools}
        self.assertIn("spb_compose_page", names)
        self.assertIn("spb_audit", names)

    def test_call_tool_error_is_reported(self) -> None:
        responses = self._session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "spb_info", "arguments": {}},
                }
            ]
        )
        result = responses[0]["result"]
        self.assertTrue(result["isError"])
        self.assertIn("No project is loaded", result["content"][0]["text"])

    def test_unknown_method(self) -> None:
        responses = self._session([{"jsonrpc": "2.0", "id": 4, "method": "nope/nothing"}])
        self.assertEqual(responses[0]["error"]["code"], -32601)

    def test_notification_gets_no_reply(self) -> None:
        process = subprocess.Popen(
            [sys.executable, "-m", "spb.server"],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        try:
            assert process.stdin is not None and process.stdout is not None
            process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}) + "\n")
            process.stdin.flush()
            line = process.stdout.readline()
            payload = json.loads(line)
            self.assertEqual(payload["id"], 9)
            self.assertEqual(payload["result"], {})
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    unittest.main()
