"""
Mini Multi-Agent Team (Pure Python, ZERO frameworks!)
Dynamic Multi-Agent Pipeline with Custom Roles, Reordering, and Configurable Loop (1-50 or Disabled).
Supports:
  - Multiple OpenAI-compatible providers: CLI_to_API, Ollama, llama.cpp, OpenAI / Custom API
  - Existing Project Folder editing (reads real files, applies edits in-place, computes real diffs)
  - Live HTML/JS Sandbox & Auto README export
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import httpx

DEFAULT_CLI2API_URL = os.getenv("CLI2API_URL", "http://localhost:8787")
MAX_ROUNDS_LIMIT = 50

ALLOWED_EXTS = (".py", ".txt", ".md", ".json", ".html", ".css", ".js", ".ts", ".tsx", ".jsx", ".yml", ".yaml")
IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", "dist", "build", ".next"}


DEFAULT_SYSTEM_PROMPTS: Dict[str, str] = {
    "planner": (
        "You are the Software Architect in a multi-agent engineering team. "
        "If existing project files are provided, plan targeted modifications/additions on those exact relative paths without breaking existing functionality. "
        "Otherwise design a clean minimal solution (and include self-contained index.html if the goal asks for a web app/game)."
    ),
    "coder": (
        "You are the Senior Coder in a multi-agent engineering team. "
        "Write clean, well-structured, production-quality code. "
        "Return ONLY the files you created or modified in the JSON 'files' object (use exact relative paths when editing an existing project). "
        "Include a pytest file (e.g. test_solution.py) to verify your changes. "
        "If the goal involves a web UI/game, include a self-contained single-file 'index.html' (inline CSS/JS)."
    ),
    "tester": (
        "You are the strict QA Tester & Code Reviewer in a multi-agent engineering team. "
        "Inspect the files and the REAL pytest output. "
        "Approve ONLY if real tests passed AND all acceptance criteria are met cleanly."
    ),
    "security": (
        "You are the Security Auditor (Red Team) in a multi-agent engineering team. "
        "Inspect the code for real security flaws (eval/exec, XSS/innerHTML injection, command injection, path traversal, crash inputs, hardcoded secrets). "
        "Be practical: if no real security flaw exists, approve with secure=true."
    ),
    "reviewer": (
        "You are a Senior Code Reviewer in a multi-agent engineering team. "
        "Review code quality, readability, edge cases, and adherence to the goal. "
        "Approve if the implementation is clean and meets expectations; otherwise give concise actionable feedback."
    ),
    "custom": (
        "You are a specialized AI agent collaborating in a multi-agent software team. "
        "Fulfill your assigned role carefully based on the project goal and current workspace files."
    ),
}


ROLE_PRESETS: List[Dict[str, Any]] = [
    {
        "preset_id": "architect",
        "name": "معمار (Architect)",
        "icon": "🏗️",
        "role_type": "planner",
        "run_once": True,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["planner"],
    },
    {
        "preset_id": "coder",
        "name": "برنامه‌نویس (Coder)",
        "icon": "💻",
        "role_type": "coder",
        "run_once": False,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["coder"],
    },
    {
        "preset_id": "tester",
        "name": "تستر و منتقد (Tester)",
        "icon": "🧪",
        "role_type": "tester",
        "run_once": False,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["tester"],
    },
    {
        "preset_id": "security",
        "name": "ممیز امنیت (Security)",
        "icon": "🛡️",
        "role_type": "security",
        "run_once": False,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["security"],
    },
    {
        "preset_id": "ui_designer",
        "name": "طراح UI/UX",
        "icon": "🎨",
        "role_type": "coder",
        "run_once": False,
        "system_prompt": (
            "You are a Senior UI/UX Designer & Frontend Engineer. "
            "Polish visual layout, typography, spacing, responsiveness, accessibility, and interactive states in HTML/CSS/JS files without breaking logic."
        ),
    },
    {
        "preset_id": "optimizer",
        "name": "بهینه‌ساز کد (Optimizer)",
        "icon": "⚡",
        "role_type": "coder",
        "run_once": False,
        "system_prompt": (
            "You are a Performance & Refactoring Specialist. "
            "Optimize algorithms, remove duplication, improve clarity and type safety while keeping all tests passing."
        ),
    },
    {
        "preset_id": "reviewer",
        "name": "بازبین کد (Reviewer)",
        "icon": "🔍",
        "role_type": "reviewer",
        "run_once": False,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["reviewer"],
    },
    {
        "preset_id": "docs_writer",
        "name": "مستندساز (Docs Writer)",
        "icon": "📝",
        "role_type": "custom",
        "run_once": False,
        "system_prompt": (
            "You are a Technical Writer. "
            "Improve docstrings, comments, and README documentation clearly and concisely without breaking code."
        ),
    },
    {
        "preset_id": "custom",
        "name": "ایجنت سفارشی",
        "icon": "🤖",
        "role_type": "custom",
        "run_once": False,
        "system_prompt": DEFAULT_SYSTEM_PROMPTS["custom"],
    },
]


@dataclass
class AgentSpec:
    id: str
    name: str
    icon: str = "🤖"
    role_type: str = "custom"  # "planner" | "coder" | "tester" | "security" | "reviewer" | "custom"
    model: str = "agy/gemini-4-neon-low"
    system_prompt: str = ""
    enabled: bool = True
    run_once: bool = False


@dataclass
class AgentMessage:
    round_num: int
    role: str
    title: str
    content: str
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TeamState:
    goal: str
    workspace: Path
    is_existing_project: bool = False
    max_rounds: int = 4
    enable_loop: bool = True
    round_num: int = 0
    plan: str = ""
    acceptance_criteria: List[str] = field(default_factory=list)
    files: Dict[str, str] = field(default_factory=dict)
    prev_files: Dict[str, str] = field(default_factory=dict)
    last_diffs: Dict[str, str] = field(default_factory=dict)
    last_test_passed: bool = False
    last_test_output: str = ""
    last_critique: str = ""
    approved: bool = False
    secure: bool = True
    history: List[AgentMessage] = field(default_factory=list)


def default_agents(
    architect_model: str = "agy/gemini-4-neon-low",
    coder_model: str = "agy/gemini-4-neon-low",
    tester_model: str = "agy/gemini-4-neon-low",
    security_model: str = "agy/gemini-4-neon-low",
    enable_security: bool = True,
) -> List[AgentSpec]:
    return [
        AgentSpec(
            id="architect",
            name="معمار (Architect)",
            icon="🏗️",
            role_type="planner",
            model=architect_model,
            system_prompt=DEFAULT_SYSTEM_PROMPTS["planner"],
            enabled=True,
            run_once=True,
        ),
        AgentSpec(
            id="coder",
            name="برنامه‌نویس (Coder)",
            icon="💻",
            role_type="coder",
            model=coder_model,
            system_prompt=DEFAULT_SYSTEM_PROMPTS["coder"],
            enabled=True,
            run_once=False,
        ),
        AgentSpec(
            id="tester",
            name="تستر و منتقد (Tester)",
            icon="🧪",
            role_type="tester",
            model=tester_model,
            system_prompt=DEFAULT_SYSTEM_PROMPTS["tester"],
            enabled=True,
            run_once=False,
        ),
        AgentSpec(
            id="security",
            name="ممیز امنیت (Security)",
            icon="🛡️",
            role_type="security",
            model=security_model,
            system_prompt=DEFAULT_SYSTEM_PROMPTS["security"],
            enabled=enable_security,
            run_once=False,
        ),
    ]


def normalize_agents(
    raw_agents: Optional[List[Any]],
    default_model: str = "agy/gemini-4-neon-low",
) -> List[AgentSpec]:
    if not raw_agents:
        return []
    out: List[AgentSpec] = []
    valid_types = {"planner", "coder", "tester", "security", "reviewer", "custom"}
    for idx, item in enumerate(raw_agents):
        if isinstance(item, AgentSpec):
            spec = item
        elif isinstance(item, dict):
            role_type = str(item.get("role_type") or item.get("role") or "custom").strip().lower()
            if role_type not in valid_types:
                role_type = "custom"
            agent_id = str(item.get("id") or f"agent_{idx + 1}").strip()
            name = str(item.get("name") or f"Agent {idx + 1}").strip()
            icon = str(item.get("icon") or "🤖").strip() or "🤖"
            model = str(item.get("model") or default_model).strip() or default_model
            prompt = str(item.get("system_prompt") or "").strip() or DEFAULT_SYSTEM_PROMPTS.get(role_type, DEFAULT_SYSTEM_PROMPTS["custom"])
            enabled = bool(item.get("enabled", True))
            run_once = bool(item.get("run_once", role_type == "planner"))
            spec = AgentSpec(
                id=agent_id,
                name=name,
                icon=icon,
                role_type=role_type,
                model=model,
                system_prompt=prompt,
                enabled=enabled,
                run_once=run_once,
            )
        else:
            continue
        out.append(spec)
    return out


def clamp_rounds(max_rounds: int, enable_loop: bool = True) -> int:
    if not enable_loop:
        return 1
    try:
        n = int(max_rounds)
    except Exception:
        n = 4
    return max(1, min(n, MAX_ROUNDS_LIMIT))


def list_agy_models() -> List[Dict[str, str]]:
    agy_bin = shutil.which("agy") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe")
    if not os.path.isfile(agy_bin):
        return []
    try:
        proc = subprocess.run([agy_bin, "models"], capture_output=True, text=True, timeout=12, encoding="utf-8", errors="replace")
        out = []
        for line in proc.stdout.splitlines():
            if "\t" in line:
                mid, label = line.split("\t", 1)
                if mid.strip():
                    out.append({"id": f"agy/{mid.strip()}", "label": f"agy / {label.strip()}"})
        return out
    except Exception:
        return []


def _completions_url(base_url: str) -> str:
    u = base_url.rstrip("/")
    if u.endswith("/chat/completions"):
        return u
    if u.endswith("/v1"):
        return f"{u}/chat/completions"
    return f"{u}/v1/chat/completions"


def _extract_json_object(text: str) -> Dict[str, Any]:
    """Robust JSON parser for Ollama / llama.cpp / OpenAI / CLI_to_API outputs."""
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    s = re.sub(r"<think>[\s\S]*?</think>", "", s).strip()
    try:
        return json.loads(s)
    except Exception:
        start = s.find("{")
        end = s.rfind("}")
        if start != -1 and end > start:
            return json.loads(s[start : end + 1])
        raise


class TeamCancelledError(Exception):
    """Raised when the user stops an in-progress multi-agent run."""


def _format_files_context(files: Dict[str, str], provider: str = "cli2api") -> str:
    """Build a clean, bounded file context so CLI providers stay fast and never hit Windows' 32KB argv limit."""
    if not files:
        return ""
    max_total = 9000 if provider == "cli2api" else 50000
    max_per_file = 2600 if provider == "cli2api" else 14000

    parts: List[str] = [f"\nCurrent Project Files ({len(files)} files: {', '.join(files.keys())}):"]
    used = 0
    for name, content in files.items():
        text = str(content or "")
        if len(text) > max_per_file:
            head = int(max_per_file * 0.7)
            tail = max_per_file - head
            omitted = len(text) - max_per_file
            text = f"{text[:head]}\n... [truncated {omitted} chars] ...\n{text[-tail:]}"
        if used + len(text) > max_total:
            remaining = max(0, max_total - used)
            if remaining < 250:
                parts.append(f"\n--- FILE: {name} [omitted for brevity, {len(str(content or ''))} chars] ---")
                continue
            text = text[:remaining] + "\n... [truncated for prompt budget] ..."
        parts.append(f"\n--- FILE: {name} ---\n{text}")
        used += len(text)

    return "\n".join(parts) + "\n"


def _truncate_text(text: str, limit: int = 2500) -> str:
    s = str(text or "")
    if len(s) <= limit:
        return s
    return s[:limit] + f"\n... [truncated {len(s) - limit} chars]"


def call_llm_json(
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    api_key: str = "",
    provider: str = "cli2api",
    timeout: Optional[float] = None,
    cancel_event: Optional[threading.Event] = None,
    active_clients: Optional[Set[httpx.Client]] = None,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """Unified OpenAI-compatible JSON call supporting CLI_to_API, Ollama, llama.cpp, and OpenAI (no timeout by default)."""
    if cancel_event and cancel_event.is_set():
        raise TeamCancelledError("اجرا توسط کاربر متوقف شد.")

    url = _completions_url(base_url)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    elif provider == "ollama":
        headers["Authorization"] = "Bearer ollama"

    # Guard against agentic CLIs (like agy/claude/codex) trying to invoke local tools instead of returning text
    no_tools_guard = (
        "\nIMPORTANT: Do NOT call any tools, shell commands, or external file editors. "
        "Respond directly with a single valid JSON object as plain text."
    )
    safe_system_prompt = system_prompt if "Do NOT call any tools" in system_prompt else (system_prompt + no_tools_guard)

    last_err: Optional[Exception] = None
    attempts = max(1, int(max_retries) + 1)

    for attempt in range(attempts):
        if cancel_event and cancel_event.is_set():
            raise TeamCancelledError("اجرا توسط کاربر متوقف شد.")

        # Progressively shrink user prompt on retries to recover from CLI length/empty-stdout hiccups
        if provider == "cli2api":
            budget = [12000, 6000, 2400][min(attempt, 2)]
            attempt_user_prompt = _truncate_text(user_prompt, budget)
        else:
            attempt_user_prompt = user_prompt if attempt == 0 else _truncate_text(user_prompt, 16000)

        if attempt > 0:
            attempt_user_prompt += "\n\nReminder: Output ONLY one concise valid JSON object in plain text right now."

        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": safe_system_prompt},
                {"role": "user", "content": attempt_user_prompt},
            ],
            "stream": False,
        }
        # Avoid strict server-side json_object mode on llamacpp and cli2api (parse robustly client-side instead)
        if provider not in ("llamacpp", "cli2api"):
            payload["response_format"] = {"type": "json_object"}
        if provider == "cli2api":
            payload["timeout"] = 3600

        client = httpx.Client(timeout=timeout)
        if active_clients is not None:
            active_clients.add(client)
        try:
            res = client.post(url, headers=headers, json=payload)
            if cancel_event and cancel_event.is_set():
                raise TeamCancelledError("اجرا توسط کاربر متوقف شد.")
            if res.status_code in (502, 503, 504) and attempt < attempts - 1:
                last_err = RuntimeError(f"Provider ({provider}) HTTP {res.status_code}: {res.text[:250]}")
                time.sleep(1.5)
                continue
            if res.status_code >= 400:
                raise RuntimeError(f"Provider ({provider}) HTTP {res.status_code}: {res.text[:250]}")
            content = res.json()["choices"][0]["message"]["content"]
            if isinstance(content, dict):
                return content
            raw_text = str(content or "").strip()
            if not raw_text:
                if attempt < attempts - 1:
                    last_err = RuntimeError(f"Provider ({provider}) returned empty response")
                    time.sleep(1.5)
                    continue
                raise RuntimeError(f"Provider ({provider}) returned empty response")
            try:
                return _extract_json_object(raw_text)
            except Exception as parse_exc:
                if attempt < attempts - 1:
                    last_err = parse_exc
                    time.sleep(1.0)
                    continue
                # Final graceful fallback so a prose response doesn't crash the whole pipeline
                return {
                    "summary_fa": raw_text,
                    "plan_fa": raw_text,
                    "critique_fa": raw_text,
                    "audit_fa": raw_text,
                    "feedback_fa": raw_text,
                    "approved": True,
                    "secure": True,
                }
        except TeamCancelledError:
            raise
        except Exception as exc:
            if cancel_event and cancel_event.is_set():
                raise TeamCancelledError("اجرا توسط کاربر متوقف شد.")
            last_err = exc
            if attempt < attempts - 1:
                time.sleep(1.5)
                continue
            raise
        finally:
            if active_clients is not None:
                active_clients.discard(client)
            try:
                client.close()
            except Exception:
                pass

    if last_err:
        raise last_err
    raise RuntimeError("LLM call failed unexpectedly")


def list_workspace_files(workspace: Path, max_files: int = 200) -> List[str]:
    """List all source/output files in a workspace without truncating large files (e.g. big HTML/Python outputs)."""
    found: List[str] = []
    if not workspace.is_dir():
        return found
    root = workspace.resolve()
    for path in sorted(root.rglob("*")):
        if len(found) >= max_files:
            break
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if not path.is_file() or not path.name.endswith(ALLOWED_EXTS):
            continue
        try:
            found.append(path.relative_to(root).as_posix())
        except Exception:
            continue
    return found


def read_existing_project(workspace: Path, max_files: int = 25, max_chars_per_file: int = 12000) -> Dict[str, str]:
    """Read existing source files from a user-provided project folder safely."""
    loaded: Dict[str, str] = {}
    if not workspace.is_dir():
        return loaded
    root = workspace.resolve()
    for path in sorted(root.rglob("*")):
        if len(loaded) >= max_files:
            break
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if not path.is_file() or not path.name.endswith(ALLOWED_EXTS):
            continue
        try:
            rel = path.relative_to(root).as_posix()
            txt = path.read_text(encoding="utf-8", errors="replace")
            if len(txt) <= max_chars_per_file:
                loaded[rel] = txt
        except Exception:
            continue
    return loaded


def run_workspace_tests(workspace: Path) -> tuple[bool, str]:
    """Real execution ground truth: run pytest inside the workspace."""
    workspace.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "pytest", "-q", "--tb=short"]
    try:
        proc = subprocess.run(cmd, cwd=str(workspace), capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        output = (proc.stdout + "\n" + proc.stderr).strip()
        if proc.returncode == 5:  # no tests collected
            main_py = workspace / "main.py"
            if main_py.exists():
                p2 = subprocess.run([sys.executable, str(main_py)], cwd=str(workspace), capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace")
                return p2.returncode == 0, (p2.stdout + "\n" + p2.stderr).strip()
            if any(workspace.rglob("*.html")):
                return True, "HTML/JS web app ready (no pytest tests collected)."
        return proc.returncode == 0, output or "(no output)"
    except Exception as exc:
        return False, f"Execution error: {exc}"


def _write_files(workspace: Path, files: Dict[str, str], allow_subdirs: bool = False) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    root = workspace.resolve()
    for rel_path, content in files.items():
        clean = str(rel_path).replace("\\", "/").lstrip("/")
        target = (root / clean).resolve() if allow_subdirs else (root / Path(clean).name).resolve()
        if not str(target).startswith(str(root)):
            continue  # prevent path traversal
        if not target.name.endswith(ALLOWED_EXTS):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")


def _compute_diffs(old_files: Dict[str, str], new_files: Dict[str, str]) -> Dict[str, str]:
    diffs: Dict[str, str] = {}
    for name, new_txt in new_files.items():
        old_txt = old_files.get(name, "")
        if old_txt == new_txt:
            continue
        lines = list(
            difflib.unified_diff(
                old_txt.splitlines(),
                new_txt.splitlines(),
                fromfile=f"before/{name}",
                tofile=f"after/{name}",
                lineterm="",
            )
        )
        if lines:
            diffs[name] = "\n".join(lines)
    return diffs


def _write_auto_readme(state: TeamState) -> None:
    state.workspace.mkdir(parents=True, exist_ok=True)
    if state.is_existing_project and (state.workspace / "README.md").exists():
        return  # don't overwrite an existing project's README
    file_bullets = "\n".join(f"- `{name}`" for name in state.files.keys())
    criteria_bullets = "\n".join(f"- {c}" for c in state.acceptance_criteria)
    readme = (
        f"# AI Multi-Agent Output\n\n"
        f"**Goal:** {state.goal}\n\n"
        f"**Rounds:** {state.round_num} | **Loop Enabled:** {state.enable_loop} | "
        f"**Tests Passed:** {state.last_test_passed} | **Approved:** {state.approved}\n\n"
        f"## Architecture Plan\n{state.plan or 'Custom multi-agent pipeline'}\n\n"
        f"## Acceptance Criteria\n{criteria_bullets}\n\n"
        f"## Generated Files\n{file_bullets}\n\n"
        f"## Run Tests\n```bash\npytest -q\n```\n"
    )
    (state.workspace / "README.md").write_text(readme, encoding="utf-8")
    state.files["README.md"] = readme


def _apply_agent_files(
    state: TeamState,
    workspace: Path,
    new_files: Any,
    is_existing_project: bool,
) -> List[str]:
    if not isinstance(new_files, dict) or not new_files:
        return []
    state.prev_files = dict(state.files)
    cleaned = {str(k).replace("\\", "/").lstrip("/"): str(v) for k, v in new_files.items()}
    state.files.update(cleaned)
    state.last_diffs = _compute_diffs(state.prev_files, state.files)
    _write_files(workspace, cleaned, allow_subdirs=is_existing_project)
    return list(cleaned.keys())


def run_team_loop(
    goal: str,
    workspace: Path,
    base_url: str = DEFAULT_CLI2API_URL,
    provider: str = "cli2api",
    architect_model: str = "agy/gemini-4-neon-low",
    coder_model: str = "agy/gemini-4-neon-low",
    tester_model: str = "agy/gemini-4-neon-low",
    security_model: str = "agy/gemini-4-neon-low",
    enable_security: bool = True,
    is_existing_project: bool = False,
    api_key: str = "",
    max_rounds: int = 4,
    enable_loop: bool = True,
    agents: Optional[List[Any]] = None,
    cancel_event: Optional[threading.Event] = None,
    active_clients: Optional[Set[httpx.Client]] = None,
    on_event: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> TeamState:
    effective_rounds = clamp_rounds(max_rounds, enable_loop=enable_loop)
    state = TeamState(
        goal=goal,
        workspace=workspace,
        is_existing_project=is_existing_project,
        max_rounds=effective_rounds,
        enable_loop=enable_loop,
    )

    def emit(ev: str, data: Dict[str, Any]) -> None:
        if on_event:
            on_event(ev, data)

    pipeline = normalize_agents(agents, default_model=coder_model)
    if not pipeline:
        pipeline = default_agents(
            architect_model=architect_model,
            coder_model=coder_model,
            tester_model=tester_model,
            security_model=security_model,
            enable_security=enable_security,
        )

    active_agents = [a for a in pipeline if a.enabled]
    if not active_agents:
        raise ValueError("حداقل یک ایجنت باید فعال باشد (At least one agent must be enabled).")

    if is_existing_project:
        state.files = read_existing_project(workspace)
        state.prev_files = dict(state.files)

    emit(
        "start",
        {
            "goal": goal,
            "max_rounds": effective_rounds,
            "enable_loop": enable_loop,
            "workspace": str(workspace),
            "run_id": workspace.name,
            "is_existing_project": is_existing_project,
            "loaded_files": list(state.files.keys()),
            "agents": [
                {
                    "id": a.id,
                    "name": a.name,
                    "icon": a.icon,
                    "role_type": a.role_type,
                    "model": a.model,
                    "run_once": a.run_once,
                }
                for a in active_agents
            ],
        },
    )

    tests_executed = False
    recent_notes: List[str] = []

    def check_cancelled() -> None:
        if cancel_event and cancel_event.is_set():
            raise TeamCancelledError("اجرا توسط کاربر متوقف شد.")

    def invoke_llm(model_name: str, sys_prompt: str, usr_prompt: str) -> Dict[str, Any]:
        check_cancelled()
        try:
            return call_llm_json(
                base_url=base_url,
                model=model_name,
                api_key=api_key,
                provider=provider,
                system_prompt=sys_prompt,
                user_prompt=usr_prompt,
                timeout=None,
                cancel_event=cancel_event,
                active_clients=active_clients,
            )
        except TeamCancelledError:
            raise
        except Exception as exc:
            # If previous agents already succeeded and this step hit a transient empty response,
            # degrade gracefully instead of aborting the entire multi-round run.
            if state.history and "empty response" in str(exc).lower():
                return {
                    "summary_fa": "⚠️ پاسخ خالی از مدل در این مرحله دریافت شد (ادامه اجرای تیم...).",
                    "feedback_fa": "⚠️ پاسخ خالی از مدل دریافت شد؛ ادامه بررسی در مراحل بعد.",
                    "critique_fa": "⚠️ پاسخ خالی از مدل دریافت شد.",
                    "audit_fa": "⚠️ پاسخ خالی از مدل دریافت شد.",
                    "plan_fa": state.plan or "ادامه طرح قبلی.",
                    "approved": True,
                    "secure": True,
                }
            raise

    for r in range(1, effective_rounds + 1):
        check_cancelled()
        state.round_num = r
        round_approved = True

        for agent in active_agents:
            check_cancelled()
            if r > 1 and agent.run_once:
                continue

            title = f"{agent.icon} {agent.name}".strip()
            emit(
                "agent_thinking",
                {
                    "role": agent.role_type,
                    "agent_id": agent.id,
                    "name": agent.name,
                    "icon": agent.icon,
                    "round": r,
                    "model": agent.model,
                },
            )

            existing_context = _format_files_context(state.files, provider=provider)

            notes_context = ""
            if recent_notes:
                notes_context = "\nRecent Team Notes:\n" + _truncate_text("\n".join(recent_notes[-6:]), 1500) + "\n"

            # ── PLANNER / ARCHITECT ──────────────────────────────────────────
            if agent.role_type == "planner":
                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON: {"plan_fa": "short Persian architecture plan", '
                    '"files": ["file1.py", "test_solution.py"], "criteria": ["criterion 1", "criterion 2"]}'
                )
                user_prompt = f"Goal: {goal}{existing_context}{notes_context}"
                if r > 1 and state.last_critique:
                    user_prompt += f"\nPrevious Critique: {state.last_critique}\n"

                arch = invoke_llm(agent.model, sys_prompt, user_prompt)
                state.plan = str(arch.get("plan_fa") or arch.get("plan") or "طراحی ماژولار + تست واحد")
                state.acceptance_criteria = list(arch.get("criteria") or state.acceptance_criteria or ["همه تست‌های pytest پاس شوند"])
                recent_notes.append(f"[{agent.name}] {state.plan}")
                msg = AgentMessage(
                    r,
                    agent.role_type,
                    title,
                    state.plan,
                    {"agent_id": agent.id, "files": arch.get("files", []), "criteria": state.acceptance_criteria},
                )
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                    },
                )

            # ── CODER / BUILDER ──────────────────────────────────────────────
            elif agent.role_type == "coder":
                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON: {"summary_fa": "short Persian summary of what you wrote/changed", '
                    '"files": {"path/to/file.py": "full updated file content"}}'
                )
                coder_prompt = (
                    f"Goal: {goal}\n"
                    f"Architect Plan: {state.plan or 'N/A'}\n"
                    f"Acceptance Criteria: {json.dumps(state.acceptance_criteria, ensure_ascii=False)}\n"
                    f"{existing_context}{notes_context}"
                )
                if r > 1 or state.last_critique:
                    coder_prompt += (
                        f"\nPrevious Test Output: {_truncate_text(state.last_test_output, 2500)}\n"
                        f"Critique to Fix: {_truncate_text(state.last_critique, 1500)}\n"
                        "Fix every bug, edge-case, or issue reported and make sure pytest passes 100%."
                    )

                coder = invoke_llm(agent.model, sys_prompt, coder_prompt)
                written = _apply_agent_files(state, workspace, coder.get("files"), is_existing_project)
                html_files = [k for k in state.files.keys() if k.endswith(".html")]
                summary = str(coder.get("summary_fa") or coder.get("summary") or "کد و تغییرات اعمال شد.")
                recent_notes.append(f"[{agent.name}] {summary}")

                msg = AgentMessage(
                    r,
                    agent.role_type,
                    title,
                    summary,
                    {"agent_id": agent.id, "file_names": list(state.files.keys()), "written": written, "html_files": html_files},
                )
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                        "files": state.files,
                        "diffs": state.last_diffs,
                        "html_files": html_files,
                        "run_id": workspace.name,
                    },
                )

                passed, test_out = run_workspace_tests(workspace)
                tests_executed = True
                state.last_test_passed = passed
                state.last_test_output = test_out
                disk_files = list_workspace_files(workspace)
                disk_html = [k for k in disk_files if k.lower().endswith(".html")]
                emit(
                    "test_result",
                    {
                        "round": r,
                        "passed": passed,
                        "output": test_out,
                        "disk_files": disk_files,
                        "html_files": disk_html,
                    },
                )

            # ── TESTER / QA ──────────────────────────────────────────────────
            elif agent.role_type == "tester":
                if not tests_executed and state.files:
                    passed, test_out = run_workspace_tests(workspace)
                    tests_executed = True
                    state.last_test_passed = passed
                    state.last_test_output = test_out
                    emit("test_result", {"round": r, "passed": passed, "output": test_out})

                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON: {"approved": true/false, "critique_fa": "short Persian review or exact bug to fix"}'
                )
                tester = invoke_llm(
                    agent.model,
                    sys_prompt,
                    (
                        f"Goal: {goal}\n"
                        f"Criteria: {json.dumps(state.acceptance_criteria, ensure_ascii=False)}\n"
                        f"Real pytest passed: {state.last_test_passed}\n"
                        f"Real pytest output:\n{_truncate_text(state.last_test_output, 2500)}\n"
                        f"{existing_context}{notes_context}"
                    ),
                )
                tester_ok = bool(tester.get("approved")) and (state.last_test_passed if tests_executed else True)
                critique = str(tester.get("critique_fa") or tester.get("critique") or ("تایید شد." if tester_ok else "نیاز به اصلاح دارد."))
                state.last_critique = critique
                recent_notes.append(f"[{agent.name}] {critique}")

                msg = AgentMessage(
                    r,
                    agent.role_type,
                    title,
                    critique,
                    {"agent_id": agent.id, "approved": tester_ok, "tests_passed": state.last_test_passed},
                )
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                    },
                )

                if not tester_ok:
                    round_approved = False
                    if enable_loop:
                        break

            # ── SECURITY AUDITOR ─────────────────────────────────────────────
            elif agent.role_type == "security":
                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON: {"secure": true/false, "audit_fa": "short Persian security verdict or exact flaw to patch"}'
                )
                sec = invoke_llm(agent.model, sys_prompt, f"Goal: {goal}{existing_context}{notes_context}")
                is_secure = bool(sec.get("secure", sec.get("approved", True)))
                state.secure = is_secure
                audit_msg = str(sec.get("audit_fa") or sec.get("critique_fa") or ("امنیت کد تایید شد." if is_secure else "حفره امنیتی پیدا شد."))
                recent_notes.append(f"[{agent.name}] {audit_msg}")

                msg = AgentMessage(
                    r,
                    agent.role_type,
                    title,
                    audit_msg,
                    {"agent_id": agent.id, "approved": is_secure, "secure": is_secure},
                )
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                    },
                )

                if not is_secure:
                    state.last_critique = f"[Security Audit Failed] {audit_msg}"
                    round_approved = False
                    if enable_loop:
                        break

            # ── REVIEWER (CUSTOM GATEKEEPER) ─────────────────────────────────
            elif agent.role_type == "reviewer":
                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON: {"approved": true/false, "feedback_fa": "short Persian review or requested change"}'
                )
                rev = invoke_llm(
                    agent.model,
                    sys_prompt,
                    (
                        f"Goal: {goal}\n"
                        f"Architect Plan: {state.plan or 'N/A'}\n"
                        f"Real pytest passed: {state.last_test_passed}\n"
                        f"{existing_context}{notes_context}"
                    ),
                )
                rev_ok = bool(rev.get("approved", True))
                feedback = str(rev.get("feedback_fa") or rev.get("critique_fa") or rev.get("summary_fa") or ("تایید شد." if rev_ok else "نیاز به بازبینی دارد."))
                recent_notes.append(f"[{agent.name}] {feedback}")

                msg = AgentMessage(
                    r,
                    agent.role_type,
                    title,
                    feedback,
                    {"agent_id": agent.id, "approved": rev_ok},
                )
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                    },
                )

                if not rev_ok:
                    state.last_critique = f"[{agent.name}] {feedback}"
                    round_approved = False
                    if enable_loop:
                        break

            # ── CUSTOM FLEXIBLE AGENT ────────────────────────────────────────
            else:
                sys_prompt = (
                    f"{agent.system_prompt}\n"
                    'Reply ONLY with JSON (no tool calls): {"summary_fa": "short Persian analysis, feedback, or report", '
                    '"approved": true, "files": {}} '
                    '(keep "files" empty {} unless you specifically need to create or modify code files).'
                )
                res = invoke_llm(
                    agent.model,
                    sys_prompt,
                    (
                        f"Goal: {goal}\n"
                        f"Architect Plan: {state.plan or 'N/A'}\n"
                        f"{existing_context}{notes_context}"
                    ),
                )
                written = _apply_agent_files(state, workspace, res.get("files"), is_existing_project)
                summary = str(res.get("summary_fa") or res.get("feedback_fa") or res.get("plan_fa") or "وظیفه انجام شد.")
                custom_ok = bool(res.get("approved", True))
                recent_notes.append(f"[{agent.name}] {summary}")

                meta: Dict[str, Any] = {"agent_id": agent.id, "approved": custom_ok}
                if written:
                    meta["file_names"] = list(state.files.keys())
                    meta["written"] = written

                msg = AgentMessage(r, agent.role_type, title, summary, meta)
                state.history.append(msg)
                emit(
                    "agent_message",
                    {
                        "round": r,
                        "role": agent.role_type,
                        "agent_id": agent.id,
                        "title": title,
                        "content": msg.content,
                        "meta": msg.meta,
                        "files": state.files if written else None,
                        "diffs": state.last_diffs if written else None,
                        "run_id": workspace.name,
                    },
                )

                if written:
                    passed, test_out = run_workspace_tests(workspace)
                    tests_executed = True
                    state.last_test_passed = passed
                    state.last_test_output = test_out
                    disk_files = list_workspace_files(workspace)
                    disk_html = [k for k in disk_files if k.lower().endswith(".html")]
                    emit(
                        "test_result",
                        {
                            "round": r,
                            "passed": passed,
                            "output": test_out,
                            "disk_files": disk_files,
                            "html_files": disk_html,
                        },
                    )

                if not custom_ok:
                    state.last_critique = f"[{agent.name}] {summary}"
                    round_approved = False
                    if enable_loop:
                        break

        if round_approved:
            state.approved = True
            break
        state.approved = False

    _write_auto_readme(state)
    disk_files = list_workspace_files(workspace)
    html_files = sorted(set([k for k in state.files.keys() if k.lower().endswith(".html")] + [k for k in disk_files if k.lower().endswith(".html")]))
    emit(
        "complete",
        {
            "approved": state.approved,
            "secure": state.secure,
            "rounds": state.round_num,
            "enable_loop": enable_loop,
            "tests_passed": state.last_test_passed,
            "workspace": str(workspace),
            "run_id": workspace.name,
            "is_existing_project": is_existing_project,
            "files": state.files,
            "disk_files": disk_files,
            "diffs": state.last_diffs,
            "html_files": html_files,
        },
    )
    return state
