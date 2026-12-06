# clickup-agentic-native

![ClickUp Agentic Native: Work with ClickUp from your terminal or coding agent.](.github/branding/banner.jpg)

`clickup-agentic-native` builds `clickup-agent`: a local, dry-run-first
ClickUp CLI and MCP server for agents working from a terminal, Codex, Cursor,
or another MCP-capable client.

It is an independent integration, not an official ClickUp product. Its job is
to make ClickUp behave like a native operational layer beside development work:
agents can inspect tasks, run generated ClickUp V2 operations, use safer
curated wrappers, sync GitHub PR context, maintain work and decision logs, and
load compact handoff context without forcing the operator out of their normal
workflow.

The command name for the project is `clickup-agent`.

## What It Does Today

- Exposes a generated ClickUp V2 operation catalog through `clickup-agent run`
  and MCP, with dry-run previews as the default for write workflows.
- Provides curated wrappers for common task, status, comment, checklist,
  assignment, due-date, tag, timer, hierarchy, and search workflows.
- Supports operational catch-up movesets for GitHub PR development sync,
  action-item and verification checklists, append-only decision comments, and
  compact handoff context loading.
- Connects local LLM clients to ClickUp through `clickup-agent mcp` while
  keeping real API keys in `$HOME/.config/clickup-agent/.env`.

## Quickstart

From a fresh clone:

```bash
bash scripts/quickstart.sh
clickup-agent onboard
clickup-agent connect <cursor|claude-code|codex|generic>
clickup-agent doctor --live-auth
```

For a fully non-interactive agent install, see `references/install-quickstart.md`.
`clickup-agent setup` writes only to `$HOME/.config/clickup-agent/.env`, and
`connect` registers MCP clients with the portable `clickup-agent mcp` command.

## Attribution

This project is based on interfacing with ClickUp, the work management platform and APIs provided by ClickUp, Inc. ClickUp is a trademark of ClickUp, Inc.

`clickup-agentic-native` is an independent integration project and is not affiliated with, sponsored by, or endorsed by ClickUp, Inc.

## Vision

This project exists to make ClickUp feel like a native operational layer for an
operator's company workflow, not a separate place they have to manually visit
and maintain.

The goal is an agent that can understand work context, resolve ClickUp
entities, compose safe toolchains, and help create, update, search, comment on,
organize, and review ClickUp work from the places where the operator already
works.

For implementation and agent handoffs, read `CONTEXT.md` for the repo-local product context and `UBIQUITOUS_LANGUAGE.md` for canonical terms around curated wrappers, generated operations, checklists, statuses, and markdown descriptions.

## Command Shape

The CLI grows around clear, memorable commands:

```bash
clickup-agent chat
clickup-agent onboard
clickup-agent tools list
clickup-agent hotkeys list
clickup-agent context manifest
clickup-agent run <curated-wrapper-or-generated-operation>
clickup-agent doctor
```

Discovery commands are backed by a committed catalog generated from ClickUp's official V2 OpenAPI spec. `tools list` shows raw/generated OpenAPI operations; `hotkeys list` shows curated wrapper commands; `context manifest` shows low-token context surfaces, pinned actions, and catch-up action templates:

```bash
clickup-agent tools list --tag Tasks --write-only
clickup-agent hotkeys list --format json
clickup-agent context manifest
```

If a curated hotkey is not available yet, agents can run any generated operation by operation ID or catalog name through the same dry-run/live safety rail:

```bash
clickup-agent run CreateChecklist --dry-run --task-id abc --name "Launch"
clickup-agent run delete-checklist --dry-run --checklist-id chk
clickup-agent run EditChecklistItem --dry-run --checklist-id chk --checklist-item-id item --resolved
```

Exact PascalCase operation IDs, such as `UpdateTask`, run generated operations. Kebab-case wrapper names, such as `update-task`, run curated wrappers. Wrapper help and dry-run output identify the command source and point to generated operations when full API fields are needed.

The first practical run wrappers support dry-run previews and live execution when `CLICKUP_API_KEY` is configured:

```bash
clickup-agent run search --dry-run --team-id 123 --query roadmap
clickup-agent run list-hierarchy --dry-run --team-id 123
clickup-agent run create-task --dry-run --list-id 456 --name "Write launch notes"
clickup-agent run create-subtask --dry-run --list-id 456 --parent abc --name "Draft outline"
clickup-agent run set-status --dry-run --task-id abc --status "in progress"
clickup-agent run task-statuses --dry-run --task-id abc
clickup-agent run set-description --dry-run --task-id abc --markdown-content "## Updated brief"
clickup-agent run update-task --dry-run --task-id abc --name "Rename task" --status "in progress" --priority 2
clickup-agent run get-task --dry-run --task-id abc --summary
clickup-agent run get-task --dry-run --task-id abc --fields id,url,name,status,assignees,checklist_counts,description_length
clickup-agent run assign --dry-run --task-id abc --assignee 182 --mode add
clickup-agent run assign-me --dry-run --task-id abc
clickup-agent run set-due-date --dry-run --task-id abc --due-date 2026-05-01
clickup-agent run comment --dry-run --task-id abc --text "PR is ready"
clickup-agent run comments --dry-run --task-id abc --list
clickup-agent run edit-comment --dry-run --comment-id 123 --text "Updated" --assignee 182 --resolved
clickup-agent run create-checklist --dry-run --task-id abc --name "Launch" --items checklist.json --resolved
clickup-agent run sync-checklist --dry-run --task-id abc --name "Launch" --items checklist.json --resolve-all
clickup-agent run create-checklist-item --dry-run --checklist-id chk --name "Verify" --assignee 182
clickup-agent run check-item --dry-run --checklist-id chk --item-id item --resolved
clickup-agent run dev-sync --dry-run --task-id abc --branch feature/demo
clickup-agent run work-log --dry-run --task-id abc --checklist action-items --add-item "Update docs"
clickup-agent run decision-log --dry-run --task-id abc --decision "Keep wrapper discovery catalog-backed"
clickup-agent context load --task-id abc --profile handoff
clickup-agent run catch-up-docs --dry-run --task-id abc --mode bidirectional --action-item "Update docs" --verification "uv run pytest" --decision "Keep dev-sync narrow"
clickup-agent run subtasks --dry-run --task-id abc
clickup-agent run tags --dry-run --task-id abc --add review --remove stale
clickup-agent run timer --dry-run --action start --team-id 123 --task-id abc
clickup-agent run hotfix-doc --dry-run --list-id 456 --title "Fix docs" --pr-url https://github.com/org/repo/pull/1 --problem "What broke" --fix "What changed"
```

Bundled operational catch-up movesets include `dev-sync`, `work-log`,
`decision-log`, `catch-up-docs`, `context load --profile handoff`, branch audit
with `dev audit`, and `hotfix-doc`. Use `clickup-agent onboard` for trigger
phrases and examples.

Dialogue guide:

- Use `dev-sync` when the request is "link this PR to the task" or "sync branch/PR metadata." It updates only managed development state: backlink, status comment, PR block, branch/commit/PR metadata, and `Development Sync`.
- Use `catch-up-docs` when the request is "sync task and PR with current changes and plan." It coordinates task description, PR managed block, action items, verification, and decision comments.
- Use `context load --profile handoff` when the request is "prepare handoff" or "load all task decisions before review." It reads compact task, checklist, decision, dev-sync, and PR context before any writes.

A reference GitHub Actions workflow is available at
`examples/github-actions-dev-sync.yml`. Copy it into `.github/workflows/` when a
repository should run `dev-sync --live --mode github-to-clickup` from PR events
using a `CLICKUP_API_KEY` repository secret.

Checklist item files can mix plain item names and item objects:

```json
[
  "Smoke test",
  {"name": "Verify docs", "resolved": true, "assignee": 182},
  {"id": "item-123", "name": "Existing item", "resolved": true}
]
```

For task descriptions, prefer `markdown_content` when preserving rich formatting intent. ClickUp may normalize or transform stored rendered text when it returns a task description.

## Install Your Own Agent

This repo is the starting point for a local ClickUp agent that an LLM client can run as a tool server.

Clone your own copy:

```bash
git clone https://github.com/zenzenzen/clickup-agentic-native.git
cd clickup-agentic-native
```

Install the Python package, then create local secrets in the default user config location:

```bash
uv tool install . --python 3.12 --reinstall
clickup-agent setup
```

`setup` prompts interactively by default and writes `$HOME/.config/clickup-agent/.env`
with owner-only permissions. For non-interactive setup, pass flags or process env vars:

```bash
CLICKUP_API_KEY=... CLICKUP_WORKSPACE_ID=... clickup-agent setup --non-interactive
```

Or let the installer walk you through it:

```bash
bash scripts/install.sh
```

During early development, use editable mode instead:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Once installed, your LLM client should call the agent through the `clickup-agent` command. The MCP-style entrypoint is reserved as:

```bash
clickup-agent mcp
```

Print or write client-specific MCP registration with:

```bash
clickup-agent connect cursor
clickup-agent connect claude-code
clickup-agent connect codex
clickup-agent connect generic
```

`connect cursor --write --scope project` writes `.cursor/mcp.json`;
`connect cursor --write --scope global` writes `~/.cursor/mcp.json`;
`connect codex --write` updates `~/.codex/config.toml`. The Claude Code path
prints the registration command, and `connect claude-code --write` runs it when
the `claude` CLI is available.

Portable MCP server configuration:

```json
{
  "mcpServers": {
    "clickup-agent": {
      "command": "clickup-agent",
      "args": ["mcp"],
      "env": {}
    }
  }
}
```

For clients that do not support MCP yet, the fallback integration shape is to call focused CLI commands directly, such as `clickup-agent run search` or `clickup-agent run create-task`.

For Cursor, place the same server definition in `.cursor/mcp.json` for a project-specific install or `~/.cursor/mcp.json` for a global install. `connect cursor --write` and the installer can write this for you and preserve any existing MCP servers. A portable template lives at `.cursor/mcp.example.json`.

The native agent always reads `$HOME/.config/clickup-agent/.env`. Do not set `CLICKUP_ENV_FILE`; it is ignored by `clickup-agent`.

Check your local setup:

```bash
clickup-agent doctor
clickup-agent doctor --live-auth
```

`doctor --live-auth` is the recommended confidence check when you need to verify token and workspace authorization without exposing secret values.

## Install Agent Skill

Install the repo's agent-facing skill into Codex discovery:

```bash
bash scripts/install-skill.sh
```

The skill installs to `~/.codex/skills/clickup-agentic-native` by default, or to `$CODEX_HOME/skills/clickup-agentic-native` when `CODEX_HOME` is set. Agents can then use `clickup-agentic-native` to discover setup commands, MCP/Cursor configuration, local scripts, secret-handling rules, and current/planned ClickUp capabilities.

## Architecture Direction

The repo should favor agentic atomic primitives that can be composed into larger workflows:

- Native ClickUp API coverage across tasks, comments, docs, users, lists, time tracking, and workspace hierarchy.
- Atomic tools with typed inputs, safe outputs, and consistent error handling.
- Curated wrappers for common workflows such as task creation, triage, status updates, comments, due dates, assignments, and search.
- Context-aware execution that remembers the active workspace, user intent, source channel, and recently resolved ClickUp entities.
- Secure local secret handling, with real API keys kept out of Git.
- Hotkey-inspired workflows for the most common ClickUp actions.

## Workflow Principles

Development should move in small, easy-to-review steps.

- Create frequent commits for each major task or file group.
- Keep commit messages short, direct, and descriptive.
- Add concise comments to major source files that explain each file's role.
- Prefer clear primitives over large, tangled helpers.
- Treat destructive or admin ClickUp operations as confirmation-gated by default.

## Implemented Native Surface

- Typed registry models for generated operations and curated toolchains.
- `scripts/generate_tool_catalog.py` for generating `src/clickup_agent/catalog/tool_catalog.json`.
- ClickUp HTTP client with auth, redacted errors, and JSON response handling.
- Registry-backed `tools list` and `hotkeys list` discovery.
- `context load --profile handoff` for compact read-only task, checklist, decision, dev-sync, and current PR context.
- `run` wrappers for search, hierarchy/list discovery, compact task fetches, status discovery/validation, task creation/update, subtasks, checklists, comments, assignment, due dates, tags, timers, and operational catch-up.
- Generated-operation fallback for `clickup-agent run <operation>` so agents can stay inside the local CLI when a curated wrapper is missing or full API fields are needed.
- `doctor --live-auth` for safe read-only token and workspace authorization checks.
- Direct MCP wrappers for the first run wrappers plus `clickup_agent_run_operation`, with write workflows defaulting to dry-run unless live execution is requested.
- Dry-run output for every first-pass write workflow.

## Roadmap

Future implementation passes should expand:

- A context/session layer for resolving workspace, list, task, doc, user, group, and channel references.
- Full comments capability for task, list, view, and threaded comments.
- Tasks, docs, users, guests, user groups, lists, attachments, webhooks, and time tracking coverage.
- Pagination helpers, richer rate-limit handling, and higher-level workflows over generated-operation execution.

## Secret Handling

Copy `.env.example` to `$HOME/.config/clickup-agent/.env` and fill in local values. Real credentials must stay in that local env file outside tracked workspaces.

```bash
CLICKUP_API_KEY=
CLICKUP_WORKSPACE_ID=
CLICKUP_WEBHOOK_SECRET=
```

No ClickUp API key should ever be committed to this repo.

## License

This project is licensed under the Apache License, Version 2.0. Keep the `NOTICE` file with redistributions so attribution is preserved.
