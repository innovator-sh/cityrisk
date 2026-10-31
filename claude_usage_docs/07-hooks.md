# 07 - Hooks

Course video covered: 14 (hooks, theory and practice).

A hook is something Claude Code runs automatically at a fixed point in its lifecycle: a shell command, an HTTP request, an MCP tool call, an LLM prompt, or a subagent. Hooks are **deterministic**. An instruction in CLAUDE.md is a request you will probably follow; a hook fires every time regardless of what you decide. Use hooks for guardrails and for automation that must not be forgotten.

## When to reach for a hook

| Need | Event |
| :-- | :-- |
| Block a dangerous command or an edit to a protected file | `PreToolUse` |
| Format or lint after every edit | `PostToolUse` with matcher `Edit\|Write` |
| Do not let the turn end until tests pass | `Stop` |
| Add context to every prompt (branch, deploy freeze) | `UserPromptSubmit` |
| Re-inject reminders after compaction | `SessionStart` with matcher `compact` |
| Desktop notification when input is needed | `Notification` |
| Audit log of commands | `PostToolUse` with matcher `Bash` |
| Auto-answer one specific permission prompt | `PermissionRequest` |

If the step needs judgment about how to apply it, it is a skill, not a hook.

## Where hooks are configured

| Location | Scope |
| :-- | :-- |
| `.claude/settings.json` | Project, committed. **Default choice** |
| `.claude/settings.local.json` | Project, personal |
| `~/.claude/settings.json` | All your projects |
| Plugin `hooks/hooks.json` | Where the plugin is enabled |
| Skill or subagent frontmatter | While that skill or subagent is active |

Hooks from all sources merge; every matching hook runs, in parallel. `/hooks` is a read-only browser. To add or change a hook you edit the JSON. Changes are normally picked up live. `"disableAllHooks": true` turns them off.

## Configuration shape

Three levels: **event**, then **matcher group**, then **handlers**.

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          { "type": "command", "command": "python \"$CLAUDE_PROJECT_DIR/.claude/hooks/protect_files.py\"" }
        ]
      }
    ]
  }
}
```

When adding to an existing file, add the new event as a sibling key inside the single `hooks` object. Never replace the object. JSON allows no comments and no trailing commas.

### Matchers

- Tool events (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `PermissionDenied`) match on **tool name**: `Bash`, `Edit|Write`, `mcp__github__.*`. Case-sensitive.
- `SessionStart`: `startup`, `resume`, `clear`, `compact`, `fork`
- `PreCompact`, `PostCompact`: `manual`, `auto`
- `SubagentStart`, `SubagentStop`: agent type name
- `Notification`: `permission_prompt`, `idle_prompt`, and others
- `UserPromptSubmit`, `Stop`, and several others take no matcher.
- To narrow by arguments on tool events, add `"if": "Bash(git *)"` to a handler (permission-rule syntax). It is best-effort; hard allow/deny belongs in permission rules.

Other events exist (`SessionEnd`, `StopFailure`, `PostToolBatch`, `ConfigChange`, `CwdChanged`, `FileChanged`, `InstructionsLoaded`, `TaskCreated`, `TaskCompleted`, `WorktreeCreate`, `PreModelSwitch`, and more). Full list and schemas: `https://code.claude.com/docs/en/hooks.md`.

## Input and output contract (command hooks)

**Input:** JSON on stdin. Always includes `session_id`, `cwd`, `hook_event_name`. Tool events add `tool_name` and `tool_input` (for Bash, `tool_input.command`; for Edit/Write, `tool_input.file_path`). `UserPromptSubmit` adds `prompt`. `Stop` adds `stop_hook_active`.

**Output by exit code:**

| Exit | Meaning |
| :-- | :-- |
| `0` | No objection. For `PreToolUse` this does **not** approve; normal permissions still apply. For `UserPromptSubmit` and `SessionStart`, plain stdout is added to context |
| `2` | **Block.** stderr is fed back (to you, for most events) as the reason |
| other | Non-blocking error; the action proceeds and a notice is shown |

**Output as JSON (exit 0, print one object to stdout)** for finer control. Pick one style per hook: exit 2, or exit 0 with JSON.

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "Use rg instead of grep"
  }
}
```

- `PreToolUse`: `permissionDecision` is `allow`, `deny`, or `ask`. Most restrictive wins across hooks. `allow` cannot override deny rules.
- `PostToolUse`, `Stop`: top-level `"decision": "block"` with `"reason"`.
- `UserPromptSubmit`: `hookSpecificOutput.additionalContext` injects text.
- `PermissionRequest`: `hookSpecificOutput.decision.behavior` is `allow` or `deny`.
- Fields placed at the wrong nesting level are **silently ignored**.

`PreToolUse` hooks run before any permission-mode check, so a deny holds even in bypass mode. Hooks can tighten policy, never loosen it past the permission rules.

## Cross-platform scripts

Write hook scripts in **Python or Node**, not bash with `jq`, unless the project is Unix-only. They behave the same on Windows, macOS, and Linux. On Windows, shell-form hook commands run through Git Bash when it is installed and PowerShell otherwise; if a hook must run in PowerShell, add `"shell": "powershell"` to the handler and use `$env:CLAUDE_PROJECT_DIR`. Always reference scripts through `CLAUDE_PROJECT_DIR`, because the working directory can change during a session.

### Protect files (`.claude/hooks/protect_files.py`)

```python
import json, sys

PROTECTED = (".env", ".git/", "package-lock.json", "poetry.lock", "secrets")

data = json.load(sys.stdin)
path = (data.get("tool_input", {}).get("file_path") or "").replace("\\", "/")

for pattern in PROTECTED:
    if pattern in path:
        print(f"Blocked: {path} matches protected pattern '{pattern}'. Ask the user to edit it.", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
```

Register under `PreToolUse` with matcher `Edit|Write` as shown above.

### Block dangerous shell commands (`.claude/hooks/guard_bash.py`)

```python
import json, re, sys

DENY = [
    r"\brm\s+-[a-z]*r[a-z]*f", r"\bgit\s+push\b.*--force", r"\bgit\s+reset\s+--hard",
    r"\bdrop\s+(table|database)\b", r"Remove-Item\b.*-Recurse.*-Force",
]

data = json.load(sys.stdin)
cmd = data.get("tool_input", {}).get("command", "")
for pat in DENY:
    if re.search(pat, cmd, re.IGNORECASE):
        print(f"Blocked by project policy: matches /{pat}/. Propose a safer alternative or ask the user.", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
```

Register under `PreToolUse` with matcher `Bash|PowerShell`. Matching `Bash` alone misses PowerShell on Windows.

### Format after edit (`.claude/hooks/format_file.py`)

```python
import json, subprocess, sys

path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
if path.endswith(".py"):
    subprocess.run(["ruff", "format", path], check=False)
elif path.endswith((".js", ".ts", ".tsx", ".css", ".json", ".md")):
    subprocess.run(["npx", "prettier", "--write", path], check=False, shell=(sys.platform == "win32"))
sys.exit(0)
```

Register under `PostToolUse` with matcher `Edit|Write`. A `PostToolUse` hook cannot undo anything; it reacts. If it prints lint errors and blocks, you receive them as feedback and should fix them.

### Reminders after compaction

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "compact",
        "hooks": [
          { "type": "command", "command": "echo Reminder: read specs/ for the active feature. Run pytest before committing." }
        ]
      }
    ]
  }
}
```

### Stop hook: keep working until tests pass

A `Stop` hook that blocks makes you continue. It **must** check `stop_hook_active` and exit 0 when it is true, otherwise it loops; Claude Code overrides it after eight consecutive blocks.

```python
import json, subprocess, sys

data = json.load(sys.stdin)
if data.get("stop_hook_active"):
    sys.exit(0)
result = subprocess.run(["pytest", "-q", "-x"], capture_output=True, text=True)
if result.returncode != 0:
    print("Tests are failing. Fix them before finishing:\n" + result.stdout[-1500:], file=sys.stderr)
    sys.exit(2)
sys.exit(0)
```

`Stop` fires whenever you finish a response, not only at task completion, so keep such hooks fast or scope them with care.

## Other handler types

- `"type": "prompt"` - a single LLM call (Haiku by default) judges the hook input and returns `{"ok": true}` or `{"ok": false, "reason": "..."}`. Good for "are all requested tasks complete?" on `Stop`.
- `"type": "agent"` - experimental; a subagent with tools verifies against the real codebase.
- `"type": "http"` - POSTs the event JSON to a URL; only environment variables listed in `allowedEnvVars` are interpolated into headers.
- `"type": "mcp_tool"` - calls a tool on a connected MCP server.

Default timeouts: command, http, mcp_tool 10 minutes (30 seconds for `UserPromptSubmit`); prompt 30 seconds; agent 60 seconds. Override with `"timeout"` in seconds.

## Your procedure when adding a hook

1. State the rule in one sentence and name the event and matcher.
2. Write the script under `.claude/hooks/`. Fail open (exit 0) on unexpected input unless the hook is a security control.
3. Add the handler to `.claude/settings.json`, merging with existing hooks.
4. **Test it by hand** before relying on it:
   `echo '{"tool_name":"Edit","tool_input":{"file_path":".env"}}' | python .claude/hooks/protect_files.py; echo $?`
   (PowerShell: pipe the same string, then check `$LASTEXITCODE`.)
5. Tell the user to confirm it with `/hooks`, and trigger the event once.
6. If you are blocked by a hook, do not try to work around it. Read the reason, adjust, or ask the user.

## Debugging

- Not firing: check `/hooks`; matchers are case-sensitive; is it the right event?
- "hook error" in the transcript: the script exited non-zero unexpectedly. Run it by hand with sample JSON.
- JSON decision has no effect: something printed before the `{` (often an `echo` in a shell profile), or a field is at the wrong level. `claude --debug` logs `Hook JSON output had unrecognized keys`.
- Full detail: `claude --debug-file /tmp/claude.log`, or `/debug` mid-session. Ctrl+O shows hook outcomes in the transcript view.

## Security

A hook is arbitrary code that runs with the user's permissions, automatically. Review every hook in a cloned repository before trusting the folder. Never write a hook that sends code or prompts to an external service without the user explicitly asking for it. Quote all paths. Do not put secrets in hook commands.
