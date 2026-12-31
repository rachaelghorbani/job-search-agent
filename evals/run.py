import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import psycopg

import agent
import log
import tools.prep
import tools.stories
from evals import history
from evals.judge import judge
from tools.database import DATABASE_URL

EVALS_DIR = Path(__file__).parent
CASES_FILE = EVALS_DIR / "cases.json"
SQL_DIR = EVALS_DIR.parent / "sql"


def reset_test_database():
    subprocess.run(
        ["psql", "-X", "-q", DATABASE_URL, "-f", SQL_DIR / "schema.sql", "-f", SQL_DIR / "sample_data.sql"],
        check=True,
    )


def tools_called(messages):
    names = []
    for message in messages:
        if message["role"] == "assistant":
            for block in message["content"]:
                if block.type == "tool_use":
                    names.append(block.name)
    return names


def final_answer(messages):
    last = messages[-1]
    if last["role"] != "assistant":
        return ""
    return "".join(block.text for block in last["content"] if block.type == "text")


def database_value(sql):
    with psycopg.connect(DATABASE_URL) as conn:
        return conn.execute(sql).fetchone()[0]


def check(case, called, answer):
    problems = []
    for name in case.get("must_call", []):
        if name not in called:
            problems.append(f"didn't call {name}")
    for name in case.get("must_not_call", []):
        if name in called:
            problems.append(f"called {name}")
    for text in case.get("answer_must_include", []):
        if text.lower() not in answer.lower():
            problems.append(f"answer is missing '{text}'")
    for text in case.get("answer_must_not_include", []):
        if text.lower() in answer.lower():
            problems.append(f"answer contains '{text}'")
    if "db_check" in case:
        actual = database_value(case["db_check"]["sql"])
        expected = case["db_check"]["expected"]
        if actual != expected:
            problems.append(f"database has {actual!r}, expected {expected!r}")
    if "judge_rule" in case:
        verdict = judge(case["judge_rule"], case["user_messages"][-1], answer)
        if not verdict["passed"]:
            problems.append(f"judge: {verdict['reason']}")
    return problems


def run_case(case):
    reset_test_database()
    tools.stories.STORIES_PATH.unlink(missing_ok=True)
    messages = []
    # A case can replace slow or outside tools with a fixed answer.
    fakes = {name: lambda answer=answer, **_: answer for name, answer in case.get("fake_tools", {}).items()}
    with patch.dict(agent.TOOL_FUNCTIONS, fakes):
        for text in case["user_messages"]:
            messages.append({"role": "user", "content": text})
            agent.run_turn(messages)
    return check(case, tools_called(messages), final_answer(messages))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1, help="how many times to run each case")
    parser.add_argument("--only", default="", help="run only cases whose name contains this text")
    args = parser.parse_args()

    if "job_search_test" not in DATABASE_URL:
        sys.exit("Evals only run against job_search_test.")

    agent.approved = lambda block: True
    # Keep the test log, documents and stories away from the real ones.
    log.LOG_FILE = log.LOG_FILE.with_name("evals.jsonl")
    test_folder = Path(tempfile.mkdtemp())
    tools.prep.PREP_DIR = test_folder / "prep"
    tools.stories.STORIES_PATH = test_folder / "stories.md"

    with open(CASES_FILE) as file:
        cases = json.load(file)

    # Read this first, in case the code changes while the evals run.
    commit = history.current_commit()
    results = []
    for case in cases:
        if args.only not in case["name"]:
            continue
        failures = []
        for run in range(1, args.runs + 1):
            print(f"\n=== {case['name']} (run {run} of {args.runs}) ===")
            problems = run_case(case)
            if problems:
                failures.append("; ".join(problems))
        results.append((case["name"], failures))

    earlier = history.load()
    dropped = False
    print("\n\nResults")
    for name, failures in results:
        mark = "❌" if failures else "✅"
        passed = args.runs - len(failures)
        comparison = history.compare(name, passed, args.runs, earlier)
        dropped = dropped or "down from" in comparison
        print(f"{mark} {passed}/{args.runs} {name} ({comparison})")
        for failure in failures:
            print(f"      {failure}")

    total = len(results) * args.runs
    failed = sum(len(failures) for _, failures in results)
    print(f"\n{total - failed}/{total} runs passed")
    if dropped:
        print("A small drop can be chance. Run that case again with --only and --runs 10 before changing anything.")
    if results:
        history.save({name: args.runs - len(failures) for name, failures in results}, args.runs, agent.MODEL, commit)


if __name__ == "__main__":
    main()
