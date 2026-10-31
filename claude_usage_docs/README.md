# Claude Code Playbook

Operating instructions **for Claude Code, about Claude Code**: how it should use context management, CLAUDE.md, plan mode and specs, skills and slash commands, subagents, MCP, hooks, and plugins while it builds your projects.

This file is for you (the human). Claude reads `SKILL.md` first and opens topic files only when needed.

## How this was made

Topic coverage follows the 15-video CampusX course "Agentic Coding using Claude Code". The videos themselves could not be watched or transcribed, so the content was written from the course syllabus and checked against the official Claude Code documentation on 2026-09-18 (v2.1.27x). Where the product has changed since the course was recorded, the docs win. Notable differences:

- Custom slash commands have been merged into **skills** (`.claude/commands/` still works).
- The `/agents` creation wizard is gone; subagents are plain files Claude writes for you.
- Subagents run in the **background** by default, can nest, and can be resumed or forked.
- Hooks have many more events and handler types (prompt, agent, HTTP, MCP tool).
- Official docs moved to `https://code.claude.com/docs`.

## Install (pick one)

### A. Personal skill - every project on your machine (recommended)

Copy the whole `claude-code-playbook` folder to:

- Windows: `%USERPROFILE%\.claude\skills\claude-code-playbook\`
- macOS / Linux: `~/.claude/skills/claude-code-playbook/`

If `~/.claude/skills/` did not exist before, restart Claude Code once. Check with `/skills`. Claude loads the playbook automatically when a task touches these features, or you can type `/claude-code-playbook`, or just say "use the playbook".

Context cost: only the description (a few lines) sits in every session. The router loads on use; topic files load one at a time.

### B. Project skill - travels with the repo

Copy the folder to `<repo>/.claude/skills/claude-code-playbook/` and commit it. Use this for teammates, and for Claude Code cloud sessions, which do not read your home directory.

### C. Plain docs folder

Copy the folder to `<repo>/docs/claude-code-playbook/` and add the pointer below to CLAUDE.md. Works, but Claude only consults it when the pointer nudges it to.

## CLAUDE.md pointer (optional with A/B, required with C)

```markdown
## Claude Code features
When deciding how to use or configure Claude Code features (context, CLAUDE.md, rules, plan mode, specs,
skills, subagents, MCP, hooks, plugins), use the `claude-code-playbook` skill
(or read `docs/claude-code-playbook/SKILL.md`) and open only the topic file you need.
```

Keep the paths in backticks. Do **not** write `@docs/claude-code-playbook/...`: an `@` import would load the files into every session and defeat the purpose.

## Course map

| # | Video | File |
| :-- | :-- | :-- |
| 1 | Learn AI coding the right way (no vibe coding) | `01-workflow.md` |
| 2 | Setup Claude Code | Not included: one-time human setup. See https://code.claude.com/docs/en/quickstart |
| 3 | Slash commands | `04-skills-and-commands.md` |
| 4 | Making code changes, images as context | `01-workflow.md` |
| 5 | Context window management | `02-context-management.md` |
| 6 | CLAUDE.md | `03-claude-md-and-rules.md` |
| 7 | Spec-driven development | `01-workflow.md` |
| 8 | Plan mode, ultraplan | `01-workflow.md` |
| 9 | Custom slash commands | `04-skills-and-commands.md` |
| 10 | Skills | `04-skills-and-commands.md` |
| 11 | Subagents: context and token cost | `05-subagents.md`, `02-context-management.md` |
| 12 | Custom subagents | `05-subagents.md` |
| 13 | Claude + MCP | `06-mcp.md` |
| 14 | Hooks | `07-hooks.md` |
| 15 | Plugins | `08-plugins.md` |

## Good first prompts

- "Use the playbook. Set up this repo: CLAUDE.md, a protect-files hook, a format-after-edit hook, and a code-reviewer subagent."
- "Use the playbook. I want to add <feature>. Start with a spec."
- "Use the playbook. My context keeps filling up on this task; what should we change?"

## Keeping it current

Claude Code ships weekly. Every month or two, ask Claude: "Compare the claude-code-playbook files against https://code.claude.com/docs/llms.txt and the latest What's New pages, and propose updates." Adding the docs MCP server makes this easy:

```bash
claude mcp add --scope user --transport http claude-code-docs https://code.claude.com/docs/mcp
```

Add your own lessons too. If the instructor showed a pattern you liked, put it in the relevant topic file in a few imperative lines.
