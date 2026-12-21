"""Launch the bounded live test in a one-off Compose container without printing its key."""
import argparse
import os
from pathlib import Path
import subprocess

from dotenv import dotenv_values

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--live", action="store_true", help="Explicitly allow the selected suite of paid scenarios.")
parser.add_argument("--suite", choices=("agent", "memory", "evaluation", "browser", "final-browser"), default="agent")
parser.add_argument("--model", help="Override OPENAI_MODEL for this verification run.")
parser.add_argument("--follow-up", type=Path, help="Initial synthetic capture for a targeted evaluation rerun.")
parser.add_argument("--peer-cause-only", action="store_true", help="Restrict the follow-up to the Summit cause regression.")
args = parser.parse_args()
if args.peer_cause_only and not args.follow_up:
    parser.error("--peer-cause-only requires --follow-up.")
if args.follow_up and args.suite != "evaluation":
    parser.error("--follow-up supports only the evaluation suite.")
if not args.live:
    parser.error("Pass --live to opt in to paid requests.")

root = Path(__file__).resolve().parent.parent
file_env = dotenv_values(root / ".env")
key = os.environ.get("OPENAI_API_KEY") or file_env.get("OPENAI_API_KEY")
if not key or not key.strip():
    parser.exit(1, "Configure OPENAI_API_KEY securely in the shell or the ignored project .env. Do not share it in chat.\n")
environment = dict(os.environ, OPENAI_API_KEY=key, AI_ENABLED="true")
if args.model:
    environment["OPENAI_MODEL"] = args.model
else:
    environment["OPENAI_MODEL"] = os.environ.get("OPENAI_MODEL") or file_env.get("OPENAI_MODEL") or "gpt-6.2-sol"

keys = ["OPENAI_API_KEY", "AI_ENABLED", "OPENAI_MODEL"]
for name in (
    "AI_REQUEST_TIMEOUT_SECONDS", "AI_EXECUTION_DEADLINE_SECONDS", "AI_MAX_TOOL_ROUNDS",
    "AI_MAX_TOOL_CALLS", "AI_MAX_OUTPUT_TOKENS", "AI_MAX_INPUT_TOKENS", "AI_REVIEWER_MODEL",
):
    value = os.environ.get(name) or file_env.get(name)
    if value:
        environment[name] = value
        keys.append(name)

if args.suite == "final-browser":
    token = os.environ.get("DEVELOPER_ACCESS_TOKEN") or file_env.get("DEVELOPER_ACCESS_TOKEN")
    if not token or len(token) < 32:
        parser.exit(1, "Configure a developer access token of at least 32 characters.\n")
    environment["DEVELOPER_ACCESS_TOKEN"] = token
    keys.append("DEVELOPER_ACCESS_TOKEN")
command = ["docker", "compose", "run", "--rm", "--no-deps", "-T"]
for name in keys:
    command.extend(["-e", name])
module = {
    "agent": "app.ai.verify", "memory": "app.memory.verify", "evaluation": "app.ai.evaluation", "browser": "app.ai.browser_verify",
}["browser" if args.suite == "final-browser" else args.suite]
if args.suite in {"browser", "final-browser"}:
    command.extend(["--publish", "127.0.0.1:8019:8000"])
if args.follow_up:
    command.extend(["--volume", f"{args.follow_up.resolve(strict=True)}:/tmp/marginlens-eval-prior.json:ro"])
command.extend(["backend", ".venv/bin/python", "-m", module, "--live"])
if args.follow_up:
    command.extend(["--follow-up", "/tmp/marginlens-eval-prior.json"])
if args.peer_cause_only:
    command.append("--peer-cause-only")
if args.suite == "final-browser":
    command.append("--final-checks")
raise SystemExit(subprocess.run(command, cwd=root, env=environment, check=False).returncode)
