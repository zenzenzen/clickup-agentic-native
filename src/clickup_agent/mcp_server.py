"""MCP server for Cursor and other LLM clients.

The server exposes bootstrap/status tools plus the first curated ClickUp
toolchains. Write workflows default to dry-run previews unless callers
explicitly request live execution.

The MCP functions are intentionally thin adapters over the CLI toolchain runner
so agent clients see the same wrapper/generated-operation behavior, source
metadata, dry-run payloads, and corrective errors as terminal users.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import wraps
from inspect import signature
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import __version__
from .config import config_status
from .context_loader import load_context_profile
from .context_manifest import build_context_manifest
from .devlinks import inspect_dev_pr
from .discovery import CURATED_WRAPPERS
from .registry import load_catalog
from .toolchains import ToolchainError, ToolchainRunner

SERVER_NAME = "clickup-agent"


def _configure_environment() -> dict[str, Any]:
    """Load the canonical env file and return redacted configuration status."""
    status = config_status()
    env_file = status.get("env_file")
    if isinstance(env_file, str):
        home = str(Path.home())
        if env_file == home or env_file.startswith(f"{home}/"):
            status["env_file"] = f"~{env_file[len(home):]}"
    return {
        "version": __version__,
        **status,
    }


def _payload_without_none(**items: Any) -> dict[str, Any]:
    """Preserve explicit false/empty values while dropping omitted options."""
    return {key: value for key, value in items.items() if value is not None}


def _direct_toolchain(
    name: str,
) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
    """Adapt a declared MCP signature whose payload keys are its parameter names.

    FastMCP still sees the original parameters, annotations, defaults and docs.
    Use a handwritten adapter when the CLI payload or response differs.
    """
    def decorate(declaration: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        parameters = signature(declaration)

        @wraps(declaration)
        def invoke(*args: Any, **kwargs: Any) -> dict[str, Any]:
            try:
                bound = parameters.bind(*args, **kwargs)
            except TypeError:
                # Preserve the declared function's native argument error for direct calls.
                return declaration(*args, **kwargs)
            bound.apply_defaults()
            live = bound.arguments.pop("live")
            return _run_mcp_toolchain(name, _payload_without_none(**bound.arguments), live=live)

        return invoke

    return decorate


def _compact_operation(operation: Any) -> dict[str, Any]:
    """Expose enough catalog context for planning without large schemas."""
    return {
        "name": operation.name,
        "method": operation.method,
        "path": operation.path,
        "tags": list(operation.tags),
        "write": operation.is_write,
        "summary": operation.summary,
    }


def _compact_toolchain(toolchain: Any) -> dict[str, Any]:
    """Expose enough curated-wrapper context for planning without long operation lists."""
    return {
        "name": toolchain.name,
        "write": toolchain.is_write,
        "summary": toolchain.summary,
    }


def _run_mcp_toolchain(
    name: str,
    payload: dict[str, Any],
    *,
    live: bool = False,
) -> dict[str, Any]:
    """Invoke a toolchain through the same JSON argv path used by the CLI."""
    argv: list[str] = []
    if not live:
        argv.append("--dry-run")
    else:
        argv.append("--live")
    if payload:
        argv.extend(["--json", json.dumps(payload)])

    try:
        result = ToolchainRunner().run(name, argv)
    except ToolchainError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **result.to_dict()}


def create_server() -> FastMCP:
    """Create the MCP server instance and register bootstrap tools."""
    server = FastMCP(SERVER_NAME)

    @server.tool()
    def clickup_agent_status() -> dict[str, Any]:
        """Check whether clickup-agent is installed and locally configured."""
        return _configure_environment()

    @server.tool()
    def clickup_agent_tooling_plan(include_samples: bool = False) -> dict[str, Any]:
        """Return the generated and curated native ClickUp tool surface."""
        catalog = load_catalog()
        # This plan is designed for LLM clients deciding whether to call a
        # curated wrapper or the raw generated operation escape hatch.
        plan: dict[str, Any] = {
            "command": "clickup-agent",
            "catalog": {
                "source": catalog.source,
                "source_version": catalog.source_version,
                "operation_count": len(catalog.operations),
                "write_operation_count": len([operation for operation in catalog.operations if operation.is_write]),
            },
            "implemented_commands": [
                "clickup-agent tools list (generated OpenAPI operations)",
                "clickup-agent hotkeys list (curated wrappers)",
                "clickup-agent context manifest",
                "clickup-agent context load --task-id <id> --profile handoff",
                *[f"clickup-agent run {wrapper.name}" for wrapper in CURATED_WRAPPERS],
                "clickup-agent dev pr",
                "clickup-agent dev audit",
                "clickup-agent run <generated operation name or ID>",
            ],
            "hotkeys": [
                _compact_toolchain(toolchain)
                for toolchain in catalog.toolchains
            ],
        }
        if include_samples:
            plan["sample_operations"] = [_compact_operation(operation) for operation in catalog.operations[:10]]
        return plan

    @server.tool()
    def clickup_agent_context_manifest() -> dict[str, Any]:
        """Return the static low-token context manifest of retrievable context surfaces."""
        return build_context_manifest()

    @server.tool()
    def clickup_agent_context_load(
        task_id: str,
        profile: str = "handoff",
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        """Load compact read-only task, decision, checklist, and current PR context."""
        try:
            return {
                "ok": True,
                **load_context_profile(
                    task_id=task_id,
                    profile=profile,
                    custom_task_ids=custom_task_ids,
                    team_id=team_id,
                    timeout=timeout,
                ),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    @server.tool()
    def clickup_agent_run_operation(
        operation: str,
        payload: dict[str, Any] | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Run any generated ClickUp operation by operation id or tool name. Defaults to dry-run."""
        return _run_mcp_toolchain(operation, payload or {}, live=live)

    @server.tool()
    def clickup_agent_dev_pr(timeout: float = 10.0, repo: str | None = None) -> dict[str, Any]:
        """Inspect the current branch's GitHub PR. Read-only."""
        return inspect_dev_pr(cwd=repo, timeout=timeout).to_dict()

    @server.tool()
    @_direct_toolchain("search")
    def clickup_agent_search(
        query: str | None = None,
        list_id: str | None = None,
        workspace_id: str | None = None,
        team_id: str | None = None,
        page: int | None = None,
        include_closed: bool | None = None,
        live: bool = True,
    ) -> dict[str, Any]:
        """Search tasks across a workspace or within a list."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("list-hierarchy")
    def clickup_agent_list_hierarchy(
        workspace_id: str | None = None,
        team_id: str | None = None,
        space_id: str | None = None,
        folder_id: str | None = None,
        archived: bool | None = None,
        live: bool = True,
    ) -> dict[str, Any]:
        """List workspace, space, folder, and list names and IDs."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("get-task")
    def clickup_agent_get_task(
        task_id: str,
        summary: bool | None = None,
        fields: list[str] | str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        include_markdown_description: bool | None = None,
        live: bool = True,
    ) -> dict[str, Any]:
        """Fetch a task, optionally returning a compact summary or selected fields."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("task-statuses")
    def clickup_agent_task_statuses(
        task_id: str | None = None,
        list_id: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = True,
    ) -> dict[str, Any]:
        """Discover valid statuses for a task or list."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    def clickup_agent_create_task(
        list_id: str,
        name: str,
        description: str | None = None,
        status: str | None = None,
        assignees: list[int] | None = None,
        tags: list[str] | None = None,
        due_date: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Create a task. Defaults to dry-run unless live is true."""
        return _run_mcp_toolchain(
            "create-task",
            _payload_without_none(
                list_id=list_id,
                name=name,
                description=description,
                status=status,
                assignees=assignees,
                tags=tags,
                due_date_iso=due_date,
            ),
            live=live,
        )

    @server.tool()
    def clickup_agent_create_subtask(
        list_id: str,
        parent: str,
        name: str,
        description: str | None = None,
        status: str | None = None,
        assignees: list[int] | None = None,
        tags: list[str] | None = None,
        due_date: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Create a subtask under a parent task. Defaults to dry-run unless live is true."""
        return _run_mcp_toolchain(
            "create-subtask",
            _payload_without_none(
                list_id=list_id,
                parent=parent,
                name=name,
                description=description,
                status=status,
                assignees=assignees,
                tags=tags,
                due_date_iso=due_date,
            ),
            live=live,
        )

    @server.tool()
    @_direct_toolchain("set-status")
    def clickup_agent_set_status(
        task_id: str,
        status: str,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Update a task status. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("set-description")
    def clickup_agent_set_description(
        task_id: str,
        description: str | None = None,
        markdown_content: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Update a task description. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    def clickup_agent_update_task(
        task_id: str,
        name: str | None = None,
        status: str | None = None,
        description: str | None = None,
        markdown_content: str | None = None,
        priority: int | None = None,
        due_date: str | None = None,
        due_date_time: bool | None = None,
        start_date: str | None = None,
        start_date_time: bool | None = None,
        points: float | None = None,
        time_estimate: int | None = None,
        archived: bool | None = None,
        parent: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Update arbitrary task fields. Defaults to dry-run unless live is true."""
        return _run_mcp_toolchain(
            "update-task",
            _payload_without_none(
                task_id=task_id,
                name=name,
                status=status,
                description=description,
                markdown_content=markdown_content,
                priority=priority,
                due_date_iso=due_date,
                due_date_time=due_date_time,
                start_date_iso=start_date,
                start_date_time=start_date_time,
                points=points,
                time_estimate=time_estimate,
                archived=archived,
                parent=parent,
                custom_task_ids=custom_task_ids,
                team_id=team_id,
            ),
            live=live,
        )

    @server.tool()
    @_direct_toolchain("assign")
    def clickup_agent_assign(
        task_id: str,
        assignees: list[int],
        mode: str = "add",
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Add, remove, or replace task assignees. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("assign-me")
    def clickup_agent_assign_me(
        task_id: str,
        mode: str = "add",
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Assign the authorized user to a task. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    def clickup_agent_set_due_date(
        task_id: str,
        due_date: str,
        due_date_time: bool | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Set a task due date. Defaults to dry-run unless live is true."""
        return _run_mcp_toolchain(
            "set-due-date",
            _payload_without_none(
                task_id=task_id,
                due_date_iso=due_date,
                due_date_time=due_date_time,
                custom_task_ids=custom_task_ids,
                team_id=team_id,
            ),
            live=live,
        )

    @server.tool()
    @_direct_toolchain("comment")
    def clickup_agent_comment(
        task_id: str,
        text: str,
        notify_all: bool | None = None,
        assignee: int | None = None,
        group_assignee: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Add a task comment. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("edit-comment")
    def clickup_agent_edit_comment(
        comment_id: str,
        text: str,
        assignee: int,
        resolved: bool,
        live: bool = False,
    ) -> dict[str, Any]:
        """Edit an existing comment. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("create-checklist")
    def clickup_agent_create_checklist(
        task_id: str,
        name: str,
        items: list[Any] | None = None,
        resolved: bool | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Create a checklist and optional items on a task. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("create-checklist-item")
    def clickup_agent_create_checklist_item(
        checklist_id: str,
        name: str,
        assignee: int | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Add an item to a checklist. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("check-item")
    def clickup_agent_check_item(
        checklist_id: str,
        item_id: str,
        resolved: bool | None = None,
        name: str | None = None,
        assignee: int | None = None,
        parent: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Edit a checklist item. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("sync-checklist")
    def clickup_agent_sync_checklist(
        task_id: str,
        name: str,
        items: list[Any],
        resolve_all: bool | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Create or update checklist items by id or exact name. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("subtasks")
    def clickup_agent_subtasks(
        task_id: str,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        include_markdown_description: bool | None = None,
        live: bool = True,
    ) -> dict[str, Any]:
        """Fetch a task with subtasks expanded."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("tags")
    def clickup_agent_tags(
        task_id: str,
        add: list[str] | None = None,
        remove: list[str] | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Add or remove task tags. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("timer")
    def clickup_agent_timer(
        action: str = "current",
        workspace_id: str | None = None,
        team_id: str | None = None,
        task_id: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        billable: bool | None = None,
        assignee: int | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Inspect, start, or stop a timer. Defaults to dry-run unless live is true."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("dev-sync")
    def clickup_agent_dev_sync(
        task_id: str,
        verify_github: bool | None = None,
        required_checks: list[str] | None = None,
        repo: str | None = None,
        mode: str | None = None,
        branch: str | None = None,
        latest_commit: str | None = None,
        pr_url: str | None = None,
        pr_title: str | None = None,
        pr_number: int | str | None = None,
        pr_branch: str | None = None,
        pr_base: str | None = None,
        pr_state: str | None = None,
        name: str | None = None,
        status: str | None = None,
        priority: int | None = None,
        description: str | None = None,
        markdown_content: str | None = None,
        comment: str | None = None,
        pr_summary: bool | None = None,
        checklist: str | None = None,
        add_items: list[str] | None = None,
        check_items: list[str] | None = None,
        backlink_mode: str | None = None,
        no_backlink: bool | None = None,
        pr_title_prefix: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Sync GitHub development state into a ClickUp task. Defaults to dry-run."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("work-log")
    def clickup_agent_work_log(
        task_id: str,
        checklist: str | None = None,
        add_items: list[str] | None = None,
        checks: list[str] | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Upsert Action Items or Verification checklist state. Defaults to dry-run."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("decision-log")
    def clickup_agent_decision_log(
        task_id: str,
        decision: str,
        context: str | None = None,
        alternatives: str | None = None,
        source: str | None = None,
        pr_url: str | None = None,
        commit: str | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Append a decision record comment. Defaults to dry-run."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("hotfix-doc")
    def clickup_agent_hotfix_doc(
        list_id: str,
        title: str,
        pr_url: str,
        problem: str,
        fix: str,
        branch: str | None = None,
        merge_commit: str | None = None,
        changed_files: list[str] | None = None,
        validation: str | None = None,
        domain_tag: str | None = None,
        status: str | None = None,
        priority: int | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Create a completed documentation task for a hotfix PR. Defaults to dry-run."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    @server.tool()
    @_direct_toolchain("catch-up-docs")
    def clickup_agent_catch_up_docs(
        mode: str | None = None,
        task_id: str | None = None,
        create_task: bool | None = None,
        list_id: str | None = None,
        name: str | None = None,
        title: str | None = None,
        summary: str | None = None,
        markdown_content: str | None = None,
        branch: str | None = None,
        pr_url: str | None = None,
        pr_title: str | None = None,
        pr_state: str | None = None,
        validation: list[str] | None = None,
        action_items: list[str] | None = None,
        check_action_items: list[str] | None = None,
        verification: list[str] | None = None,
        check_verification: list[str] | None = None,
        decisions: list[str] | None = None,
        decision_context: list[str] | None = None,
        set_pr_title: str | bool | None = None,
        changed_files: list[str] | None = None,
        self_assign: bool | None = None,
        handoff: bool | None = None,
        custom_task_ids: bool | None = None,
        team_id: str | None = None,
        live: bool = False,
    ) -> dict[str, Any]:
        """Plan operational catch-up from task/PR/dev context. Defaults to dry-run."""
        raise NotImplementedError  # Signature declaration; the adapter runs the tool.

    return server


def run() -> None:
    """Run the MCP server over stdio for Cursor."""
    create_server().run()
