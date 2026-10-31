# 04 - Slash commands and skills

Course videos covered: 3 (slash commands), 9 (custom slash commands), 10 (skills).

## Built-in commands worth knowing

You cannot run these yourself; recommend them when they are the right tool.

| Need | Command |
| :-- | :-- |
| Bootstrap project memory | `/init` |
| See or edit memory files | `/memory` |
| See what is in the context window | `/context` |
| Free context | `/compact <focus>`, `/clear` |
| Undo conversation and edits | `/rewind` |
| Return to an earlier session | `/resume` |
| Switch model or effort | `/model` |
| Change settings from the prompt | `/config` |
| Manage tool permissions | `/permissions` |
| Browse configured hooks (read-only) | `/hooks` |
| MCP server status and authentication | `/mcp` |
| Skill list and visibility, unused skills | `/skills`, `/skill-doctor` |
| Plugins | `/plugin`, `/reload-plugins` |
| Running subagents and background tasks | `/tasks` |
| Side question or forked side task | `/btw`, `/subtask` |
| Add or move working directory | `/add-dir`, `/cd` |
| Health check of the whole setup | `/doctor` |
| Bundled workflows (these are skills) | `/code-review`, `/security-review`, `/debug`, `/run`, `/verify`, `/batch`, `/loop`, `/goal` |

The full, current list is at `https://code.claude.com/docs/en/commands.md`.

## Custom slash commands are skills

Custom commands and skills are one system now. `.claude/commands/deploy.md` and `.claude/skills/deploy/SKILL.md` both create `/deploy`. Old command files keep working, but **create new ones as skills**: they add supporting files, invocation control, and automatic loading when relevant.

A skill is a folder with a `SKILL.md`: YAML frontmatter (when to use it) plus a markdown body (what to do). The body loads only when the skill is invoked, so long reference material is nearly free until needed. Once loaded it stays in context for the rest of the session, so keep bodies concise: say what to do, not the history of why.

## Where skills live

| Scope | Path | Loads in |
| :-- | :-- | :-- |
| Personal | `~/.claude/skills/<name>/SKILL.md` | All your projects on this machine (not cloud or Cowork sessions) |
| Project | `.claude/skills/<name>/SKILL.md` | This repo; commit it for the team and for cloud sessions |
| Nested | `<subdir>/.claude/skills/<name>/SKILL.md` | Once you work on files in that subdirectory |
| Plugin | `<plugin>/skills/<name>/SKILL.md` | Where the plugin is enabled, as `/plugin-name:skill-name` |

The command name comes from the **directory name**. On a name clash: enterprise beats personal beats project; a skill beats a `.claude/commands/` file; your skill replaces a bundled one of the same name. Do not name a skill folder `synced`. Edits to `SKILL.md` are picked up live; a brand-new top-level skills directory needs a restart.

## Frontmatter you will actually use

```yaml
---
name: fix-issue                      # display label; command still comes from the folder name
description: Fix a GitHub issue end to end. Use when the user gives an issue number or link.
argument-hint: "[issue-number]"
disable-model-invocation: true       # only the user can trigger it (side effects, deploys, commits)
allowed-tools: Bash(gh *) Bash(git status *)   # pre-approved for the invoking turn only
---
```

| Field | Effect |
| :-- | :-- |
| `description` | How you decide to load it. Put the main use case and trigger phrases first; listing text is capped (1,536 chars with `when_to_use`) |
| `disable-model-invocation: true` | User-only. Also removes the description from your context, so it costs nothing until used |
| `user-invocable: false` | Claude-only background knowledge; hidden from the `/` menu |
| `allowed-tools` | Grants, does not restrict. Clears on the user's next message. Deny and ask rules still win |
| `disallowed-tools` | Removes tools while the skill is active |
| `paths` | Auto-load only when working with matching files |
| `context: fork` + `agent:` | Run the skill as a task in a subagent (`Explore`, `Plan`, `general-purpose`, or a custom agent). It will not see the conversation |
| `model`, `effort` | Override for the turn |
| `shell: powershell` | Run injected commands with PowerShell instead of bash (relevant on Windows) |
| `hooks` | Hooks registered when the skill is invoked |

Frontmatter is only read if `---` is the very first line of the file.

## Arguments

- `$ARGUMENTS` - everything typed after the command
- `$0`, `$1`, ... (or `$ARGUMENTS[0]`) - positional, shell-style quoting
- Named: declare `arguments: [issue, branch]`, then use `$issue`, `$branch`
- If the body has no placeholder, the input is appended as `ARGUMENTS: <value>`
- Also available: `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`

## Dynamic context injection

A line containing `` !`command` `` is executed **before** you see the skill, and replaced by its output. Use it to ground a skill in live state:

```markdown
## Current state
- Branch: !`git branch --show-current`
- Diff: !`git diff HEAD`
```

Multi-line commands go in a fenced block opened with three backticks followed by `!`. A failing command aborts the whole invocation (append `|| true` where a non-zero exit is expected). Commands are checked against permission rules and never prompt, so pre-approve them with `allowed-tools`. On Windows without Git Bash, set `shell: powershell`.

## Supporting files

```text
my-skill/
  SKILL.md        # overview and navigation, under ~500 lines
  reference.md    # loaded only when SKILL.md tells you to read it
  examples.md
  scripts/
    helper.py     # executed, not loaded into context
```

Reference them from `SKILL.md` with a line saying what each contains and when to read it. Run bundled scripts via `${CLAUDE_SKILL_DIR}/scripts/...` so the path works at any install location. This playbook is itself built this way.

## Two kinds of skill

- **Reference skill** - knowledge you apply inline (API conventions, a style guide). Leave model invocation on; write a precise description.
- **Task skill** - a procedure with side effects (commit, deploy, release, send a message). Set `disable-model-invocation: true`. Consider `context: fork` if it is self-contained and noisy. `context: fork` makes no sense for pure guidelines: the subagent gets advice and no task.

## Template: task skill

```markdown
---
name: new-feature
description: Start a new feature with a spec. Use when the user wants to add a feature.
argument-hint: "[short feature name]"
disable-model-invocation: true
---

Start work on the feature "$ARGUMENTS".

1. Ask me every open question about scope, data, edge cases, and verification in a single message.
2. Write `specs/$0.md` using the spec template in CLAUDE.md or the playbook.
3. Stop and wait for my approval of the spec. Do not write code yet.
```

## When to propose a skill

- The user has typed the same instruction or checklist a second or third time
- A CLAUDE.md section has grown into a procedure
- A workflow needs live data (diff, PR, logs) injected every time

Offer to create it, put it at project scope unless told otherwise, then tell the user the command name and to confirm it with `/skills`.

## Troubleshooting

- **Not triggering:** the description lacks the words the user actually says; or the YAML is malformed (the body still loads, the description is lost). `claude plugin validate .claude/skills` finds broken frontmatter; `--debug` shows parse errors.
- **Triggering too often:** narrow the description or make it user-only.
- **Stops having effect late in a session:** it may have been trimmed by compaction; re-invoke it. For behaviour that must hold, use a hook.
- **Many skills, descriptions being shortened:** run `/skill-doctor`, set low-value skills to `"name-only"` or `"off"` in the `skillOverrides` setting.
- **Security:** a project skill's `allowed-tools` applies even in an untrusted folder. Review skills in a cloned repo before invoking them.
