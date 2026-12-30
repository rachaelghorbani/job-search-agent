import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from tools.fit_analyzer import analyze_fit

EVALS_DIR = Path(__file__).parent
JOBS = json.loads((EVALS_DIR / "fit_jobs.json").read_text())
RESUME = (EVALS_DIR / "judge_resume.md").read_text()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1, help="how many times to check each job")
    runs = parser.parse_args().runs

    # Use the made-up resume, so the right verdicts are known.
    with patch("tools.fit_analyzer.read_resume", return_value=RESUME), ThreadPoolExecutor(max_workers=5) as pool:
        answers = list(pool.map(lambda job: analyze_fit(pasted_text=job["text"]), JOBS * runs))

    correct = 0
    for number, job in enumerate(JOBS):
        first_lines = [answer.splitlines()[0] for answer in answers[number::len(JOBS)]]
        wrong = [line for line in first_lines if not line.startswith(f"{job['verdict']}:")]
        correct += runs - len(wrong)
        print(f"{'❌' if wrong else '✅'} {runs - len(wrong)}/{runs} {job['name']} (should be: {job['verdict']})")
        for line in wrong:
            print(f"      {line}")
    print(f"\n{correct}/{len(answers)} verdicts were right")


if __name__ == "__main__":
    main()
