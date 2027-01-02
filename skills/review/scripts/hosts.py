"""Claude Code, Codex and Cursor say the same things in different words. This turns what they say into one form, and our answer back into theirs.

Codex: the names are those of Claude Code, but it edits with `apply_patch` and has no way to ask the user before a command.
Cursor: other names for almost everything, an answer is expected before each command, and at the end it takes a message for the agent."""

import json
import re

EVENTS = {"sessionStart": "SessionStart", "subagentStart": "SubagentStart", "beforeSubmitPrompt": "UserPromptSubmit", "preToolUse": "PreToolUse", "postToolUse": "PostToolUse",
          "postToolUseFailure": "PostToolUseFailure", "stop": "Stop", "sessionEnd": "SessionEnd"}
TOOLS = {"Shell": "Bash", "apply_patch": "Edit"}


def host(event):
    return "cursor" if event.get("hook_event_name") in EVENTS else "codex" if "turn_id" in event or event.get("tool_name") == "apply_patch" else "claude"


def patched(text):
    """The files that a patch of Codex changes."""
    return [x.strip() for x in re.findall(r"(?m)^\*\*\* (?:Add File|Update File|Move to): (.+)$", text)]


def read(event):
    """An event in the words of Claude Code."""
    out, given = dict(event), event.get("tool_input")
    if isinstance(given, str):  # some tools hand it on as text
        try:
            given = json.loads(given)
        except ValueError:
            given = {}
    given = out["tool_input"] = {k: x for k, x in given.items() if k not in ("command", "file_path", "notebook_path") or isinstance(x, str)} if isinstance(given, dict) else {}
    if host(event) == "cursor":
        name = event["hook_event_name"]
        out["hook_event_name"] = EVENTS[name]
        out["session_id"] = event.get("conversation_id") or event.get("session_id")
        out["cwd"] = given.get("working_directory") or event.get("cwd") or next(iter(event.get("workspace_roots") or []), "")
        if name in ("postToolUse", "postToolUseFailure"):
            said = event.get("tool_output") or event.get("error_message") or ""
            try:
                said = json.loads(said) if isinstance(said, str) else said
            except ValueError:
                pass
            out["tool_response"] = said if isinstance(said, dict) else {"stdout": str(said)}
            if isinstance(said, dict) and said.get("exitCode"):
                out["hook_event_name"] = "PostToolUseFailure"
        given.setdefault("file_path", given.get("path") or given.get("target_file") or "")
    if event.get("tool_name") == "apply_patch":
        out["files"] = patched(given.get("command", ""))
        given["file_path"] = next(iter(out["files"]), "")
        given.pop("command", None)
    if isinstance(out.get("tool_response"), str):
        out["tool_response"] = {"stdout": out["tool_response"]}
    out["tool_name"] = TOOLS.get(event.get("tool_name"), event.get("tool_name"))
    return out


def write(event, answer):
    """Our answer in the words of whoever asked. Nothing to say is nothing, except where Cursor would take that for a no."""
    who, answer = host(event), answer or {}
    inner = answer.get("hookSpecificOutput") or {}
    if who == "codex" and inner.get("permissionDecision") == "ask":
        return {"hookSpecificOutput": dict(inner, permissionDecision="deny", permissionDecisionReason=inner["permissionDecisionReason"] + AGAIN)}
    if who != "cursor":
        return answer
    if event["hook_event_name"] == "preToolUse":
        why = inner.get("permissionDecisionReason")
        return {"permission": "deny", "user_message": why, "agent_message": why + AGAIN} if why else {"permission": "allow"}
    if event["hook_event_name"] == "subagentStart":
        return {"permission": "allow"}  # it takes no rules for the helper
    if event["hook_event_name"] == "beforeSubmitPrompt":
        return {"continue": True}
    if answer.get("decision") == "block":
        return {"followup_message": answer["reason"]}
    return {"additional_context": inner["additionalContext"]} if inner.get("additionalContext") else {}


AGAIN = " Ask the user whether they want it. After their answer the same command goes through."
