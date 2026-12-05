<div align="center">

# 🤖 Cursor Multi-Agent Studio

**A lightweight, zero-framework Multi-Agent AI Coding IDE in Pure Python & FastAPI**  
*Create custom AI agents & roles, reorder your pipeline, configure revision loops (1–50 or single-pass), edit existing projects, run code & pytest live, and preview HTML/JS apps — all in a Cursor-style Dark/Light IDE.*

[![English](https://img.shields.io/badge/Lang-English-blue?style=for-the-badge)](README.md)
[![فارسی](https://img.shields.io/badge/زبان-فارسی-green?style=for-the-badge)](README.fa.md)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

</div>

---

## ✨ Key Features

- **🧩 Dynamic Multi-Agent Pipeline & Custom Roles**
  - Start with 4 built-in agents (**Architect**, **Coder**, **QA Tester**, **Security Auditor**) or build your own team from scratch.
  - **Add unlimited new agents & custom roles** (UI/UX Designer, Code Optimizer, Code Reviewer, Technical Writer, or fully custom system prompts).
  - **Reorder agents** (`▲` / `▼`) to control the exact execution sequence.
  - **Edit roles, icons, models, system prompts, and run-once behavior** anytime — saved automatically in `localStorage`.
  - **Enable/Disable individual agents** with a single click.
- **🔁 Flexible Loop Control (1–50 Rounds or Disabled)**
  - Configure automatic revision/fix loops from **1 up to 50 rounds**.
  - **Disable looping** completely for fast single-pass execution where every enabled agent runs once in order.
- **🎨 Cursor-Style 3-Pane IDE (Dark & Light Themes)**
  - File Explorer with search & quick-run, Code Editor with line numbers & shortcuts (`Ctrl+S`, `Ctrl+Enter`), Live HTML/JS Preview sandbox, Integrated Bottom Terminal, and AI Agents Chat panel.
  - Instant **Dark / Light theme** toggle persisted in `localStorage`.
- **▶️ Built-in Safe Code & Pytest Runner**
  - Execute Python, Node.js, and `pytest` directly inside the IDE with configurable timeouts (`10s`–`60s`) and live stdout/stderr output.
- **🔌 Multi-Provider Support (Local & Cloud)**
  - Works with **CLI_to_API**, **Ollama** (local), **llama.cpp** (local), and **OpenAI / any OpenAI-compatible API**.
  - Assign a **different LLM model to each agent**!
- **📁 Existing Project Editing + ZIP Export**
  - Point to any local project folder to inspect, edit in-place, compute real unified diffs, or download generated workspaces as a `.zip` archive.
- **🪶 Zero Agent Frameworks**
  - Pure Python + FastAPI + `httpx` + single-file HTML/CSS/JS frontend. Easy to read, hack, and extend.

---

## 📸 Screenshots

### Dark Mode (Cursor-Style 3-Pane IDE + Integrated Terminal)
![Cursor Multi-Agent Studio - Dark Mode](docs/screenshots/dark-mode.png)

### Add / Edit Custom Agent & Role Modal
![Add or Edit Custom Agent and Role](docs/screenshots/agent-editor.png)

### Light Mode (Custom 5-Agent Pipeline)
![Cursor Multi-Agent Studio - Light Mode](docs/screenshots/light-mode.png)

---

## 🚀 Quick & Easy Installation

### Prerequisites
- **Python 3.10+** ([Download Python](https://www.python.org/downloads/) — on Windows, check *"Add Python to PATH"* during installation).
- An LLM provider (any one of):
  - **Ollama** (recommended for local free usage): [ollama.com](https://ollama.com/)
  - **OpenAI / OpenRouter / DeepSeek / Groq** (any OpenAI-compatible API key)
  - **llama.cpp** server
  - **CLI_to_API** (optional local bridge on port `8787`)

---

### Option 1: One-Click Run (Windows) — Easiest! ⚡

1. Clone or download this repository:
   ```bash
   git clone https://github.com/alipyth/Multi_Agent_Team.git
   cd Multi_Agent_Team
   ```
2. Double-click **`run.bat`** or **`start_all.bat`** (or run it from terminal).
   - It automatically checks Python, installs missing packages from `requirements.txt`, auto-installs and starts **[CLI_to_API](https://github.com/alipyth/CLI_to_API)** on port `8787`, starts the studio on `http://127.0.0.1:8020`, and opens your browser!

---

### Option 2: One-Command Run (macOS / Linux) 🐧🍎

```bash
git clone https://github.com/alipyth/Multi_Agent_Team.git
cd Multi_Agent_Team
chmod +x run.sh
./run.sh
```

---

### Option 3: Manual Setup (All Platforms) 🛠️

```bash
# 1. Clone the repository
git clone https://github.com/alipyth/Multi_Agent_Team.git
cd Multi_Agent_Team

# 2. (Optional) Create & activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
python -m uvicorn server:app --host 127.0.0.1 --port 8020
```

Then open **[http://localhost:8020](http://localhost:8020)** in your browser.

---

## 🔌 Connecting an LLM Provider

In the top bar of the UI, choose your provider and click **🔄 Test Connection (تست اتصال)**:

| Provider | Default URL | Notes |
| :--- | :--- | :--- |
| **Ollama (Local)** | `http://127.0.0.1:11434` | Run `ollama serve` & pull a model (e.g. `ollama pull qwen2.5-coder:7b`) |
| **OpenAI / Compatible** | `https://api.openai.com/v1` | Enter your API key (also works with OpenRouter, DeepSeek, Together, etc.) |
| **llama.cpp (Local)** | `http://127.0.0.1:8080` | Run `llama-server -m model.gguf --port 8080` |
| **CLI_to_API** | `http://127.0.0.1:8787` | Optional local CLI bridge (`python -m cli2api serve --port 8787`) |

---

## 🧩 Customizing Agents, Roles & Loops

1. **Add a New Agent / Role**: Click **`+ ایجنت جدید`** in the agents panel. Pick a ready-made preset (Architect, Coder, Tester, Security, UI/UX Designer, Optimizer, Reviewer, Docs Writer) or write your own **Name**, **Icon**, **Behavior Type**, **Model**, and **System Prompt**.
2. **Reorder Execution Pipeline**: Use the **`▲`** and **`▼`** buttons on any agent card to change its exact execution order (`#1`, `#2`, `#3`, ...).
3. **Edit or Disable Any Agent**: Click **`✏️`** to edit role/prompt, uncheck the box to temporarily disable an agent, or click **`🗑️`** to delete it.
4. **Configure Loops**:
   - Check **`🔁 لوپ`** and set rounds from **`1` to `50`** for iterative test-and-fix cycles.
   - Uncheck **`🔁 لوپ`** to disable looping and run a single pass through all enabled agents.

---

## 💻 Terminal CLI Mode

You can also run the multi-agent team directly from your terminal without the web UI:

```bash
# Run with default 4 agents and up to 4 rounds
python team_cli.py "Build a scientific calculator with pytest unit tests" --provider ollama --url http://127.0.0.1:11434 --model qwen2.5-coder:7b --rounds 6

# Run a single pass with looping disabled
python team_cli.py "Create a responsive Snake game in index.html" --no-loop

# Edit an existing project folder in-place
python team_cli.py "Add dark mode toggle and unit tests" --project-dir ./my_project --rounds 10
```

---

## 🧪 Running Tests

```bash
python -m pytest -v
```

---

## 📂 Project Structure

```text
.
├── core.py                   # Dynamic multi-agent engine, role presets, loop & diff logic
├── server.py                 # FastAPI backend, SSE streaming, safe code runner, ZIP export
├── team_cli.py               # Terminal CLI interface
├── static/
│   └── index.html            # Cursor-style 3-pane IDE UI (Dark/Light, Agent Manager, Terminal)
├── docs/
│   └── screenshots/          # README screenshots (Dark, Light, Agent Editor)
├── requirements.txt          # Minimal Python dependencies
├── run.bat                   # One-click Windows launcher
├── start_all.bat             # Alternative Windows launcher
├── run.sh                    # One-command macOS/Linux launcher
├── test_solution.py          # Backend, API, dynamic agents & loop tests
├── test_cursor_ui_runner.py  # UI & safe code runner tests
├── conftest.py               # Pytest config (ignores workspace_out)
├── README.md                 # English documentation
├── README.fa.md              # Persian documentation (مستندات فارسی)
└── LICENSE                   # MIT License
```

---

## 👨‍💻 Developer & Contact

- **Developer:** Ali Jahani
- **Telegram Channel:** [t.me/tarfandoonchannel](https://t.me/tarfandoonchannel)
- **GitHub:** [github.com/alipyth/Multi_Agent_Team](https://github.com/alipyth/Multi_Agent_Team)

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
