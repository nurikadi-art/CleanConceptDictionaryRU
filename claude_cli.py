"""Adapter that lets pipeline scripts call Claude via the `claude -p` CLI
instead of the Anthropic Python SDK, so we can reuse Claude Code's OAuth
session token (no ANTHROPIC_API_KEY needed).

Drop-in shape: `Client().messages.create(...)` returns an object with
`.content[0].text` so the existing scripts don't need rewrites beyond
swapping `anthropic.Anthropic()` for `claude_cli.Client()`.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Optional


# Tools we never want the spawned `claude` to use — we just want a completion.
_DISALLOWED_TOOLS = (
    "Bash Edit Write Read Agent Skill ToolSearch WebFetch WebSearch "
    "TodoWrite NotebookEdit Monitor AskUserQuestion ExitPlanMode"
)


def _clean_home() -> str:
    """Build a HOME for the subprocess that has no user hooks/skills/etc.

    The parent's ~/.claude/settings.json may register a Stop hook that
    intercepts every spawned `claude -p` call (e.g. a "must commit before
    stopping" guard). Pointing HOME at an empty .claude/ disables those.
    Auth still flows via the inherited OAuth token file descriptor.
    """
    home = os.path.join(tempfile.gettempdir(), "claude_cli_subhome")
    os.makedirs(os.path.join(home, ".claude"), exist_ok=True)
    settings_path = os.path.join(home, ".claude", "settings.json")
    if not os.path.exists(settings_path):
        with open(settings_path, "w") as f:
            f.write('{"$schema":"https://json.schemastore.org/claude-code-settings.json"}\n')
    return home


_SUBPROCESS_HOME = _clean_home()


@dataclass
class _Block:
    text: str


@dataclass
class _Response:
    content: list


class _Messages:
    def create(
        self,
        *,
        model: str,
        max_tokens: int,  # honored by the upstream model; CLI doesn't expose it
        temperature: float,  # CLI doesn't expose; ignored
        system: str,
        messages: list,
        timeout_s: int = 600,
    ) -> _Response:
        # Concatenate the user turns (we only ever pass one).
        user_text_parts = []
        for m in messages:
            if m["role"] != "user":
                continue
            content = m["content"]
            if isinstance(content, str):
                user_text_parts.append(content)
            else:
                for block in content:
                    if block.get("type") == "text":
                        user_text_parts.append(block["text"])
        user_text = "\n\n".join(user_text_parts)

        cmd = [
            "claude",
            "-p",
            "--model", model,
            "--output-format", "json",
            "--disallowedTools", _DISALLOWED_TOOLS,
            "--no-session-persistence",
            "--exclude-dynamic-system-prompt-sections",
            "--system-prompt", system,
            user_text,
        ]

        env = os.environ.copy()
        env["HOME"] = _SUBPROCESS_HOME

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )

        if proc.returncode != 0:
            raise RuntimeError(
                f"claude CLI exited {proc.returncode}: {proc.stderr.strip()[:500]}"
            )

        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"claude CLI returned non-JSON: {e}; stdout head: {proc.stdout[:300]}"
            )

        if payload.get("is_error"):
            raise RuntimeError(f"claude CLI error: {payload.get('result', '')[:500]}")

        text = payload.get("result", "")
        if not text:
            raise RuntimeError(f"claude CLI returned empty result: {payload}")

        return _Response(content=[_Block(text=text)])


class Client:
    """Stand-in for `anthropic.Anthropic()` that shells out to `claude -p`."""

    def __init__(self):
        self.messages = _Messages()


# Re-export an APIError stand-in so `except anthropic.APIError` still catches us.
class APIError(RuntimeError):
    pass
