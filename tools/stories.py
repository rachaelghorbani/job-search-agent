import json
from datetime import date

from tools.postings import DATA_DIR

STORIES_PATH = DATA_DIR / "stories.md"


def read_stories():
    return STORIES_PATH.read_text() if STORIES_PATH.is_file() else "None yet."


def save_story(title, story):
    with open(STORIES_PATH, "a") as file:
        file.write(f"## {title}\n\nAdded {date.today()}\n\n{story}\n\n")
    return json.dumps({"saved": title})
