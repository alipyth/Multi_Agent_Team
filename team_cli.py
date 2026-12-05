"""
Terminal CLI for the 3-Agent AI Software Team (Zero Frameworks, Pure Python + CLI_to_API).

Examples:
  python team_cli.py "Build a password strength checker + generator with unit tests"
  python team_cli.py "ساخت ماشین حساب مهندسی با تست" --model agy/gemini-4-neon-low --rounds 4
  python team_cli.py --interactive
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path
from typing import Any, Dict

from core import DEFAULT_CLI2API_URL, MAX_ROUNDS_LIMIT, clamp_rounds, run_team_loop

# ANSI colors (work natively in Windows Terminal / VS Code / PowerShell)
RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[96m"
PURPLE = "\033[95m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
DIM = "\033[90m"

ROLE_STYLE = {
    "planner": (CYAN, "🏗️  ARCHITECT"),
    "architect": (CYAN, "🏗️  ARCHITECT"),
    "coder": (PURPLE, "💻 CODER"),
    "tester": (GREEN, "🧪 TESTER"),
    "security": (RED, "🛡️  SECURITY AUDITOR"),
    "reviewer": (YELLOW, "🔍 REVIEWER"),
    "custom": (CYAN, "🤖 CUSTOM AGENT"),
}


def print_banner() -> None:
    print(f"\n{BOLD}{CYAN}╔═══════════════════════════════════════════════════════════════════╗")
    print(f"║   🤖 MINI MULTI-AGENT TEAM (4 Agents • Pure Python • $0 API)      ║")
    print(f"║   Architect ─▶ Coder ─▶ Pytest ─▶ Tester ─▶ 🛡️ Security Auditor   ║")
    print(f"╚═══════════════════════════════════════════════════════════════════╝{RESET}\n")


def handle_event(ev: str, data: Dict[str, Any]) -> None:
    if ev == "start":
        print(f"{BOLD}🎯 Goal:{RESET} {data['goal']}")
        print(f"{DIM}📁 Workspace: {data['workspace']} | Max rounds: {data['max_rounds']}{RESET}\n")
    elif ev == "agent_thinking":
        color, label = ROLE_STYLE.get(data["role"], (CYAN, data["role"].upper()))
        print(f"{DIM}⏳ [Round {data['round']}] {color}{label}{RESET}{DIM} ({data['model']}) is thinking...{RESET}")
    elif ev == "agent_message":
        color, label = ROLE_STYLE.get(data["role"], (CYAN, data["role"].upper()))
        print(f"\n{BOLD}{color}── {label} (Round {data['round']}) ──{RESET}")
        print(f"{data['content']}")
        meta = data.get("meta") or {}
        if meta.get("file_names"):
            print(f"{DIM}📄 Files written: {', '.join(meta['file_names'])}{RESET}")
        if "approved" in meta:
            badge = f"{GREEN}✅ APPROVED{RESET}" if meta["approved"] else f"{YELLOW}🔁 NEEDS FIX -> SENDING BACK TO CODER{RESET}"
            print(f"Verdict: {badge}")
        print()
    elif ev == "test_result":
        passed = data["passed"]
        color = GREEN if passed else RED
        status = "PASSED ✅" if passed else "FAILED ❌"
        print(f"{BOLD}{color}▶ REAL PYTEST RUN (Round {data['round']}): {status}{RESET}")
        for line in (data.get("output") or "").splitlines()[:15]:
            print(f"  {DIM}{line}{RESET}")
        print()
    elif ev == "complete":
        ok = data["approved"]
        color = GREEN if ok else YELLOW
        print(f"{BOLD}{color}══════════════════════════════════════════════════════════════")
        print(f"🏁 DONE in {data['rounds']} round(s) | Approved: {ok} | Tests Passed: {data['tests_passed']}")
        print(f"📂 Output saved to: {data['workspace']}")
        print(f"══════════════════════════════════════════════════════════════{RESET}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a 3-agent AI software team from the terminal.")
    parser.add_argument("goal", nargs="?", help="What software/module the AI team should build or modify")
    parser.add_argument("--provider", default="cli2api", choices=["cli2api", "ollama", "llamacpp", "openai"], help="LLM provider")
    parser.add_argument("--url", default=DEFAULT_CLI2API_URL, help="Provider base URL (e.g. http://localhost:8787 or http://localhost:11434)")
    parser.add_argument("--project-dir", default="", help="Optional existing project folder to inspect and modify in-place")
    parser.add_argument("--model", default="agy/gemini-4-neon-low", help="Default model for all 3 agents")
    parser.add_argument("--architect-model", default="", help="Optional separate model for Architect")
    parser.add_argument("--coder-model", default="", help="Optional separate model for Coder")
    parser.add_argument("--tester-model", default="", help="Optional separate model for Tester")
    parser.add_argument("--security-model", default="", help="Optional separate model for Security Auditor")
    parser.add_argument("--no-security", action="store_true", help="Disable the 4th Security Auditor agent")
    parser.add_argument("--api-key", default="", help="Optional CLI_to_API API key")
    parser.add_argument("--rounds", type=int, default=4, help=f"Max revision rounds (1-{MAX_ROUNDS_LIMIT}, default: 4)")
    parser.add_argument("--no-loop", action="store_true", help="Disable retry loop (single pass only)")
    parser.add_argument("--out", default="", help="Output workspace folder")
    parser.add_argument("-i", "--interactive", action="store_true", help="Prompt interactively for the goal")
    args = parser.parse_args()

    print_banner()
    goal = args.goal
    if args.interactive or not goal:
        goal = input(f"{BOLD}🎯 Enter project goal:{RESET} ").strip()
    if not goal:
        print(f"{RED}Error: goal cannot be empty.{RESET}")
        return 1

    base_out = Path(__file__).resolve().parent / "workspace_out"
    is_existing = bool(args.project_dir)
    workspace = Path(args.project_dir).resolve() if is_existing else (Path(args.out) if args.out else (base_out / f"run_{uuid.uuid4().hex[:6]}"))

    try:
        state = run_team_loop(
            goal=goal,
            workspace=workspace,
            base_url=args.url,
            provider=args.provider,
            architect_model=args.architect_model or args.model,
            coder_model=args.coder_model or args.model,
            tester_model=args.tester_model or args.model,
            security_model=args.security_model or args.model,
            enable_security=not args.no_security,
            is_existing_project=is_existing,
            api_key=args.api_key,
            max_rounds=clamp_rounds(args.rounds, enable_loop=not args.no_loop),
            enable_loop=not args.no_loop,
            on_event=handle_event,
        )
        return 0 if state.approved else 2
    except Exception as exc:
        print(f"\n{RED}❌ Error: {exc}{RESET}")
        print(f"{DIM}Make sure CLI_to_API is running on {args.url}{RESET}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
