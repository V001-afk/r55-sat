"""Time CaDiCaL, Glucose and MiniSat on the circulant problems n = 41..45.

Each (solver, n) pair is solved several times and the median time is kept,
so one slow run doesn't skew the table. Prints a Markdown table.

Usage: python benchmark.py [--repeats 5]
"""

from __future__ import annotations

import argparse
import statistics
from typing import Dict, List, Tuple

from r55_sat import find_party, verify_party

SOLVERS = ["cadical153", "glucose4", "minisat22"]
SIZES = [41, 42, 43, 44, 45]


def benchmark(repeats: int, k: int = 5) -> Dict[Tuple[str, int], Tuple[str, float]]:
    """Return {(solver, n): (result, median seconds)}.

    Every solver must agree with the others; any party found is re-checked
    by brute force, so a wrong answer would stop the benchmark.
    """
    results: Dict[Tuple[str, int], Tuple[str, float]] = {}
    for n in SIZES:
        answers = set()
        for solver in SOLVERS:
            times: List[float] = []
            for _ in range(repeats):
                friends, _, secs = find_party(n, k, solver)
                times.append(secs)
            if friends is not None:
                verify_party(n, k, friends)
            answer = "found" if friends is not None else "none"
            answers.add(answer)
            results[(solver, n)] = (answer, statistics.median(times))
        assert len(answers) == 1, f"solvers disagree at n={n}"
    return results


def main() -> None:
    """Run the benchmark and print a Markdown table of median times."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--repeats", type=int, default=5)
    args = p.parse_args()
    res = benchmark(args.repeats)
    print(f"Median solve time in ms over {args.repeats} runs "
          "(includes loading the clauses into the solver)\n")
    print("| n | Result | " + " | ".join(SOLVERS) + " |")
    print("|---|---|" + "---|" * len(SOLVERS))
    for n in SIZES:
        answer = res[(SOLVERS[0], n)][0]
        cells = [f"{res[(s, n)][1] * 1000:.0f}" for s in SOLVERS]
        print(f"| {n} | {answer} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
