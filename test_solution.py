"""Pytest suite verifying Cursor-style UI, Light/Dark theme, safe code runner, file APIs, and run.bat."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

import server

client = TestClient(server.app)


def test_index_has_cursor_layout_and_theme_support() -> None:
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    # Cursor IDE multi-pane components
    assert "explorer-pane" in html
    assert "codeEditor" in html
    assert "previewFrame" in html
    assert "terminalPane" in html
    assert "chat-pane" in html
    # Light / Dark theme variables and localStorage persistence
    assert '[data-theme="light"]' in html
    assert "cursor_studio_theme" in html
    assert "localStorage" in html
    # Run code button wired to /api/code/run
    assert "/api/code/run" in html
    assert "runCodeBtn" in html


def test_inspect_project_endpoint(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    res = client.get("/api/project/inspect", params={"path": str(tmp_path)})
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "hello.py" in data["files"]

    empty_res = client.get("/api/project/inspect", params={"path": ""})
    assert empty_res.status_code == 200
    assert empty_res.json()["ok"] is False


def test_code_run_inline_python() -> None:
    res = client.post(
        "/api/code/run",
        json={"code": "print('hello_cursor_ide')", "language": "python", "timeout": 10},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["exit_code"] == 0
    assert data["timed_out"] is False
    assert "hello_cursor_ide" in data["stdout"]


def test_code_run_project_file_stdout_and_stderr(tmp_path: Path) -> None:
    script = tmp_path / "demo.py"
    script.write_text(
        "import sys\nprint('OUT_LINE')\nprint('ERR_LINE', file=sys.stderr)\n",
        encoding="utf-8",
    )
    res = client.post(
        "/api/code/run",
        json={"project_dir": str(tmp_path), "file_path": "demo.py", "timeout": 10},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "OUT_LINE" in data["stdout"]
    assert "ERR_LINE" in data["stderr"]


def test_code_run_timeout_enforced() -> None:
    res = client.post(
        "/api/code/run",
        json={"code": "import time; time.sleep(5)", "language": "python", "timeout": 1},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is False
    assert data["timed_out"] is True
    assert "timed out" in data["stderr"].lower()


def test_code_run_blocks_path_traversal(tmp_path: Path) -> None:
    res = client.post(
        "/api/code/run",
        json={"project_dir": str(tmp_path), "file_path": "../outside.py", "timeout": 5},
    )
    assert res.status_code == 403


def test_file_save_read_preview_and_zip(tmp_path: Path) -> None:
    run_id = "testrun01"
    server.RUN_WORKSPACES[run_id] = tmp_path
    try:
        save_res = client.post(
            "/api/file/save",
            json={
                "run_id": run_id,
                "file_path": "index.html",
                "content": "<h1>Preview OK</h1>",
            },
        )
        assert save_res.status_code == 200
        assert save_res.json()["ok"] is True

        read_res = client.get("/api/file/content", params={"run_id": run_id, "file_path": "index.html"})
        assert read_res.status_code == 200
        assert "Preview OK" in read_res.json()["content"]

        prev_res = client.get(f"/preview/{run_id}/index.html")
        assert prev_res.status_code == 200
        assert "Preview OK" in prev_res.text

        zip_res = client.get(f"/api/download/{run_id}")
        assert zip_res.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
            assert "index.html" in zf.namelist()
    finally:
        server.RUN_WORKSPACES.pop(run_id, None)


def test_run_bat_exists_and_starts_services() -> None:
    bat_path = Path(__file__).resolve().parent / "run.bat"
    assert bat_path.exists()
    content = bat_path.read_text(encoding="utf-8")
    assert "cli2api" in content
    assert "8787" in content
    assert ':8787 " | findstr "LISTENING"' in content
    assert "uvicorn server:app --host 127.0.0.1 --port 8020" in content
    assert "http://localhost:8020" in content
    assert "--host 0.0.0.0" not in content
    assert "0.0.0.0" not in content
    assert "8010" not in content


def test_start_all_bat_uses_new_port_and_localhost_binding() -> None:
    bat_path = Path(__file__).resolve().parent / "start_all.bat"
    assert bat_path.exists()
    content = bat_path.read_text(encoding="utf-8")
    assert "cli2api" in content
    assert "github.com/alipyth/CLI_to_API" in content
    assert "8787" in content
    assert ':8787 " | findstr "LISTENING"' in content
    assert "uvicorn server:app --host 127.0.0.1 --port 8020" in content
    assert "http://localhost:8020" in content
    assert "/guide" not in content
    assert "--host 0.0.0.0" not in content
    assert "0.0.0.0" not in content
    assert "8010" not in content


def test_video_guide_and_thumbnail_removed() -> None:
    root = Path(__file__).resolve().parent
    assert not (root / "video_script_and_guide.html").exists()
    assert not (root / "static" / "thumbnail.jpg").exists()
    res = client.get("/guide")
    assert res.status_code == 404
    index_html = client.get("/").text
    assert 'href="/guide"' not in index_html


def test_role_presets_and_dynamic_agent_ui_controls() -> None:
    res = client.get("/api/roles/presets")
    assert res.status_code == 200
    data = res.json()
    assert data["max_rounds_limit"] == 50
    assert len(data["presets"]) >= 5

    html = client.get("/").text
    assert "addAgentBtn" in html
    assert "agentModal" in html
    assert "enableLoopChk" in html
    assert "maxRoundsInput" in html
    assert 'max="50"' in html


def test_dynamic_agent_order_and_loop_controls(monkeypatch, tmp_path: Path) -> None:
    import core

    call_log = []

    def fake_llm_json(
        base_url,
        model,
        system_prompt,
        user_prompt,
        api_key="",
        provider="cli2api",
        timeout=None,
        cancel_event=None,
        active_clients=None,
    ):
        call_log.append(system_prompt)
        if "CUSTOM_PLANNER" in system_prompt:
            return {"plan_fa": "پلن تست", "files": ["demo.py"], "criteria": ["ok"]}
        if "CUSTOM_REVIEWER" in system_prompt:
            return {"approved": False, "feedback_fa": "نیاز به اصلاح"}
        return {"summary_fa": "انجام شد", "approved": True}

    monkeypatch.setattr(core, "call_llm_json", fake_llm_json)

    custom_agents = [
        {"id": "a1", "name": "برنامه‌ریز سفارشی", "icon": "🧭", "role_type": "planner", "model": "m1", "system_prompt": "CUSTOM_PLANNER", "enabled": True, "run_once": False},
        {"id": "a2", "name": "بازبین سفارشی", "icon": "🔍", "role_type": "reviewer", "model": "m2", "system_prompt": "CUSTOM_REVIEWER", "enabled": True, "run_once": False},
    ]

    # 1. Loop disabled -> runs exactly 1 round even when reviewer disapproves
    call_log.clear()
    st_no_loop = core.run_team_loop(
        goal="test no loop",
        workspace=tmp_path / "no_loop",
        max_rounds=10,
        enable_loop=False,
        agents=custom_agents,
    )
    assert st_no_loop.round_num == 1
    assert st_no_loop.enable_loop is False
    assert st_no_loop.approved is False
    assert len(call_log) == 2
    assert "CUSTOM_PLANNER" in call_log[0]
    assert "CUSTOM_REVIEWER" in call_log[1]

    # 2. Loop enabled with max_rounds up to 50 (clamping >50 to 50)
    assert core.clamp_rounds(50, enable_loop=True) == 50
    assert core.clamp_rounds(99, enable_loop=True) == 50
    assert core.clamp_rounds(25, enable_loop=False) == 1

    # 3. Reordered agents run in the exact new order
    call_log.clear()
    reordered = [custom_agents[1], custom_agents[0]]
    st_reordered = core.run_team_loop(
        goal="test reordered",
        workspace=tmp_path / "reordered",
        max_rounds=2,
        enable_loop=False,
        agents=reordered,
    )
    assert st_reordered.round_num == 1
    assert "CUSTOM_REVIEWER" in call_log[0]
    assert "CUSTOM_PLANNER" in call_log[1]


def test_no_llm_timeout_and_stop_endpoint(tmp_path: Path) -> None:
    import inspect
    import threading
    import pytest
    import core

    # 1. call_llm_json must have timeout=None (no timeout)
    sig = inspect.signature(core.call_llm_json)
    assert sig.parameters["timeout"].default is None

    # 2. run_team_loop stops immediately when cancel_event is already set
    ev = threading.Event()
    ev.set()
    with pytest.raises(core.TeamCancelledError):
        core.run_team_loop(goal="stop test", workspace=tmp_path / "cancel_ws", cancel_event=ev)

    # 3. Stop endpoint works and UI contains stopTeamBtn
    res = client.post("/api/run/nonexistent123/stop")
    assert res.status_code == 200
    assert res.json()["ok"] is True

    html = client.get("/").text
    assert "stopTeamBtn" in html
    assert "/stop" in html


def test_cli2api_prompt_budget_prevents_winerror_206() -> None:
    import core

    huge_files = {f"file_{i}.html": ("<div>" + ("x" * 20000) + "</div>") for i in range(5)}
    ctx = core._format_files_context(huge_files, provider="cli2api")
    assert len(ctx) < 12000
    assert "truncated" in ctx or "omitted" in ctx


def test_mid_run_empty_response_degrades_gracefully(monkeypatch, tmp_path: Path) -> None:
    import core

    calls = {"n": 0}

    def fake_llm_json(base_url, model, system_prompt, user_prompt, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"plan_fa": "طرح اولیه", "files": [], "criteria": ["ok"]}
        raise RuntimeError("Provider (cli2api) returned empty response")

    monkeypatch.setattr(core, "call_llm_json", fake_llm_json)
    agents = [
        {"id": "a1", "name": "معمار", "icon": "🏗️", "role_type": "planner", "model": "m1", "system_prompt": "plan", "enabled": True, "run_once": True},
        {"id": "a2", "name": "ایجنت سفارشی", "icon": "🤖", "role_type": "custom", "model": "m2", "system_prompt": "custom", "enabled": True, "run_once": False},
    ]
    st = core.run_team_loop(goal="test resilience", workspace=tmp_path / "res_ws", max_rounds=2, enable_loop=False, agents=agents)
    assert len(st.history) == 2
    assert "پاسخ خالی" in st.history[1].content


def test_large_files_and_html_listed_in_run_files(tmp_path: Path) -> None:
    run_id = "largefiles01"
    server.RUN_WORKSPACES[run_id] = tmp_path
    try:
        (tmp_path / "big_engine.py").write_text("# " + ("a" * 30000), encoding="utf-8")
        (tmp_path / "index.html").write_text("<html><body>" + ("<p>hi</p>" * 3000) + "</body></html>", encoding="utf-8")
        res = client.get(f"/api/runs/{run_id}/files")
        assert res.status_code == 200
        data = res.json()
        assert "big_engine.py" in data["files"]
        assert "index.html" in data["files"]
        assert "index.html" in data["html_files"]

        html = client.get("/").text
        assert "syncLiveFiles" in html
        assert "getBestHtmlFile" in html
        assert "missionStatusPill" in html
        assert "liveActivityPanel" in html
        assert "pipelineStepper" in html
        assert "showThinkingBubble" in html
    finally:
        server.RUN_WORKSPACES.pop(run_id, None)
