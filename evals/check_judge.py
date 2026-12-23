import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.judge import judge

EXAMPLES_FILE = Path(__file__).parent / "judge_examples.json"
RESUME_FILE = Path(__file__).parent / "judge_resume.md"


def main():
    with open(EXAMPLES_FILE) as file:
        data = json.load(file)
    examples = data["examples"]
    resume = RESUME_FILE.read_text()

    with ThreadPoolExecutor() as pool:
        verdicts = list(pool.map(lambda example: judge(data["rule"], data["question"], example["answer"], resume), examples))

    agreed = 0
    for example, verdict in zip(examples, verdicts):
        correct = verdict["passed"] == example["should_pass"]
        agreed += correct
        print(f"{'✅' if correct else '❌'} should pass: {example['should_pass']}, judge said: {verdict['passed']}")
        print(f"      {verdict['reason']}")
    print(f"\nThe judge agreed on {agreed}/{len(examples)}")


if __name__ == "__main__":
    main()
