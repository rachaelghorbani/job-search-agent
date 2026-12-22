import json
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

from tools.web import fetch_ashby_posting, fetch_page_text, is_public_https_url

DATA_DIR = Path(__file__).parent.parent / "data"
POSTINGS_DIR = DATA_DIR / "postings"
RESUME_PATH = DATA_DIR / "resume.md"
MIN_POSTING_CHARS = 500


def posting_path(filename):
    path = (POSTINGS_DIR / filename).resolve()
    if path.parent != POSTINGS_DIR.resolve() or not path.is_file():
        return None
    return path


def list_postings():
    return json.dumps(sorted(path.name for path in POSTINGS_DIR.glob("*.md")))


def read_posting(filename):
    path = posting_path(filename)
    if path is None:
        return json.dumps({"error": f"No posting named {filename}. Call list_postings to see the names."})
    return path.read_text()


def read_resume():
    return RESUME_PATH.read_text()


def save_posting(url, name):
    if not re.fullmatch(r"[a-z0-9-]+", name):
        return json.dumps({"error": "name must be lowercase letters, numbers and dashes, like acme-robotics."})
    if not is_public_https_url(url):
        return json.dumps({"error": "Only public https links can be fetched."})
    try:
        if urlparse(url).hostname == "jobs.ashbyhq.com":
            text = fetch_ashby_posting(url)
        else:
            text = fetch_page_text(url)
    except (httpx.HTTPError, ValueError, KeyError) as error:
        return json.dumps({"error": f"Couldn't fetch the page: {error}"})
    if len(text) < MIN_POSTING_CHARS:
        return json.dumps({"error": "The page had almost no text. It probably needs JavaScript. Ask me to paste the posting instead."})

    filename = f"{name}.md"
    (POSTINGS_DIR / filename).write_text(f"Source: {url}\n\n{text}\n")
    return json.dumps({"saved": filename, "characters": len(text)})
