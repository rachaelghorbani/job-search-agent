import json
from pathlib import Path

from tools.job_finder import rank, screen

POSTS_FILE = Path(__file__).parent / "finder_posts.json"


def main():
    posts = json.loads(POSTS_FILE.read_text())
    kept = {post["id"] for post in screen(posts)}
    contacts = {pick["post_url"].split("=")[1]: pick["contact"] for pick in rank([post for post in posts if post["keep"]])}

    passed = 0
    for post in posts:
        ok = (post["id"] in kept) == post["keep"]
        if post["keep"]:
            ok = ok and contacts.get(str(post["id"])) == post["contact"]
        passed += ok
        print(f"{'✅' if ok else '❌'} {post['text'][:60]}... kept: {post['id'] in kept}, contact: {contacts.get(str(post['id']), '-')}")
    print(f"\n{passed}/{len(posts)} posts handled correctly")


if __name__ == "__main__":
    main()
