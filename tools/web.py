import ipaddress
import socket
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

MAX_REDIRECTS = 5


def is_public_https_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    try:
        address = ipaddress.ip_address(socket.gethostbyname(parsed.hostname))
    except (socket.gaierror, ValueError):
        return False
    return address.is_global


def fetch_ashby_posting(url):
    _, org, job_id = urlparse(url).path.split("/")[:3]
    board = httpx.get(f"https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=true", timeout=20).json()
    for job in board["jobs"]:
        if job["id"] == job_id:
            pay = (job.get("compensation") or {}).get("compensationTierSummary") or "Not listed"
            return f"# {job['title']}\n\nLocation: {job['location']}\nPay: {pay}\n\n{job['descriptionPlain']}"
    return ""


def fetch_page(url):
    for _ in range(MAX_REDIRECTS):
        if not is_public_https_url(url):
            raise ValueError("The link isn't a public https address.")
        response = httpx.get(url, timeout=20)
        if not response.is_redirect:
            return response
        url = str(response.next_request.url)
    raise ValueError("Too many redirects.")


def job_link_status(url):
    if not url:
        return "no job link in the post"
    try:
        response = fetch_page(url)
    except (httpx.HTTPError, ValueError):
        return "couldn't check"
    # Greenhouse sends closed jobs to the company's job list with error=true instead of a 404.
    if response.status_code in (404, 410) or "error=true" in str(response.url):
        return "closed"
    if response.is_success:
        return "open"
    return "couldn't check"


def fetch_page_text(url):
    response = fetch_page(url)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    return "\n".join(line for line in lines if line)
