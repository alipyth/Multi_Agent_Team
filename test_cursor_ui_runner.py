"""Verification tests for Cursor-style UI, Light/Dark theme, safe code runner, and run.bat."""

from __future__ import annotations

import inspect
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import server

BASE_DIR = Path(__file__).resolve().parent
client = TestClient(server.app)


def _find_code_run_route() -> str:
    for route in server.app.routes:
        if isinstance(route, APIRoute) and "POST" in route.methods:
            sig = inspect.signature(route.endpoint)
            for param in sig.parameters.values():
                if param.annotation is server.CodeRunRequest or "CodeRunRequest" in str(param.annotation):
                    return route.path
    for route in server.app.routes:
        if isinstance(route, APIRoute) and "POST" in route.methods:
            lowered = route.path.lower()
            if any(token in lowered for token in ("run-code", "run_code", "execute", "code")):
                return route.path
    raise AssertionError("Code runner POST endpoint was not found in server.app")


def test_index_route_and_cursor_ui_features():
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text

    # Theme toggle and CSS variables with localStorage persistence
    assert '[data-theme="light"]' in html or "[data-theme='light']" in html
    assert "localStorage" in html
    assert "data-theme" in html

    # Cursor-style multi-panel layout, Run button, and terminal/output panel
    lowered = html.lower()
    assert "titlebar" in lowered or "sidebar" in lowered
    assert "terminal" in lowered or "ترمینال" in html
    assert "run" in lowered or "اجرا" in html


def test_code_runner_stdout():
    route_path = _find_code_run_route()
    resp = client.post(
        route_path,
        json={
            "code": "print('hello_cursor_stdout')",
            "language": "python",
            "timeout": 10,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "hello_cursor_stdout" in data.get("stdout", "")
    rc = data.get("returncode", data.get("exit_code", 0))
    assert rc == 0


def test_code_runner_stderr():
    route_path = _find_code_run_route()
    resp = client.post(
        route_path,
        json={
            "code": "import sys; sys.stderr.write('cursor_stderr_msg\\n'); sys.exit(2)",
            "language": "python",
            "timeout": 10,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "cursor_stderr_msg" in data.get("stderr", "")
    rc = data.get("returncode", data.get("exit_code"))
    if rc is not None:
        assert rc != 0


def test_code_runner_timeout():
    route_path = _find_code_run_route()
    resp = client.post(
        route_path,
        json={
            "code": "import time; time.sleep(5)",
            "language": "python",
            "timeout": 1,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    combined_err = (str(data.get("stderr", "")) + " " + str(data.get("error", ""))).lower()
    timed_out = (
        data.get("timed_out") is True
        or "timeout" in combined_err
        or "timed out" in combined_err
        or "تایم" in combined_err
        or data.get("returncode", data.get("exit_code", 0)) != 0
    )
    assert timed_out


def test_run_bat_and_start_all_bat():
    run_bat = BASE_DIR / "run.bat"
    start_all_bat = BASE_DIR / "start_all.bat"
    assert run_bat.exists(), "run.bat must exist in project root"
    assert start_all_bat.exists(), "start_all.bat must be preserved"

    content = run_bat.read_text(encoding="utf-8")
    assert "cli2api" in content
    assert "8787" in content
    assert ':8787 " | findstr "LISTENING"' in content
    assert "python -m uvicorn server:app --host 127.0.0.1 --port 8020" in content
    assert 'start "" "http://localhost:8020"' in content
    assert "--host 0.0.0.0" not in content
    assert "0.0.0.0" not in content
    assert "8010" not in content

    # Ensure uvicorn is started in a separate window before opening the browser
    uvicorn_idx = content.index("python -m uvicorn server:app --host 127.0.0.1 --port 8020")
    browser_idx = content.index('start "" "http://localhost:8020"')
    assert uvicorn_idx < browser_idx

    start_all_content = start_all_bat.read_text(encoding="utf-8")
    assert "cli2api" in start_all_content
    assert "8787" in start_all_content
    assert ':8787 " | findstr "LISTENING"' in start_all_content
    assert "python -m uvicorn server:app --host 127.0.0.1 --port 8020" in start_all_content
    assert 'start "" "http://localhost:8020"' in start_all_content
    assert "/guide" not in start_all_content
    assert "--host 0.0.0.0" not in start_all_content
    assert "0.0.0.0" not in start_all_content
    assert "8010" not in start_all_content
    assert "C:\\Users\\" not in content
    assert "C:\\Users\\" not in start_all_content
