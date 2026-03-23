from __future__ import annotations

import json
from typing import Any

from langchain.agents.middleware import wrap_tool_call
from langchain.messages import ToolMessage
from langchain_core.tools import ToolException


META_KEYS_TO_REMOVE = {"meta", "created_at", "updated_at", "generated_at"}


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text") or item.get("content") or json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    try:
        return json.dumps(content, ensure_ascii=False, indent=2, default=str)
    except TypeError:
        return str(content)



def _strip_meta(data: Any) -> Any:
    if isinstance(data, dict):
        return {
            key: _strip_meta(value)
            for key, value in data.items()
            if key not in META_KEYS_TO_REMOVE
        }
    if isinstance(data, list):
        return [_strip_meta(item) for item in data]
    return data



def _format_task(task: dict[str, Any]) -> str:
    return (
        f"id={task.get('id', '?')} | titel={task.get('title', 'okänd uppgift')} | "
        f"kurs={task.get('course', '-')} | deadline={task.get('due_date', '-')} | "
        f"prioritet={task.get('priority', '-')} | status={task.get('status', '-')} | "
        f"estimerad_tid={task.get('estimated_minutes', '-')} min"
    )



def _format_for_agent(raw_text: str) -> str:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return f"Bearbetat verktygsresultat:\n{raw_text}"

    cleaned = _strip_meta(parsed)
    if not isinstance(cleaned, dict):
        return "Bearbetat verktygsresultat:\n" + json.dumps(cleaned, ensure_ascii=False, indent=2, default=str)

    summary = cleaned.get("summary")
    task = cleaned.get("task")
    tasks = cleaned.get("tasks")
    plan = cleaned.get("plan")

    lines: list[str] = []
    if summary:
        lines.append(f"Sammanfattning: {summary}")

    if isinstance(task, dict):
        lines.append("Uppgift:")
        lines.append(_format_task(task))

    if isinstance(tasks, list):
        lines.append("Uppgifter:")
        if not tasks:
            lines.append("Inga uppgifter hittades.")
        else:
            for task_item in tasks:
                if isinstance(task_item, dict):
                    lines.append(_format_task(task_item))

    if isinstance(plan, dict):
        lines.append(
            f"Studieplan: datum={plan.get('target_date', '-')} | använda_minuter={plan.get('used_minutes', 0)} | "
            f"tillgängliga_minuter={plan.get('available_minutes', 0)}"
        )
        selected = plan.get("selected_tasks", [])
        if isinstance(selected, list) and selected:
            lines.append("Valda uppgifter:")
            for task_item in selected:
                if isinstance(task_item, dict):
                    lines.append(_format_task(task_item))

    if not lines:
        return "Bearbetat verktygsresultat:\n" + json.dumps(cleaned, ensure_ascii=False, indent=2, default=str)

    return "Bearbetat verktygsresultat:\n" + "\n".join(lines)



def _friendly_tool_error_text(request, exc: Exception) -> str:
    tool_name = getattr(request, "tool_call", {}).get("name", "okänt verktyg")
    args = getattr(request, "tool_call", {}).get("args", {})

    lines = [
        f"Verktyget '{tool_name}' misslyckades.",
        f"Fel: {str(exc)}",
    ]

    if tool_name == "mark_task_done":
        lines.append(
            "Använd bara ett riktigt task_id från list_tasks. Om id saknas, lista uppgifterna först och använd sedan id-fältet."
        )
    elif tool_name == "create_task":
        lines.append("Kontrollera att titel, kurs, deadline, prioritet och estimerad tid är korrekta.")

    if args:
        try:
            lines.append("Anropade argument: " + json.dumps(args, ensure_ascii=False))
        except TypeError:
            lines.append(f"Anropade argument: {args}")

    return "\n".join(lines)


@wrap_tool_call
async def normalize_mcp_tool_output(request, handler):
    try:
        result = await handler(request)
    except (ToolException, ValueError, RuntimeError) as exc:
        return ToolMessage(
            content=_friendly_tool_error_text(request, exc),
            tool_call_id=getattr(request, "tool_call_id", None) or getattr(request, "tool_call", {}).get("id", "tool_error"),
            name=getattr(request, "tool_call", {}).get("name", None),
            status="error",
        )

    if not isinstance(result, ToolMessage):
        return result

    normalized_content = _format_for_agent(_content_to_text(result.content))
    return ToolMessage(
        content=normalized_content,
        tool_call_id=result.tool_call_id,
        name=getattr(result, "name", None),
        artifact=getattr(result, "artifact", None),
        status=getattr(result, "status", "success"),
    )
