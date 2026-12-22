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


def fetch_page_text(url):
    for _ in range(MAX_REDIRECTS):
        response = httpx.get(url, timeout=20)
        if not response.is_redirect:
            break
        url = str(response.next_request.url)
        if not is_public_https_url(url):
            raise ValueError("The link redirected to a private address.")
    else:
        raise ValueError("Too many redirects.")
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    return "\n".join(line for line in lines if line)
