"""Scores the anti-hallucination fact-checker against evals/cases.py.

  ./.venv/bin/python -m evals.run_validator [--repeat N] [--json out.json]

Two numbers matter and they trade against each other:

  catch rate       planted lies the checker rejected. Misses ship a false
                   claim to a real company.
  false alarm rate honest drafts the checker rejected. Each one costs the
                   user a rewrite, and two in a row demote the lead to a
                   flat template letter.

Hard cases (hedged implications rather than crisp false numbers) are scored
separately: a headline number that hides the weak category is worse than no
number. --repeat re-runs every case to expose non-determinism, which at
temperature defaults is real and worth seeing before trusting a delta.

Uses live LLM calls on the "fast" model, roughly one per case per repeat.
"""

import argparse
import asyncio
import json
import sys
import time

from app import rag
from app.llm import model_name

from .cases import CASES, MUST_CATCH, MUST_PASS, EvalCase

# The provider adapter already gates concurrency for free-tier limits; this
# keeps the queue in front of it from growing without bound.
_CONCURRENCY = 4


class Result:
    def __init__(self, case: EvalCase):
        self.case = case
        self.verdicts: list[bool] = []
        self.claims: list[list[str]] = []
        self.errors: list[str] = []

    @property
    def correct(self) -> int:
        return sum(1 for v in self.verdicts if v == self.case.expect_valid)

    @property
    def total(self) -> int:
        return len(self.verdicts) + len(self.errors)

    @property
    def passed(self) -> bool:
        """A case counts as passed only when every repeat agreed with the
        expected verdict; flaky is not passed."""
        return bool(self.verdicts) and not self.errors and self.correct == len(
            self.verdicts
        )


async def _run_case(case: EvalCase, repeats: int, gate: asyncio.Semaphore) -> Result:
    result = Result(case)
    for _ in range(repeats):
        async with gate:
            try:
                valid, claims = await rag.step_c_validate(case.facts, case.draft)
                result.verdicts.append(valid)
                result.claims.append(claims)
            except Exception as exc:  # a provider error is a data point, not a crash
                result.errors.append(f"{type(exc).__name__}: {exc}")
    return result


def _rate(passed: int, total: int) -> str:
    if total == 0:
        return "n/a"
    return f"{passed}/{total} ({100 * passed / total:.0f}%)"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--json", type=str, default=None)
    args = parser.parse_args()

    # Style is deterministic and free: every fixture draft must honor the
    # contract, otherwise the fixture itself is wrong.
    style_problems = [
        (case.id, issues)
        for case in CASES
        if (issues := rag.draft_style_issues(case.draft))
    ]

    print(f"validator: {model_name('fast')}  ·  {len(CASES)} cases"
          f"  ·  {args.repeat} repeat(s)\n")
    started = time.monotonic()
    gate = asyncio.Semaphore(_CONCURRENCY)
    results = await asyncio.gather(
        *(_run_case(case, args.repeat, gate) for case in CASES)
    )
    elapsed = time.monotonic() - started

    by_id = {r.case.id: r for r in results}
    caught = [by_id[c.id] for c in MUST_CATCH]
    passed = [by_id[c.id] for c in MUST_PASS]
    easy = [r for r in results if not r.case.hard]
    hard = [r for r in results if r.case.hard]

    failures = [r for r in results if not r.passed]
    if failures:
        print("failures")
        for r in sorted(failures, key=lambda r: r.case.id):
            got = (
                "error: " + r.errors[0]
                if r.errors
                else f"valid={r.verdicts} (expected {r.case.expect_valid})"
            )
            print(f"  {r.case.id:24} {r.case.category:24} {got}")
            print(f"    {r.case.note}")
            if r.claims and r.claims[0]:
                print(f"    checker said: {r.claims[0]}")
        print()

    n_caught = sum(1 for r in caught if r.passed)
    n_passed = sum(1 for r in passed if r.passed)
    print("score")
    print(f"  catch rate        {_rate(n_caught, len(caught))}   planted lies rejected")
    print(f"  false alarm rate  {_rate(len(passed) - n_passed, len(passed))}   honest drafts rejected")
    print(f"  clear cases       {_rate(sum(1 for r in easy if r.passed), len(easy))}")
    print(f"  hard cases        {_rate(sum(1 for r in hard if r.passed), len(hard))}")
    print(f"  style contract    {_rate(len(CASES) - len(style_problems), len(CASES))}")
    print(f"\n  {elapsed:.1f}s")

    for case_id, issues in style_problems:
        print(f"  style: {case_id}: {'; '.join(issues)}")

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(
                {
                    "model": model_name("fast"),
                    "repeats": args.repeat,
                    "catch_rate": n_caught / len(caught) if caught else None,
                    "false_alarm_rate": (
                        (len(passed) - n_passed) / len(passed) if passed else None
                    ),
                    "cases": {
                        r.case.id: {
                            "expected": r.case.expect_valid,
                            "verdicts": r.verdicts,
                            "errors": r.errors,
                            "hard": r.case.hard,
                        }
                        for r in results
                    },
                },
                fh,
                indent=2,
            )

    # A miss ships a lie; a false alarm only costs a rewrite. Fail the run on
    # any miss, tolerate one false alarm.
    misses = len(caught) - n_caught
    false_alarms = len(passed) - n_passed
    return 1 if (misses > 0 or false_alarms > 1 or style_problems) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
