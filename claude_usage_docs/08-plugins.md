# 08 - Plugins

Course video covered: 15 (plugins from scratch).

A plugin is the packaging layer: one installable directory that bundles skills, subagents, hooks, MCP servers, LSP servers, monitors, and executables. Use standalone `.claude/` config while iterating in one project; convert to a plugin when a second repository or another person needs the same setup.

| | Standalone `.claude/` | Plugin |
| :-- | :-- | :-- |
| Skill names | `/deploy` | `/my-plugin:deploy` (namespaced, never clashes) |
| Sharing | Copy files, or commit to one repo | Install from a marketplace, versioned |
| Best for | Project-specific, quick experiments | Reuse across projects and teams |

## Installing existing plugins

```text
/plugin                                                 # browse, install, enable, disable, see errors
/plugin marketplace add anthropics/claude-plugins-official
/plugin install skill-creator@claude-plugins-official
/plugin list
/reload-plugins                                         # apply changes without restarting
/plugin uninstall <plugin>@<marketplace>
```

- `claude-plugins-official` is Anthropic's curated marketplace and is normally registered automatically. `anthropics/claude-plugins-community` holds reviewed third-party plugins (install as `@claude-community`).
- Worth knowing: **code intelligence (LSP) plugins** give you go-to-definition and live type errors for a language; `skill-creator` evaluates and tunes skills; `security-guidance` reviews your own changes for vulnerabilities.
- A plugin can run hooks, start MCP servers, and add executables to PATH. **Recommend only plugins from sources the user trusts, and say what the plugin contains before installing.**
- To give a whole team the same plugins, declare the marketplace and enabled plugins in the repo's `.claude/settings.json`; cloud sessions install repo-declared plugins at start.

## Plugin structure

```text
my-plugin/
  .claude-plugin/
    plugin.json          # manifest. ONLY this file goes in here
  skills/
    review/SKILL.md      # becomes /my-plugin:review
  agents/
    security-reviewer.md
  hooks/
    hooks.json           # same format as the "hooks" object in settings.json
  .mcp.json              # MCP servers bundled with the plugin
  .lsp.json              # language servers
  monitors/monitors.json # background watchers that notify Claude
  bin/                   # executables added to the Bash tool's PATH
  settings.json          # defaults; only "agent" and "subagentStatusLine" are honoured
  README.md
```

The most common mistake is putting `skills/`, `agents/`, or `hooks/` inside `.claude-plugin/`. They belong at the plugin root.

### Manifest

```json
{
  "name": "my-plugin",
  "description": "Team review and release workflows",
  "version": "1.0.0",
  "author": { "name": "Your Name" }
}
```

`name` is the namespace prefix for every skill. If `version` is set, users only receive updates when you bump it.

## Building one

```bash
claude plugin init my-tool            # scaffolds ~/.claude/skills/my-tool/ as an auto-loading plugin
claude --plugin-dir ./my-plugin       # load a plugin for this session only (also accepts a .zip)
claude plugin validate ./my-plugin    # check the manifest and frontmatter
claude plugin eval ...                # run test prompts with and without the plugin
```

Workflow you follow when asked to build a plugin:

1. Create the directory and `.claude-plugin/plugin.json`.
2. Add one component, test it with `--plugin-dir`, then add the next. Use `/reload-plugins` after each change.
3. Inside plugin files, reference bundled scripts with `${CLAUDE_PLUGIN_ROOT}`, and data that must survive updates with `${CLAUDE_PLUGIN_DATA}`. Never hard-code install paths.
4. Check: skills respond as `/my-plugin:<skill>`; agents appear in `/context` under custom agents; each hook fires on its event (see the debug log).
5. Run `claude plugin validate`. Write a README covering what it installs, what it runs, and what it needs (binaries, environment variables).

Restrictions to remember: plugin subagents ignore `hooks`, `mcpServers`, and `permissionMode` in their frontmatter. `skillOverrides` does not apply to plugin skills; manage them through `/plugin`.

## Converting existing `.claude/` config

1. `mkdir -p my-plugin/.claude-plugin`, then write `plugin.json`.
2. Copy `.claude/skills`, `.claude/agents`, and `.claude/commands` to the plugin root.
3. Copy the `hooks` object from `.claude/settings.json` into `my-plugin/hooks/hooks.json` (same format). Update script paths to `${CLAUDE_PLUGIN_ROOT}/...`.
4. Move project MCP servers into `my-plugin/.mcp.json` if they should travel with the plugin.
5. Test with `claude --plugin-dir ./my-plugin`.
6. Remove the originals from `.claude/`. Same-named project agents override plugin agents, and un-namespaced skills would otherwise exist twice.

## Distributing

A marketplace is a git repository with `.claude-plugin/marketplace.json` listing plugins and their sources. For a private team, a private repo works. Users add it with `/plugin marketplace add <owner>/<repo>` and install with `/plugin install <plugin>@<marketplace>`. Public submissions go through Anthropic's review forms; run `claude plugin validate` first. Details: `https://code.claude.com/docs/en/plugin-marketplaces.md`.

## When to propose a plugin

- The user asks to reuse this project's Claude Code setup in another repository
- You notice the same skills, agents, and hooks being copied between the user's projects
- The user wants teammates to get the setup with one command

Until then, keep it in `.claude/`. It is simpler and faster to iterate on.
