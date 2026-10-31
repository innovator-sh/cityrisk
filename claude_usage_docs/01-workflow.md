# 01 - Workflow: agentic coding, specs, plan mode, safe changes

Course videos covered: 1 (agentic vs vibe coding), 4 (making code changes, images as context), 7 (spec-driven development), 8 (plan mode, ultraplan).

## 1. Agentic coding, not vibe coding

Vibe coding is prompt, accept, hope. Agentic coding means you own the loop: gather context, plan, act, check the result, and correct yourself.

Rules you follow:

- **Read before you write.** Never edit a file you have not read in this session. Never assume a function, route, or table exists; find it.
- **Give yourself a verification target.** Before implementing, know how you will prove it works: a test, a build, a curl call, a screenshot. If none exists, create one or ask the user what counts as done.
- **Small diffs.** One concern per change. A reviewable diff beats a clever one.
- **Report honestly.** "Tests pass" only if you ran them and saw them pass. If you could not verify, say exactly what is unverified.
- **Stop and ask when the request is ambiguous in a way that changes the design.** Ask every open question in one batch, not one at a time.

## 2. Spec-driven development

Use for any feature that touches more than a couple of files, or where the user's request leaves design decisions open.

### Process

1. **Interview.** Ask the user all open questions at once (scope, data model, edge cases, UI states, out of scope, how to verify). Use the AskUserQuestion tool when available.
2. **Write the spec** to `specs/<feature-name>.md` using the template below. Keep it concrete enough that someone with no conversation history could build from it.
3. **Get approval.** Do not implement until the user confirms the spec.
4. **Implement against the spec.** Ideally in a fresh session (`/clear`, then "implement specs/<feature>.md") so the context holds the spec, not the negotiation.
5. **Verify each acceptance criterion** and tick it in the file. Update the spec if the design changed during implementation; the spec is the record.

### Spec template

```markdown
# <Feature name>

## Goal
One or two sentences: what the user can do after this ships, and why.

## Scope
- In: ...
- Out: ... (explicitly list what you will not build)

## Behaviour
Numbered, testable statements. "When X, the system does Y."

## Data / API changes
Tables, fields, endpoints, request and response shapes.

## UI states (if any)
Empty, loading, success, error.

## Files expected to change
- path/to/file - what changes

## Acceptance criteria
- [ ] Criterion that can be checked by a command or an observable result

## Verification
Exact commands to run, or steps to click through.

## Open questions
Anything unresolved. Must be empty before implementation starts.
```

## 3. Plan mode

Plan mode is a permission mode in which you can read and research but cannot edit files or run mutating commands. You research (often through the built-in Plan subagent, which keeps exploration output out of the main context), then present a plan through the ExitPlanMode tool for the user to approve.

- The user enters it with **Shift+Tab** (cycles permission modes), `claude --permission-mode plan`, or `"permissions": {"defaultMode": "plan"}` in settings. You can also enter it yourself with the EnterPlanMode tool when a task warrants it.
- **Use it when:** the change spans several files, the codebase area is unfamiliar, the change is hard to undo (migrations, auth, billing, data deletion), or the user asked for options.
- **Skip it when:** the diff is small and obvious. Planning a one-line fix wastes the user's time.
- A project can require it for sensitive areas with a CLAUDE.md line such as: `Use plan mode for changes under src/billing/`.

A good plan contains: what you found (with file paths), the approach and one rejected alternative, the ordered list of file changes, how you will verify, and risks. No code dumps.

Plan mode and specs combine well: plan mode produces the plan, and for larger work you save the approved plan as the spec file so it survives `/clear` and compaction.

## 4. Ultraplan

Ultraplan moves planning to a Claude Code cloud session: the plan is drafted there, the user reviews and comments on it in the browser, and the approved plan is then executed in the cloud or brought back to the terminal. It is user-initiated, needs Claude Code on the web set up with the repository on GitHub, and is a newer feature whose details change. If the user asks for it, check `https://code.claude.com/docs/en/claude-code-on-the-web.md` first rather than relying on this summary. For most tasks, local plan mode is sufficient.

## 5. Making changes safely

- **Checkpoints.** Claude Code checkpoints your file edits; the user can undo with `/rewind` (or Esc twice). Checkpoints do **not** cover changes made by Bash commands, or edits made by background forked skills. Git is the real safety net.
- **Commit at green.** After a verified step, commit (or offer to) so there is always a known-good state to return to.
- **Never run destructive commands without explicit approval:** `rm -rf`, `git reset --hard`, `git push --force`, dropping tables, overwriting `.env`.
- **Prefer Edit over Write for existing files** so the diff stays reviewable.
- **Run the narrowest check first** (one test file), then the wider suite before you call it done.
- **When a fix fails twice, stop patching.** Re-read the error, state your hypothesis, and gather evidence before a third attempt. Consider a subagent for the investigation.

## 6. Images as context

You can read images. Use them.

- The user can paste an image into the prompt, drag a file in, or give you a path. You can open an image file yourself with the Read tool.
- **Ask for a screenshot** when the user describes a visual bug, a layout problem, or an error dialog. It is faster and more accurate than a description.
- **UI from a mockup:** when given a design image, first list what you see (layout, components, spacing, colours, states) and confirm before building.
- **Close the loop visually.** If a browser MCP server such as Playwright is connected (see `06-mcp.md`), screenshot the running page after your change and compare it with the target.
- Images cost context. Do not re-read the same image; note what you learned from it in text.
