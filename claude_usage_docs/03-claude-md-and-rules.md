# 03 - CLAUDE.md, rules, and memory

Course video covered: 6 (CLAUDE.md, the most important file).

Every session starts with an empty context. CLAUDE.md is how a project tells you what you would otherwise have to be re-told. It is loaded in full at session start and sent with every request, so it must be short, specific, and true.

## Where the files live

| Scope | Path | Shared with | Use for |
| :-- | :-- | :-- | :-- |
| Managed policy | OS-specific system path, set by IT | Whole organisation | Company standards. Cannot be excluded |
| User | `~/.claude/CLAUDE.md` | You, all projects | Personal preferences |
| Project | `./CLAUDE.md` or `./.claude/CLAUDE.md` | Team, via git | Build commands, conventions, architecture |
| Local | `./CLAUDE.local.md` (gitignored) | You, this project | Sandbox URLs, personal test data |
| Nested | `<subdir>/CLAUDE.md` | Team | Loaded on demand when you read files in that subdirectory |

Loading: files from the working directory **upward** load at launch, broadest first, so the most specific file is read last. All files are concatenated; none overrides another. If two instructions conflict you will pick one arbitrarily, so conflicts must be removed, not tolerated.

## What belongs in CLAUDE.md

Include:

- Exact commands: install, run, test (including a single test), lint, build, migrate
- Conventions that differ from tool defaults (naming, error handling, import style)
- Where things live when it is not obvious (`API handlers live in src/api/handlers/`)
- Pitfalls and their reasons (`Do not call the payments API in tests; use the fake in tests/fakes/`)
- Workflow rules (`Run pytest before committing`, `Use plan mode for changes under src/billing/`)
- Pointers to deeper docs, written as plain paths in backticks so they are **not** imported

Exclude:

- Anything you can derive by reading the code: directory listings, dependency lists, architecture overviews
- Multi-step procedures (make them skills)
- Guidance for only one file type or folder (make it a path-scoped rule)
- Secrets, tokens, personal data
- Vague wishes (`write clean code`)

Write instructions that can be checked: `Use 2-space indentation`, not `format code properly`. Target under 200 lines. Use headers and bullets. Block-level HTML comments (`<!-- note for humans -->`) are stripped before the file reaches you, so maintainers can leave notes at no context cost.

### Starter template

```markdown
# <Project name>

One-line description of what this is.

## Commands
- Install: `...`
- Run dev server: `...`
- Test all: `...` | single test: `...`
- Lint / format: `...`

## Conventions
- ...

## Project layout (only the non-obvious parts)
- `src/...` - ...

## Pitfalls
- ...

## Workflow
- Write a spec in `specs/` for any feature touching more than two files.
- Run tests before every commit.

## Deeper docs (read when relevant, not imported)
- `docs/architecture.md`
- Claude Code feature usage: use the `claude-code-playbook` skill.
```

## Imports

`@path/to/file` inside CLAUDE.md pulls that file into context **at launch** (up to four hops deep). Imports help organisation but do not save context. To mention a file without importing it, wrap the path in backticks. The first external import (a path outside the project) triggers an approval dialog.

If the repo already has `AGENTS.md` for other tools, create a CLAUDE.md whose first line is `@AGENTS.md` and add Claude-specific lines below. On Windows prefer this import over a symlink.

## `.claude/rules/` - modular and path-scoped rules

One topic per markdown file, discovered recursively. Without frontmatter a rule loads at launch like CLAUDE.md. With `paths` frontmatter it loads only when you read a matching file, which is how you keep always-on context small:

```markdown
---
paths:
  - "src/api/**/*.py"
  - "tests/api/**/*.py"
---

# API rules
- Every endpoint validates input with a pydantic model.
- Errors use the shape in `src/api/errors.py`.
```

User-level rules in `~/.claude/rules/` apply to every project and load before project rules.

## Choosing between the three

| | CLAUDE.md | `.claude/rules/` | Skill |
| :-- | :-- | :-- | :-- |
| Loads | Every session | Every session, or on matching file read | On demand |
| Best for | Core commands and conventions | Language- or folder-specific guidance | Procedures, reference material, slash commands |

## Auto memory

Separately from CLAUDE.md, you keep your own notes in `~/.claude/projects/<project>/memory/`: a `MEMORY.md` index (first 200 lines or 25 KB load each session) plus topic files you read on demand. It is on by default, machine-local, and shared across worktrees of a repo.

- When the user says "remember X", it goes to auto memory. When they say "add this to CLAUDE.md", edit CLAUDE.md. If X is a team convention, suggest CLAUDE.md so teammates get it too.
- Do not store what the code or CLAUDE.md already says.
- Keep `MEMORY.md` to one line per entry; put detail in topic files.
- The user can inspect and edit everything with `/memory`.

## Maintaining the file (your job, proactively)

Propose a CLAUDE.md edit when:

- The user corrects the same thing a second time
- A review catches something you should have known about this codebase
- A command in the file fails or is out of date
- You notice two instructions that conflict

Show the exact line you want to add or change and where. Keep additions to one or two lines. When the file grows past ~200 lines, propose moving sections into rules or skills. `/init` generates a first draft for a new repo; `/doctor` proposes trims; `/context` (Memory files section) confirms what actually loaded.

## Limits

CLAUDE.md is delivered as context, not enforced configuration. For anything that must hold every time (never edit `.env`, always format after edit), use a permission rule or a hook. See `07-hooks.md`.
