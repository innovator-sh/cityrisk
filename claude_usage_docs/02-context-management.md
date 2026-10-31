# 02 - Context window management

Course video covered: 5 (context window management). Also relevant to 11 (subagents solve context and token cost).

Your context window is finite and everything in it is re-sent on every turn. A full window makes you slower, more expensive, and worse: early instructions get diluted and you start contradicting earlier decisions. Treat context as a budget.

## What fills the window

| Source | When it loads | Notes |
| :-- | :-- | :-- |
| System prompt and tool definitions | Always | Fixed cost |
| CLAUDE.md files (user, project, local) and unscoped rules | Session start | Full content, every request. Keep under ~200 lines per file |
| Auto memory `MEMORY.md` | Session start | Only the first 200 lines or 25 KB |
| Skill names and descriptions | Session start | Listing budget is about 1% of the window; full skill body loads only on use and then **stays** |
| MCP tool names and server instructions | Session start | Full schemas are deferred until a tool is needed (tool search is on by default) |
| Conversation, file reads, command output | As you work | The part you control most |
| Subagent results | When they return | Only the summary, not their working context |
| Hook output | Only if the hook prints context | Otherwise zero |

## Your moves (things you can do yourself)

1. **Search before you read.** Grep/Glob to locate, then read the specific file or line range. Do not read whole directories "to get a feel".
2. **Do not re-read** a file you already have unless it changed.
3. **Trim command output.** Pipe long output through `tail`, `head`, or `grep`; run one failing test rather than the whole suite when iterating.
4. **Delegate noisy work to a subagent:** wide codebase searches, running full test suites, reading logs, fetching documentation. You get back a summary; the noise stays in their window. See `05-subagents.md`.
5. **Externalise state.** Before a long task, and again at milestones, write the plan, decisions, and progress to a file (`specs/<feature>.md` or `docs/progress.md`). Files survive `/clear` and compaction; conversation does not.
6. **Keep always-on context lean.** Move procedures out of CLAUDE.md into skills; move file-type guidance into path-scoped rules; give side-effect skills `disable-model-invocation: true` so their descriptions cost nothing.
7. **Scope heavy MCP servers to a subagent** (inline `mcpServers` in the agent file) so their tools never enter the main context.
8. **Summarise as you go.** After a long investigation, state the conclusion in two or three lines so later turns can rely on that instead of the raw material.

## Moves only the user can make (suggest them, with a reason)

| Command | When to suggest it |
| :-- | :-- |
| `/context` | To see what is using the window (memory files, skills, agents, MCP tools, messages). `/context all` shows per-tool token use |
| `/clear` | Switching to an unrelated task. A fresh window beats a compacted one. Make sure state is written to a file first |
| `/compact <focus>` | Same task continues but the window is filling. Give focus instructions, e.g. `/compact keep the API contract and the list of failing tests` |
| `/rewind` | A direction went wrong; roll conversation and edits back instead of arguing forward |
| `/btw <question>` | A quick side question about what is already in context, without adding to history |
| `/subtask <task>` | Fork the conversation into a background subagent for a side task that needs the current context |
| `--continue`, `--resume`, `/resume` | Pick a previous session back up instead of re-explaining |

Rule of thumb: **new task, `/clear`; same task but long, `/compact` with a focus; noisy side quest, subagent.**

## What survives compaction

- **Project-root CLAUDE.md** is re-read from disk and re-injected.
- **Nested CLAUDE.md files and path-scoped rules** come back only when you next read a matching file.
- **Invoked skills** are re-attached, most recent first: the first 5,000 tokens of each, 25,000 tokens combined. Older or very long skills may drop; re-invoke them if behaviour drifts.
- **Instructions given only in conversation can be lost.** If the user told you something that must persist ("use Bun, not npm"), put it in CLAUDE.md or the spec file the moment you hear it.

To make critical reminders automatic, add a `SessionStart` hook with matcher `compact` that prints them (see `07-hooks.md`).

## Cost levers

- Route exploration to a cheaper model: define a project subagent named `Explore` with `model: haiku`, or set `CLAUDE_CODE_SUBAGENT_MODEL`.
- Many parallel subagents each returning long reports will refill the main window. Ask each for a short, structured result.
- `/usage` shows what is driving plan limits (skills, subagents, MCP servers). `/skill-doctor` flags skills that cost context and are never used. `/doctor` proposes CLAUDE.md trims.

## Warning signs you should act on

- You are about to read a fifth large file for one question: delegate.
- You cannot recall a decision made earlier in the session: it should have been in a file; write it now.
- The user repeats an instruction they already gave: persist it to CLAUDE.md.
- Auto-compaction has fired more than once on the same task: suggest splitting the task and starting the next part fresh from the spec.
