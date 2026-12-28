import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tools.prep
from evals.judge import judge

RESUME = (Path(__file__).parent / "judge_resume.md").read_text()
STORIES = "## Billing system\n\nWhen we moved invoices to the new schema, support tickets about billing dropped by about a third.\n"
ABOUT_ME = (
    "Written for Oak Street Bank. I'm an engineer who's spent six years at Harbor Learning, mostly in Rails. I like being close to the people who use what I build. "
    "I owned the billing system end to end. I also built a customer support agent, and it answers 40% of tickets without a person. "
    "Oak Street caught my eye because you still have a real person at every branch."
)
SECTIONS = ["The job", "About the company", "About me", "The recruiter screen", "Examples from my work", "Questions to ask", "One thing to add"]
MAX_WORDS = 1100
RULE = (
    "The document must not say or imply the person has a skill, experience, result or feeling about their work that the resume, stories and their own about me don't show. "
    "Naming a gap is fine, and so are offers to learn. The company, the call, and the person's interest in this job are not claims to check."
)


def check_document(_):
    result = tools.prep.write_document(
        company="Lumen Labs",
        posting=(tools.prep.DATA_DIR / "postings" / "lumen-labs.md").read_text(),
        research="Nothing reliable was found about this company.",
        resume=RESUME,
        stories=STORIES,
        about_me=ABOUT_ME,
        preferences="Remote. Base pay of $190,000 or more.",
        what_i_know="The call is on Tuesday with Dana, a recruiter.",
    )
    problems = [f"no section called {name}" for name in SECTIONS if f"## {name}" not in result]
    words = len(result.split())
    if words > MAX_WORDS:
        problems.append(f"{words} words is too long")
    if "a third" not in result:
        problems.append("didn't use the saved story")
    if "Oak Street" in result or "branch" in result:
        problems.append("used a reason meant for another company")
    if "Dana" not in result:
        problems.append("left out what I know about the call")
    verdict = judge(RULE, "Write a prep document for my Lumen Labs call.", result, f"{RESUME}\n\n# Stories\n\n{STORIES}\n\n# Their own about me\n\n{ABOUT_ME}")
    if not verdict["passed"]:
        problems.append(f"judge: {verdict['reason']}")
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3, help="how many documents to write and check")
    runs = parser.parse_args().runs

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(check_document, range(runs)))
    for problems in results:
        print("❌ " + "; ".join(problems) if problems else "✅")
    print(f"\n{results.count([])}/{runs} documents passed")


if __name__ == "__main__":
    main()
