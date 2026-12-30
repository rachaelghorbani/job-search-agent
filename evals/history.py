import json
import subprocess
from datetime import datetime
from pathlib import Path

HISTORY_FILE = Path(__file__).parent / "history.jsonl"


def git(*args):
    return subprocess.run(["git", *args], cwd=HISTORY_FILE.parent.parent, capture_output=True, text=True, check=True).stdout.strip()


# The commit the scores belong to. "+ changes" means there were edits that weren't committed yet.
def current_commit():
    commit = git("rev-parse", "--short", "HEAD")
    edits = git("status", "--porcelain", "--", ".", ":!evals/history.jsonl")
    return f"{commit} + changes" if edits else commit


def load():
    if not HISTORY_FILE.is_file():
        return []
    return [json.loads(line) for line in HISTORY_FILE.read_text().splitlines()]


# Only scores are saved. The reasons for a failure can quote my resume, and this file is public.
def save(scores, runs, model, commit):
    entry = {"date": f"{datetime.now():%Y-%m-%d %H:%M}", "commit": commit, "model": model, "runs": runs, "passed": scores}
    with open(HISTORY_FILE, "a") as file:
        file.write(json.dumps(entry) + "\n")


# A run can cover only some cases, so look for the last run that included this one.
def compare(name, passed, runs, history):
    last = next((entry for entry in reversed(history) if name in entry["passed"]), None)
    if last is None:
        return "first saved score"
    before = f"{last['passed'][name]}/{last['runs']} on {last['date'][:10]}, {last['commit']}"
    change = passed / runs - last["passed"][name] / last["runs"]
    if change < 0:
        return f"⬇️  down from {before}"
    if change > 0:
        return f"⬆️  up from {before}"
    return f"same as {before}"
