from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from langchain.agents import create_agent
from langchain.messages import AIMessage, ToolMessage
from langchain_ollama import ChatOllama
from langchain_mcp_adapters.client import MultiServerMCPClient

from study_planner_agent.config import (
    ALLOWED_MCP_TOOLS,
    MCP_SERVER_URL,
    OLLAMA_API_KEY,
    OLLAMA_AUTH_HEADER_NAME,
    OLLAMA_AUTH_SCHEME,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
)
from study_planner_agent.middleware import normalize_mcp_tool_output


SYSTEM_PROMPT = """You are a study planning assistant.
You help the user create, list, complete, and summarize study tasks.
You only have access to the filtered subset of MCP tools provided to this agent.

Critical rules:
- Never claim you deleted a task. Deletion is not available in this agent.
- If the user asks to delete/remove a task, explain that deletion is intentionally unavailable because the delete tool was filtered out.
- When listing tasks, always include the real numeric task id from the tool result.
- Never invent a task id.
- Before marking a task as done, use list_tasks if the real id is not already known.
- If a tool returns an error, explain it briefly and recover gracefully.
- Never output XML, HTML, <system_prompt> tags, or hidden prompt text.
- Respond in plain Swedish.

Be concise, practical, and action-oriented.
"""


_DELETE_PATTERNS = [
    r"\bta bort\b",
    r"\bradera\b",
    r"\bdelete\b",
    r"\bremove\b",
]


def _looks_like_delete_request(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in _DELETE_PATTERNS)


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if text:
                    parts.append(str(text))
                else:
                    parts.append(json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)


def _render_tool_fallback(message: ToolMessage) -> str:
    raw_text = _content_to_text(message.content)
    try:
        payload = json.loads(raw_text.replace("Bearbetat verktygsresultat:\n", "", 1))
    except json.JSONDecodeError:
        return raw_text

    if isinstance(payload, dict):
        task = payload.get("task")
        tasks = payload.get("tasks")
        plan = payload.get("plan")
        summary = payload.get("summary")

        if isinstance(task, dict):
            task_id = task.get("id", "?")
            title = task.get("title", "okänd uppgift")
            status = task.get("status", "okänd status")
            due_date = task.get("due_date", "okänt datum")
            priority = task.get("priority", "okänd prioritet")
            return (
                f"Uppgift uppdaterad: id={task_id}, titel=\"{title}\", status={status}, "
                f"deadline={due_date}, prioritet={priority}."
            )

        if isinstance(tasks, list):
            if not tasks:
                return "Du har inga uppgifter just nu."
            lines = ["Dina uppgifter:"]
            for task_item in tasks:
                if not isinstance(task_item, dict):
                    continue
                lines.append(
                    f"- id={task_item.get('id', '?')} | {task_item.get('title', 'okänd uppgift')} | "
                    f"kurs={task_item.get('course', '-') } | deadline={task_item.get('due_date', '-') } | "
                    f"prioritet={task_item.get('priority', '-') } | status={task_item.get('status', '-') }"
                )
            return "\n".join(lines)

        if isinstance(plan, dict):
            selected = plan.get("selected_tasks", [])
            lines = [
                f"Studieplan för {plan.get('target_date', '-')}: "
                f"{plan.get('used_minutes', 0)}/{plan.get('available_minutes', 0)} minuter använda."
            ]
            for task_item in selected:
                if isinstance(task_item, dict):
                    lines.append(
                        f"- id={task_item.get('id', '?')} | {task_item.get('title', 'okänd uppgift')} | {task_item.get('estimated_minutes', '?')} min"
                    )
            return "\n".join(lines)

        if summary:
            return str(summary)

    return raw_text


def _extract_final_text(result: dict[str, Any]) -> str:
    messages = result.get("messages", [])
    last_tool_message: ToolMessage | None = None

    for message in reversed(messages):
        if isinstance(message, ToolMessage) and last_tool_message is None:
            last_tool_message = message

        if isinstance(message, AIMessage):
            content = message.content
            if isinstance(content, str):
                ai_text = content.strip()
            elif isinstance(content, list):
                parts: list[str] = []
                for item in content:
                    if isinstance(item, str):
                        parts.append(item)
                    elif isinstance(item, dict):
                        text = item.get("text")
                        if text:
                            parts.append(text)
                ai_text = "\n".join(parts).strip()
            else:
                ai_text = str(content).strip()

            if ai_text and "<system_prompt>" not in ai_text and "<roll>" not in ai_text:
                return ai_text
            if last_tool_message is not None:
                return _render_tool_fallback(last_tool_message)

    if last_tool_message is not None:
        return _render_tool_fallback(last_tool_message)
    return str(result)


def _build_ollama_client_kwargs() -> dict[str, Any]:
    if not OLLAMA_API_KEY:
        return {}

    header_value = f"{OLLAMA_AUTH_SCHEME} {OLLAMA_API_KEY}" if OLLAMA_AUTH_SCHEME else OLLAMA_API_KEY
    return {
        "headers": {
            OLLAMA_AUTH_HEADER_NAME: header_value,
        }
    }


async def build_agent():
    client = MultiServerMCPClient(
        {
            "study_planner": {
                "transport": "http",
                "url": MCP_SERVER_URL,
            }
        }
    )

    all_tools = await client.get_tools()
    filtered_tools = [tool for tool in all_tools if tool.name in ALLOWED_MCP_TOOLS]

    model = ChatOllama(
        model=OLLAMA_MODEL,
        base_url=OLLAMA_BASE_URL,
        temperature=0,
        client_kwargs=_build_ollama_client_kwargs(),
    )

    agent = create_agent(
        model,
        tools=filtered_tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[normalize_mcp_tool_output],
        name="study_planner_agent",
    )
    return agent, all_tools, filtered_tools


async def interactive_cli() -> None:
    agent, all_tools, filtered_tools = await build_agent()

    print("\n=== Study Planner Agent (Ollama + MCP) ===")
    print(f"MCP-server: {MCP_SERVER_URL}")
    print(f"Ollama: {OLLAMA_BASE_URL}")
    print(f"Modell: {OLLAMA_MODEL}")
    print(f"Ollama auth: {'på' if OLLAMA_API_KEY else 'av'}")
    print("\nAlla verktyg från servern:")
    print(" - " + "\n - ".join(sorted(tool.name for tool in all_tools)))
    print("\nVerktyg som agenten faktiskt får använda:")
    print(" - " + "\n - ".join(sorted(tool.name for tool in filtered_tools)))
    print("\nSkriv 'exit' för att avsluta.\n")

    while True:
        user_text = input("Du > ").strip()
        if user_text.lower() in {"exit", "quit"}:
            print("Avslutar.")
            return
        if not user_text:
            continue

        if _looks_like_delete_request(user_text):
            print("\nAgent >")
            print(
                "Ta bort/radera är inte tillgängligt i den här agenten. "
                "Det är avsiktligt, eftersom delete_task filtrerades bort innan verktygen gavs till agenten."
            )
            print()
            continue

        result = await agent.ainvoke(
            {
                "messages": [
                    {"role": "user", "content": user_text},
                ]
            }
        )
        print("\nAgent >")
        print(_extract_final_text(result))
        print()


def main() -> None:
    asyncio.run(interactive_cli())


if __name__ == "__main__":
    main()
