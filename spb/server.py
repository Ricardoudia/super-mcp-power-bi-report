"""MCP server over stdio (JSON-RPC 2.0), stdlib only.

Two framings are accepted: newline-delimited JSON (what the MCP spec uses) and
Content-Length headers (what some older clients send). The reply uses whichever
the client used, so the server works with any MCP host without configuration.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from typing import Any, BinaryIO

from . import tools as tools_mod
from .util import SPBError

VERSION = "0.1.0"
SERVER_NAME = "spb-powerbi"

INSTRUCTIONS = (
    "SPB builds Power BI reports on disk (PBIP/PBIR) with a design system. "
    "Typical flow: spb_open -> spb_read_model (learn entity/property names) -> "
    "spb_compose_page (kpis/charts/tables/slicers) -> spb_audit -> spb_preview. "
    "Every write is snapshotted: spb_undo reverts one step. "
    "SPB does NOT author the semantic model: measures, calculated columns, relationships and "
    "DAX belong to Microsoft's powerbi-modeling-mcp — use it, then come back here to compose the report. "
    "To reproduce a reference screen, do NOT write layout code: read the reference, emit "
    "`background` (base + layers + slots) and place components/visuals by `slot`, then ",
    "spb_compose_page, spb_preview and iterate the spec. For rich HTML/CSS components "
    "use spb_enable_html_content once, then spb_add_html_component or the `html` block of "
    "spb_compose_page — values stay live through DAX."
)


class Framing:
    def __init__(self) -> None:
        self.mode = "line"


def _error(image_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": image_id, "error": {"code": code, "message": message}}
    if data is not None:
        payload["error"]["data"] = data
    return payload


def _result(image_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": image_id, "result": result}


# ---------------------------------------------------------------- transport

def read_message(stream: BinaryIO, framing: Framing) -> dict[str, Any] | None:
    line = stream.readline()
    if not line:
        return None
    stripped = line.strip()
    if stripped.lower().startswith(b"content-length:"):
        framing.mode = "content-length"
        length = 0
        header = stripped
        while header:
            if header.lower().startswith(b"content-length:"):
                try:
                    length = int(header.split(b":", 1)[1].strip())
                except ValueError:
                    return None
            header = stream.readline().strip()
        body = stream.read(length)
        return json.loads(body.decode("utf-8")) if body else None
    if not stripped:
        return read_message(stream, framing)
    framing.mode = "line"
    try:
        return json.loads(stripped.decode("utf-8"))
    except json.JSONDecodeError:
        return None


def write_message(stream: BinaryIO, payload: dict[str, Any], framing: Framing) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framing.mode == "content-length":
        stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    else:
        stream.write(body + b"\n")
    stream.flush()


# ---------------------------------------------------------------- dispatch

def handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    params = message.get("params") or {}
    request_id = message.get("id")

    if method == "initialize":
        return _result(
            request_id,
            {
                "protocolVersion": params.get("protocolVersion") or "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": VERSION},
                "instructions": INSTRUCTIONS,
            },
        )

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": tools_mod.public_tools()})
    if method in ("resources/list",):
        return _result(request_id, {"resources": []})
    if method in ("prompts/list",):
        return _result(request_id, {"prompts": []})
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not name:
            return _error(request_id, -32602, "tools/call requires params.name")
        try:
            payload = tools_mod.call_tool(str(name), arguments)
            text = json.dumps(payload, ensure_ascii=False, default=str)
            return _result(
                request_id,
                {
                    "content": [{"type": "text", "text": text}],
                    "structuredContent": payload,
                    "isError": False,
                },
            )
        except SPBError as exc:
            return _result(
                request_id,
                {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "structuredContent": {"error": str(exc)},
                    "isError": True,
                },
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the caller, logged to stderr
            traceback.print_exc(file=sys.stderr)
            return _result(
                request_id,
                {
                    "content": [{"type": "text", "text": f"Internal error in {name}: {exc}"}],
                    "structuredContent": {"error": str(exc), "tool": name},
                    "isError": True,
                },
            )

    if request_id is None:
        return None
    return _error(request_id, -32601, f"Method not found: {method}")


# ---------------------------------------------------------------- entry point

def serve(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None) -> int:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    framing = Framing()
    while True:
        try:
            message = read_message(stdin, framing)
        except Exception:  # noqa: BLE001 - malformed input closes the session
            traceback.print_exc(file=sys.stderr)
            return 1
        if message is None:
            return 0
        response = handle(message)
        if response is not None:
            write_message(stdout, response, framing)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spb-powerbi", description="SPB — Super Power BI MCP server")
    parser.add_argument("--version", action="version", version=f"{SERVER_NAME} {VERSION}")
    parser.add_argument("--list-tools", action="store_true", help="Print the tool catalogue and exit.")
    args = parser.parse_args(argv)
    if args.list_tools:
        for tool in tools_mod.public_tools():
            print(f"{tool['name']}: {tool['description']}")
        return 0
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
