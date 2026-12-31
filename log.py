import json
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).parent / "logs" / "agent.jsonl"


# Add one line right away, so the log still shows what happened if the agent crashes on the next step.
def log(event, **details):
    LOG_FILE.parent.mkdir(exist_ok=True)
    line = {"time": datetime.now().isoformat(timespec="seconds"), "event": event, **details}
    with open(LOG_FILE, "a") as file:
        file.write(json.dumps(line) + "\n")
