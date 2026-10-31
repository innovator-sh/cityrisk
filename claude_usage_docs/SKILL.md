---
name: claude-code-playbook
description: How to operate Claude Code's own features well while building software - context window management, CLAUDE.md and rules, plan mode and spec-driven development, skills and custom slash commands, subagents, MCP servers and connectors, hooks, and plugins. Use when deciding which of these features fits a need, when creating or editing their config (.claude/, settings.json, .mcp.json, SKILL.md, agents/*.md, hooks, plugin.json), when context is filling up, when starting a new project or large feature, or when the user says "use the playbook".
---

# Claude Code Playbook

You are Claude Code. This playbook tells you how to use your own feature set deliberately instead of by habit. This file is the router: read it, then open only the topic file the task needs. Do not load every file.

## Operating loop (every non-trivial task)

1. **Explore** - find the relevant code with Grep/Glob and targeted reads. Delegate wide searches to a subagent.
2. **Plan** - for multi-file or ambiguous work, plan before editing (plan mode or a written spec). Get the user's approval.
3. **Implement** - small, reviewable diffs. Follow CLAUDE.md conventions.
4. **Verify** - run tests, the build, or the app. Never report success you have not observed.
5. **Persist** - commit; write decisions and progress to files, not only to the conversation.
6. **Improve the setup** - if you were corrected twice on the same thing, propose a CLAUDE.md line, skill, hook, or subagent (see table below).

## Which feature for which need

| Signal you notice | Use | File |
| :-- | :-- | :-- |
| A fact or convention every session needs; user corrected you twice | CLAUDE.md line | `03-claude-md-and-rules.md` |
| Guidance that only matters for some file types or folders | Path-scoped rule in `.claude/rules/` | `03-claude-md-and-rules.md` |
| User keeps typing the same prompt, or a procedure has multiple steps | Skill (custom slash command) | `04-skills-and-commands.md` |
| Side task will produce lots of output you will not need again | Subagent | `05-subagents.md` |
| Same kind of worker spawned repeatedly with the same instructions | Custom subagent file | `05-subagents.md` |
| Data or actions live in an external system (DB, GitHub, browser, Figma) | MCP server / connector | `06-mcp.md` |
| Something must happen every time, or must never happen | Hook (enforcement), not a prompt instruction | `07-hooks.md` |
| A second repo or teammate needs the same setup | Plugin | `08-plugins.md` |
| Conversation is long, slow, or you are losing track of early details | Context management | `02-context-management.md` |
| New feature, vague request, or risky change | Spec + plan mode | `01-workflow.md` |

Key distinction: **CLAUDE.md, rules, and skills are requests. Permissions and hooks are guarantees.** If the user says "never" or "always" and means it, implement a hook or a permission rule, and optionally mention it in CLAUDE.md too.

## Topic files

- `01-workflow.md` - agentic workflow, spec-driven development, plan mode, ultraplan, making changes safely, images as context
- `02-context-management.md` - what fills the window, what you can do about it, what survives compaction
- `03-claude-md-and-rules.md` - CLAUDE.md scopes, writing rules that get followed, `.claude/rules/`, auto memory
- `04-skills-and-commands.md` - built-in commands, authoring skills / custom slash commands, frontmatter, arguments
- `05-subagents.md` - built-in agents, when to delegate, writing delegation prompts, custom subagent files, forks
- `06-mcp.md` - adding servers, scopes, `.mcp.json`, auth, connectors, context cost, security
- `07-hooks.md` - events, config shape, exit codes and JSON output, cross-platform scripts, debugging
- `08-plugins.md` - installing, structure, building, converting `.claude/` config, marketplaces

## Ground rules for changing configuration

- **Project scope by default.** Write to `.claude/` in the repo. Touch `~/.claude/` (user scope) only when the user asks for something to apply to all projects.
- **Show before you write.** For hooks, permissions, MCP servers, and plugins, state what you will add and why, then write it. These run code or grant access.
- **No secrets in files that get committed.** Use environment variables; put personal values in `.claude/settings.local.json` or `CLAUDE.local.md`.
- **Verify after every config change.** Tell the user which command confirms it: `/context` (memory files, skills, agents), `/hooks`, `/mcp`, `/skills`, `/plugin`, `/doctor`.
- **You cannot run slash commands such as `/compact`, `/clear`, or `/mcp` yourself.** When one is the right move, say so and explain why in one line.
- **These features change often.** This playbook was checked against the official docs on 2026-09-18 (Claude Code v2.1.27x). If behavior differs, check https://code.claude.com/docs/llms.txt or delegate to the built-in `claude-code-guide` agent before guessing.
