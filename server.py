"""FastAPI server for the 4-Agent AI Team (Multi-Provider + Existing Project Folder + Preview + ZIP + Safe Code Runner)."""

from __future__ import annotations

import asyncio
import inspect
import io
import json
import queue
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core import (
    DEFAULT_CLI2API_URL,
    IGNORE_DIRS,
    MAX_ROUNDS_LIMIT,
    ROLE_PRESETS,
    TeamCancelledError,
    clamp_rounds,
    list_agy_models,
    list_workspace_files,
    read_existing_project,
    run_team_loop,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
WORKSPACE_ROOT = BASE_DIR / "workspace_out"
SCRATCH_DIR = WORKSPACE_ROOT / "_scratch"
STATIC_DIR.mkdir(exist_ok=True)
WORKSPACE_ROOT.mkdir(exist_ok=True)
SCRATCH_DIR.mkdir(exist_ok=True)

MAX_OUTPUT_CHARS = 50_000

app = FastAPI(title="AI Dev Team (Multi-Provider + Multi-Agent)")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Maps run_id -> resolved workspace Path (supports both new runs and existing project folders)
RUN_WORKSPACES: Dict[str, Path] = {}
# Maps run_id -> active run control dict {"cancel_event": Event, "clients": set[httpx.Client]}
RUN_CONTROLS: Dict[str, Dict[str, Any]] = {}


def _cancel_run(run_id: str) -> bool:
    ctrl = RUN_CONTROLS.get(run_id)
    if not ctrl:
        return False
    cancel_ev: threading.Event = ctrl["cancel_event"]
    cancel_ev.set()
    clients: Set[httpx.Client] = ctrl["clients"]
    for c in list(clients):
        try:
            c.close()
        except Exception:
            pass
    return True


class AgentConfig(BaseModel):
    id: str
    name: str
    icon: str = "🤖"
    role_type: str = "custom"  # "planner" | "coder" | "tester" | "security" | "reviewer" | "custom"
    model: str = "agy/gemini-4-neon-low"
    system_prompt: str = ""
    enabled: bool = True
    run_once: bool = False


class RunRequest(BaseModel):
    goal: str
    provider: str = "cli2api"  # "cli2api" | "ollama" | "llamacpp" | "openai"
    cli2api_url: str = DEFAULT_CLI2API_URL
    architect_model: str = "agy/gemini-4-neon-low"
    coder_model: str = "agy/gemini-4-neon-low"
    tester_model: str = "agy/gemini-4-neon-low"
    security_model: str = "agy/gemini-4-neon-low"
    enable_security: bool = True
    project_dir: str = ""
    api_key: str = ""
    max_rounds: int = 4
    enable_loop: bool = True
    agents: Optional[List[AgentConfig]] = None


class CodeRunRequest(BaseModel):
    run_id: str = ""
    project_dir: str = ""
    file_path: str = ""
    code: str = ""
    language: str = "auto"  # "auto" | "python" | "pytest" | "node"
    timeout: int = 15


class FileSaveRequest(BaseModel):
    run_id: str = ""
    project_dir: str = ""
    file_path: str
    content: str


def _clean_dir_input(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


def _safe_resolve(base: Path, rel_path: str) -> Path:
    base_resolved = base.resolve()
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    if not clean_rel:
        raise HTTPException(status_code=400, detail="مسیر فایل خالی است")
    target = (base_resolved / clean_rel).resolve()
    try:
        target.relative_to(base_resolved)
    except ValueError:
        raise HTTPException(status_code=403, detail="دسترسی خارج از فضای کاری مجاز نیست")
    return target


def _resolve_workspace(run_id: str = "", project_dir: str = "", allow_scratch: bool = False) -> Path:
    if run_id:
        if run_id in RUN_WORKSPACES:
            ws = RUN_WORKSPACES[run_id].resolve()
            if ws.exists() and ws.is_dir():
                return ws
        candidate = (WORKSPACE_ROOT / run_id).resolve()
        try:
            candidate.relative_to(WORKSPACE_ROOT.resolve())
        except ValueError:
            raise HTTPException(status_code=403, detail="شناسه فضای کاری نامعتبر است")
        if candidate.exists() and candidate.is_dir():
            RUN_WORKSPACES[run_id] = candidate
            return candidate
        raise HTTPException(status_code=404, detail="فضای کاری اجرا پیدا نشد")

    clean_dir = _clean_dir_input(project_dir)
    if clean_dir:
        p = Path(clean_dir)
        if not p.exists() or not p.is_dir():
            raise HTTPException(status_code=404, detail="پوشه پروژه پیدا نشد")
        return p.resolve()

    if allow_scratch:
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        return SCRATCH_DIR.resolve()

    raise HTTPException(status_code=400, detail="فضای کاری یا پوشه پروژه مشخص نشده است")


def _truncate_output(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + "\n... [output truncated] ..."


def _invoke_team_loop(
    req: RunRequest,
    workspace: Path,
    on_event: Any,
    cancel_event: Optional[threading.Event] = None,
    active_clients: Optional[Set[httpx.Client]] = None,
) -> Any:
    sig = inspect.signature(run_team_loop)
    params = sig.parameters
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

    agents_payload = [a.model_dump() for a in req.agents] if req.agents else None
    effective_rounds = clamp_rounds(req.max_rounds, enable_loop=req.enable_loop)
    is_existing = bool(_clean_dir_input(req.project_dir))

    candidates: Dict[str, Any] = {
        "goal": req.goal,
        "workspace": workspace,
        "provider": req.provider,
        "cli2api_url": req.cli2api_url,
        "base_url": req.cli2api_url,
        "architect_model": req.architect_model,
        "coder_model": req.coder_model,
        "tester_model": req.tester_model,
        "security_model": req.security_model,
        "enable_security": req.enable_security,
        "api_key": req.api_key,
        "max_rounds": effective_rounds,
        "enable_loop": req.enable_loop,
        "agents": agents_payload,
        "cancel_event": cancel_event,
        "active_clients": active_clients,
        "on_event": on_event,
        "emit": on_event,
        "is_existing_project": is_existing,
        "existing_project": is_existing,
    }

    if has_var_kw:
        kwargs = {
            k: v
            for k, v in candidates.items()
            if k not in ("base_url", "emit") or k in params
        }
    else:
        kwargs = {k: v for k, v in candidates.items() if k in params}

    return run_team_loop(**kwargs)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/roles/presets")
async def get_role_presets() -> Dict[str, Any]:
    return {"presets": ROLE_PRESETS, "max_rounds_limit": MAX_ROUNDS_LIMIT}


@app.get("/api/project/inspect")
async def inspect_project(path: str = "") -> Dict[str, Any]:
    clean = _clean_dir_input(path)
    if not clean:
        return {"ok": False, "error": "مسیر خالی است", "files": []}
    p = Path(clean)
    if not p.exists() or not p.is_dir():
        return {"ok": False, "error": "پوشه پیدا نشد", "files": []}
    files = list_workspace_files(p)
    return {"ok": True, "path": str(p.resolve()), "count": len(files), "files": files}


@app.get("/api/provider/status")
async def provider_status(
    provider: str = "cli2api",
    url: str = DEFAULT_CLI2API_URL,
    api_key: str = "",
) -> Dict[str, Any]:
    clean_url = url.rstrip("/")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    models: List[str] = []
    agy_models: List[Dict[str, str]] = []

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            if provider == "cli2api":
                h = await client.get(f"{clean_url}/health")
                m = await client.get(f"{clean_url}/v1/models", headers=headers)
                if m.status_code == 200:
                    models = [x.get("id") for x in m.json().get("data", []) if x.get("id")]
                agy_models = list_agy_models()
                return {
                    "connected": h.status_code == 200,
                    "provider": provider,
                    "url": clean_url,
                    "models": models,
                    "agy_models": agy_models,
                }

            if provider == "ollama":
                base_root = clean_url[:-3] if clean_url.endswith("/v1") else clean_url
                r = await client.get(f"{base_root}/api/tags")
                if r.status_code == 200:
                    models = [x.get("name") for x in r.json().get("models", []) if x.get("name")]
                    return {"connected": True, "provider": provider, "url": clean_url, "models": models, "agy_models": []}
                r2 = await client.get(f"{base_root}/v1/models")
                if r2.status_code == 200:
                    models = [x.get("id") for x in r2.json().get("data", []) if x.get("id")]
                    return {"connected": True, "provider": provider, "url": clean_url, "models": models, "agy_models": []}
                return {"connected": False, "provider": provider, "url": clean_url, "models": [], "agy_models": [], "error": f"HTTP {r.status_code}"}

            if provider == "llamacpp":
                base_root = clean_url[:-3] if clean_url.endswith("/v1") else clean_url
                m = await client.get(f"{base_root}/v1/models", headers=headers)
                if m.status_code == 200:
                    models = [x.get("id") for x in m.json().get("data", []) if x.get("id")]
                    return {"connected": True, "provider": provider, "url": clean_url, "models": models or ["local-model"], "agy_models": []}
                h = await client.get(f"{base_root}/health")
                return {"connected": h.status_code == 200, "provider": provider, "url": clean_url, "models": ["local-model"], "agy_models": []}

            # OpenAI / Dedicated OpenAI-compatible endpoint
            models_url = f"{clean_url}/models" if clean_url.endswith("/v1") else f"{clean_url}/v1/models"
            m = await client.get(models_url, headers=headers)
            if m.status_code == 200:
                models = [x.get("id") for x in m.json().get("data", []) if x.get("id")]
                return {"connected": True, "provider": provider, "url": clean_url, "models": models, "agy_models": []}
            return {
                "connected": False,
                "provider": provider,
                "url": clean_url,
                "models": [],
                "agy_models": [],
                "error": f"HTTP {m.status_code}",
            }
    except Exception as exc:
        return {
            "connected": False,
            "provider": provider,
            "url": clean_url,
            "models": [],
            "agy_models": agy_models,
            "error": str(exc),
        }


@app.post("/api/run")
async def run_agents(req: RunRequest) -> StreamingResponse:
    if not req.goal.strip():
        raise HTTPException(status_code=400, detail="لطفاً هدف پروژه را وارد کنید")

    run_id = uuid.uuid4().hex[:10]
    clean_project = _clean_dir_input(req.project_dir)
    if clean_project:
        p = Path(clean_project)
        if not p.exists() or not p.is_dir():
            raise HTTPException(status_code=400, detail="پوشه پروژه پیدا نشد")
        workspace = p.resolve()
    else:
        workspace = (WORKSPACE_ROOT / f"run_{run_id}").resolve()
        workspace.mkdir(parents=True, exist_ok=True)

    RUN_WORKSPACES[run_id] = workspace
    ev_queue: queue.Queue[Optional[Dict[str, Any]]] = queue.Queue()
    cancel_event = threading.Event()
    active_clients: Set[httpx.Client] = set()
    RUN_CONTROLS[run_id] = {"cancel_event": cancel_event, "clients": active_clients}

    def on_event(ev: str, data: Dict[str, Any]) -> None:
        payload = dict(data) if isinstance(data, dict) else {"value": data}
        payload.setdefault("run_id", run_id)
        ev_queue.put({"event": ev, "data": payload})

    def worker() -> None:
        try:
            _invoke_team_loop(
                req,
                workspace,
                on_event,
                cancel_event=cancel_event,
                active_clients=active_clients,
            )
        except TeamCancelledError as exc:
            ev_queue.put({"event": "stopped", "data": {"message": str(exc), "run_id": run_id}})
        except Exception as exc:
            if cancel_event.is_set():
                ev_queue.put({"event": "stopped", "data": {"message": "اجرا توسط کاربر متوقف شد.", "run_id": run_id}})
            else:
                ev_queue.put({"event": "error", "data": {"message": str(exc), "run_id": run_id}})
        finally:
            RUN_CONTROLS.pop(run_id, None)
            ev_queue.put(None)

    threading.Thread(target=worker, daemon=True).start()

    async def event_stream():
        init_payload = {"event": "session", "data": {"run_id": run_id, "workspace": str(workspace)}}
        yield f"data: {json.dumps(init_payload, ensure_ascii=False)}\n\n"
        try:
            while True:
                try:
                    item = await asyncio.to_thread(ev_queue.get, True, 0.4)
                except queue.Empty:
                    yield ": keep-alive\n\n"
                    continue
                if item is None:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        except asyncio.CancelledError:
            _cancel_run(run_id)
            raise

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/run/{run_id}/stop")
async def stop_run(run_id: str) -> Dict[str, Any]:
    stopped = _cancel_run(run_id)
    return {"ok": True, "run_id": run_id, "stopped": stopped}


@app.get("/api/runs/{run_id}/files")
async def list_run_files(run_id: str) -> Dict[str, Any]:
    ws = _resolve_workspace(run_id=run_id)
    files = list_workspace_files(ws)
    html_files = [f for f in files if f.lower().endswith(".html")]
    return {"ok": True, "run_id": run_id, "workspace": str(ws), "files": files, "html_files": html_files}


@app.get("/api/file/content")
async def get_file_content(file_path: str, run_id: str = "", project_dir: str = "") -> Dict[str, Any]:
    ws = _resolve_workspace(run_id=run_id, project_dir=project_dir)
    target = _safe_resolve(ws, file_path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="فایل پیدا نشد")
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"خطا در خواندن فایل: {exc}")
    rel = target.relative_to(ws).as_posix()
    return {"ok": True, "file_path": rel, "content": content, "size": target.stat().st_size}


@app.post("/api/file/save")
async def save_file_content(req: FileSaveRequest) -> Dict[str, Any]:
    ws = _resolve_workspace(run_id=req.run_id, project_dir=req.project_dir, allow_scratch=True)
    target = _safe_resolve(ws, req.file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(req.content, encoding="utf-8")
    rel = target.relative_to(ws).as_posix()
    return {"ok": True, "file_path": rel, "size": target.stat().st_size}


@app.post("/api/code/run")
async def run_code_endpoint(req: CodeRunRequest) -> Dict[str, Any]:
    timeout = max(1, min(int(req.timeout or 15), 60))
    ws = _resolve_workspace(run_id=req.run_id, project_dir=req.project_dir, allow_scratch=True)

    cmd: List[str]
    display_cmd: str

    if req.file_path.strip():
        target = _safe_resolve(ws, req.file_path)
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="فایل مورد نظر برای اجرا پیدا نشد")
        ext = target.suffix.lower()
        lang = (req.language or "auto").lower()

        if lang == "pytest" or (lang == "auto" and target.name.startswith("test_") and ext == ".py"):
            cmd = [sys.executable, "-m", "pytest", "-q", str(target)]
            display_cmd = f"pytest -q {target.relative_to(ws).as_posix()}"
        elif lang == "python" or (lang == "auto" and ext == ".py"):
            cmd = [sys.executable, str(target)]
            display_cmd = f"python {target.relative_to(ws).as_posix()}"
        elif lang == "node" or (lang == "auto" and ext in (".js", ".mjs", ".cjs")):
            cmd = ["node", str(target)]
            display_cmd = f"node {target.relative_to(ws).as_posix()}"
        else:
            raise HTTPException(
                status_code=400,
                detail=f"اجرای مستقیم فایل با پسوند {ext or '(بدون پسوند)'} پشتیبانی نمی‌شود (پشتیبانی: .py, .js, pytest)",
            )
    elif req.code.strip():
        lang = (req.language or "python").lower()
        if lang in ("auto", "python"):
            cmd = [sys.executable, "-c", req.code]
            display_cmd = "python -c <inline>"
        elif lang == "node":
            cmd = ["node", "-e", req.code]
            display_cmd = "node -e <inline>"
        else:
            raise HTTPException(status_code=400, detail=f"زبان '{lang}' برای اجرای مستقیم پشتیبانی نمی‌شود")
    else:
        raise HTTPException(status_code=400, detail="فایل یا کدی برای اجرا ارسال نشده است")

    started = time.perf_counter()

    def _exec() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            cmd,
            cwd=str(ws),
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )

    try:
        proc = await asyncio.to_thread(_exec)
        duration_ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": _truncate_output(proc.stdout or ""),
            "stderr": _truncate_output(proc.stderr or ""),
            "timed_out": False,
            "duration_ms": duration_ms,
            "command": display_cmd,
        }
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        timeout_msg = f"Execution timed out after {timeout}s"
        combined_err = f"{err}\n{timeout_msg}".strip() if err else timeout_msg
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": _truncate_output(out),
            "stderr": _truncate_output(combined_err),
            "timed_out": True,
            "duration_ms": duration_ms,
            "command": display_cmd,
        }
    except FileNotFoundError as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"مفسر مورد نیاز نصب نیست: {exc}",
            "timed_out": False,
            "duration_ms": duration_ms,
            "command": display_cmd,
        }


@app.get("/preview/{run_id}/{file_path:path}")
async def preview_file(run_id: str, file_path: str) -> FileResponse:
    ws = _resolve_workspace(run_id=run_id)
    target = _safe_resolve(ws, file_path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="فایل پیش‌نمایش پیدا نشد")
    return FileResponse(str(target), headers={"Cache-Control": "no-store"})


@app.get("/api/download/{run_id}")
@app.get("/api/runs/{run_id}/zip")
async def download_zip(run_id: str) -> Response:
    ws = _resolve_workspace(run_id=run_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in ws.rglob("*"):
            if item.is_dir():
                continue
            if any(part in IGNORE_DIRS for part in item.relative_to(ws).parts):
                continue
            zf.write(item, item.relative_to(ws).as_posix())
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="project_{run_id}.zip"'},
    )
