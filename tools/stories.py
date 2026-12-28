import json
from datetime import date

from tools.postings import DATA_DIR, read_resume

STORIES_PATH = DATA_DIR / "stories.md"
ABOUT_ME_PATH = DATA_DIR / "about_me.md"


INTERVIEW_GUIDE = """Interview me to build a full list of what I've done, so later prep documents can pick from it.
Go through my resume from top to bottom, one project at a time. For each, ask about what isn't written down yet: who used it, what I did myself and what others did, what changed because of it, and what was hard.
Skip projects that already have those details in my stories, and start with the first one that doesn't. That way we pick up where we stopped last time.
Ask one short question at a time, name the project, and wait for my answer. If my answer is vague, ask one follow-up.
After each answer, save it with save_story in my words, with the project's name in the title, then ask the next question.
If I say skip, move on. After 5 projects, or when I say stop, tell me which projects are left and ask if I want to keep going.
Once every project is covered, ask about anything I did that isn't on my resume, a time I worked directly with a customer, something that went wrong, and what I enjoy and want next."""


def read_stories():
    return STORIES_PATH.read_text() if STORIES_PATH.is_file() else "None yet."


def read_about_me():
    return ABOUT_ME_PATH.read_text() if ABOUT_ME_PATH.is_file() else "None yet."


def save_story(title, story):
    with open(STORIES_PATH, "a") as file:
        file.write(f"## {title}\n\nAdded {date.today()}\n\n{story}\n\n")
    return json.dumps({"saved": title})


def start_interview():
    return (
        f"{INTERVIEW_GUIDE}\n\n"
        f"<resume>\n{read_resume()}\n</resume>\n\n"
        f"<stories>\n{read_stories()}\n</stories>\n\n"
        f"<about_me>\n{read_about_me()}\n</about_me>"
    )
