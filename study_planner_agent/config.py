from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY") or os.getenv("OLLAMA_BEARER_TOKEN", "")
OLLAMA_AUTH_HEADER_NAME = os.getenv("OLLAMA_AUTH_HEADER_NAME", "Authorization").strip() or "Authorization"
OLLAMA_AUTH_SCHEME = os.getenv("OLLAMA_AUTH_SCHEME", "Bearer").strip()
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8008/mcp")

ALLOWED_MCP_TOOLS = {
    "create_task",
    "list_tasks",
    "mark_task_done",
    "generate_daily_plan",
    "task_stats",
}
