# Study Planner Ollama Agent

Ett separat agentrepo för uppgiften. Agenten använder **Ollama**, hämtar verktyg från MCP-servern och filtrerar dem innan de läggs till i agenten.

## Vad som uppfyller uppgiften

- Agenten är i **ett separat repo**
- Agenten kopplas till MCP-servern via `langchain-mcp-adapters`
- Agenten får **bara en delmängd** av serverns tools
- Tool-output från MCP-servern bearbetas i agent-repot med **middleware** och `@wrap_tool_call`

## Filtrering av verktyg

Servern exponerar alla tools, men agenten får bara:

- `create_task`
- `list_tasks`
- `mark_task_done`
- `generate_daily_plan`
- `task_stats`

Exempel på tools som **inte** skickas vidare till agenten:

- `delete_task`
- `update_task_status`
- `log_study_session`

Detta görs i `study_planner_agent/main.py`.

## Middleware för tool-output

I `study_planner_agent/middleware.py` finns ett `@wrap_tool_call`-middleware som:

- tar emot resultatet från MCP-tool
- normaliserar innehållet
- tar bort interna metadatafält
- skickar ett renare, mer agentvänligt resultat vidare

## Kör igång agenten

### 1. Se till att Ollama kör lokalt
Exempel:

```bash
ollama serve
```

Lägg sedan in en modell lokalt, till exempel en modell du redan använder i Ollama.

### 2. Skapa `.env`
Kopiera:

```bash
cp .env.example .env
```

### 3. Installera och kör
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m study_planner_agent.main
```

## Exempel på frågor till agenten

- “Skapa en uppgift: läsa kapitel 4 i kursen Python, deadline 2026-03-30, hög prioritet, 90 minuter”
- “Visa alla öppna uppgifter”
- “Planera min studiedag för 2026-03-24 med 120 minuter”
- “Visa statistik för mina uppgifter”

## Projektstruktur

```text
study-planner-ollama-agent/
├── README.md
├── requirements.txt
├── .env
├── docs/
│   └── architecture_flow.svg
└── study_planner_agent/
    ├── __init__.py
    ├── config.py
    ├── main.py
    └── middleware.py
```

## Körordning

1. Starta MCP-server-repot
2. Starta Ollama
3. Starta agent-repot
4. Testa frågor i CLI:t
