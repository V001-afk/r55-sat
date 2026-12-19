"""SAT-based lower bounds for the Ramsey number R(5,5).

A "party" of n people is a red/blue colouring of every pair (friends or
strangers). R(k,k) is the smallest n where every party has k mutual friends
or k mutual strangers. This program searches only *circulant* parties:
people sit in a circle and whether two people are friends depends only on
how many seats apart they are. That turns the search into a small SAT
problem that CaDiCaL solves in seconds.

Results reproduce known bounds (43 <= R(5,5) <= 46); nothing here is new.
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import time
from itertools import combinations
from math import comb
from typing import Iterator, List, Optional, Sequence, Set, Tuple

from pysat.solvers import Solver

Clause = Tuple[int, ...]


# ---------------------------------------------------------------------------
# Circulant encoding
# ---------------------------------------------------------------------------
def dist(i: int, j: int, n: int) -> int:
    """Return the circular distance between seats i and j in a circle of n.

    The answer is between 1 and n // 2 for i != j. It is also the number of
    the SAT variable that says whether people that far apart are friends.
    """
    return min((j - i) % n, (i - j) % n)


def circulant_clauses(n: int, k: int) -> List[Clause]:
    """Build the CNF rules for a circulant party of n people with no k-group.

    Variable d (1..n//2) is True when people d seats apart are friends.
    For each group of k people, its pair distances must not be all True
    (k mutual friends) or all False (k mutual strangers), which gives two
    clauses: OR of the variables, and OR of their negations.

    Rotating the circle maps any group onto one containing seat 0 with the
    same distances, so only those groups are generated. Many groups share
    the same set of distances, so clauses are stored in a set to merge them.
    """
    clauses: Set[Clause] = set()
    for rest in combinations(range(1, n), k - 1):
        group = (0,) + rest
        # The distinct distances used by the pairs in this group.
        ds = sorted({dist(a, b, n) for a, b in combinations(group, 2)})
        clauses.add(tuple(ds))                # not all strangers
        clauses.add(tuple(-d for d in ds))    # not all friends
    return sorted(clauses)


def write_cnf(path: str, clauses: Sequence[Sequence[int]], n_vars: int) -> None:
    """Save clauses in DIMACS CNF format (the input format of drat-trim)."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"p cnf {n_vars} {len(clauses)}\n")
        for c in clauses:
            f.write(" ".join(map(str, c)) + " 0\n")


def find_party(
    n: int, k: int, solver: str = "cadical153",
    proof_path: Optional[str] = None,
) -> Tuple[Optional[List[int]], int, float]:
    """Ask the SAT solver for a circulant party of n with no k-group.

    Returns (friend distances or None, number of clauses, solver seconds).
    None means the solver proved that no circulant party exists. If
    proof_path is given and the answer is None, the solver's DRAT proof of
    that is written there, one step per line.
    """
    clauses = circulant_clauses(n, k)
    start = time.perf_counter()
    with Solver(name=solver, bootstrap_with=clauses,
                with_proof=proof_path is not None) as s:
        sat = s.solve()
        model = s.get_model() if sat else None
        proof = s.get_proof() if (proof_path and not sat) else None
    seconds = time.perf_counter() - start
    if proof is not None:
        with open(proof_path, "w", encoding="utf-8") as f:
            f.write("\n".join(proof) + "\n")
    if model is None:
        return None, len(clauses), seconds
    # Positive literals in the model are the "friend" distances.
    friends = sorted(v for v in model if 0 < v <= n // 2)
    return friends, len(clauses), seconds


# ---------------------------------------------------------------------------
# Independent brute-force verification (no solver)
# ---------------------------------------------------------------------------
def check_graph(adj: List[List[bool]], k: int) -> int:
    """Check every k-group of a friendship matrix by brute force.

    Raises AssertionError naming the first group that is all friends or all
    strangers. Returns the number of groups checked.
    """
    checked = 0
    for group in combinations(range(len(adj)), k):
        edges = [adj[a][b] for a, b in combinations(group, 2)]
        if all(edges):
            raise AssertionError(f"group {group} is {k} mutual friends")
        if not any(edges):
            raise AssertionError(f"group {group} is {k} mutual strangers")
        checked += 1
    return checked


def verify_party(n: int, k: int, friends: Sequence[int]) -> int:
    """Brute-force check a circulant party without using the solver.

    Builds the full n x n friendship matrix from the friend distances, then
    looks at every one of the C(n, k) groups. Raises AssertionError naming
    the first group that is all friends or all strangers. Returns the number
    of groups checked.
    """
    friend_set = set(friends)
    adj = [[i != j and dist(i, j, n) in friend_set for j in range(n)]
           for i in range(n)]
    return check_graph(adj, k)


def save_party(path: str, n: int, k: int, friends: Sequence[int]) -> None:
    """Write the party as an edge list: one 'i j' line per pair of friends."""
    friend_set = set(friends)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# circulant party: n={n}, no {k} mutual friends or strangers\n")
        f.write(f"# friend distances: {' '.join(map(str, friends))}\n")
        for i, j in combinations(range(n), 2):
            if dist(i, j, n) in friend_set:
                f.write(f"{i} {j}\n")


# ---------------------------------------------------------------------------
# Full encoding (no symmetry): shows why the open problem is hard
# ---------------------------------------------------------------------------
def pair_var(i: int, j: int, n: int) -> int:
    """Number the pair {i, j} (i < j) as a SAT variable from 1 to C(n, 2)."""
    return i * n - i * (i + 1) // 2 + (j - i)


def full_clauses(n: int, k: int) -> Iterator[List[int]]:
    """Yield the two clauses for every k-group, one variable per pair.

    This is the plain encoding with no symmetry: C(n, 2) unknowns and
    2 * C(n, k) clauses. It is a generator so the 1.7 million clauses for
    n = 42 never have to sit in a Python list at once.
    """
    for group in combinations(range(n), k):
        vs = [pair_var(a, b, n) for a, b in combinations(group, 2)]
        yield vs
        yield [-v for v in vs]


def _full_worker(n: int, k: int, solver: str, out) -> None:
    """Child process: encode, solve, and report back through a pipe.

    A Pipe is used rather than a Queue: Queue sends from a background
    thread, and that thread never runs while solve() holds Python's GIL.
    """
    t0 = time.perf_counter()
    with Solver(name=solver) as s:
        for c in full_clauses(n, k):
            s.add_clause(c)
        out.send(("encoded", time.perf_counter() - t0))
        t1 = time.perf_counter()
        sat = s.solve()
        out.send(("done", sat, s.get_model() if sat else None,
                  time.perf_counter() - t1))


def full_search(n: int, k: int, solver: str, time_limit: float) -> dict:
    """Try the full (no symmetry) encoding with a wall-clock time limit.

    The solver runs in a child process that is stopped when time runs out,
    because CaDiCaL in PySAT cannot be interrupted from Python.
    """
    recv, send = mp.Pipe(duplex=False)
    proc = mp.Process(target=_full_worker, args=(n, k, solver, send))
    t0 = time.perf_counter()
    proc.start()
    send.close()                  # child has its own copy; lets us see a crash
    result = {"n": n, "vars": comb(n, 2), "clauses": 2 * comb(n, k),
              "status": "TIMEOUT", "encode_s": None, "solve_s": None}
    deadline = t0 + time_limit
    while recv.poll(max(0.0, deadline - time.perf_counter())):
        try:
            msg = recv.recv()
        except EOFError:          # child exited without an answer
            result["status"] = "CRASHED"
            break
        if msg[0] == "encoded":
            result["encode_s"] = msg[1]
        else:
            _, sat, model, solve_s = msg
            result["solve_s"] = solve_s
            result["status"] = "SAT" if sat else "UNSAT"
            if sat:
                pos = set(v for v in model if v > 0)
                adj = [[i != j and pair_var(min(i, j), max(i, j), n) in pos
                        for j in range(n)] for i in range(n)]
                result["checked"] = check_graph(adj, k)
            break
    if proc.is_alive():
        proc.terminate()
    proc.join()
    result["wall_s"] = time.perf_counter() - t0
    return result


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def run_full(args: argparse.Namespace) -> None:
    """--full: run the no-symmetry encoding for each n with a time limit."""
    for n in args.n:
        print(f"n={n} FULL: {comb(n, 2)} unknowns, {2 * comb(n, args.k):,} rules,"
              f" time limit {args.time_limit:.0f}s")
        r = full_search(n, args.k, args.solver, args.time_limit)
        enc = "not finished" if r["encode_s"] is None else f"{r['encode_s']:.1f}s"
        print(f"  encoding: {enc}")
        if r["status"] == "TIMEOUT":
            print(f"  TIMEOUT: no answer after {r['wall_s']:.0f}s")
        elif r["status"] == "CRASHED":
            print("  CRASHED: the solver process stopped without an answer")
        elif r["status"] == "SAT":
            print(f"  FOUND in {r['solve_s']:.1f}s; brute-force check: "
                  f"all {r['checked']:,} groups pass")
        else:
            print(f"  NONE EXISTS (solver {r['solve_s']:.1f}s)")


def run_proof(n: int, k: int, solver: str, proof_dir: str) -> None:
    """Write CNF + DRAT proof for an UNSAT size and check the proof."""
    from drat_check import check_files       # independent checker, no solver
    os.makedirs(proof_dir, exist_ok=True)
    cnf_path = os.path.join(proof_dir, f"n{n}_k{k}.cnf")
    drat_path = os.path.join(proof_dir, f"n{n}_k{k}.drat")
    clauses = circulant_clauses(n, k)
    write_cnf(cnf_path, clauses, n // 2)
    friends, _, _ = find_party(n, k, solver, proof_path=drat_path)
    assert friends is None, "expected no party, so there is no proof to write"
    t0 = time.perf_counter()
    stats = check_files(cnf_path, drat_path)
    print(f"  DRAT proof {drat_path}: VERIFIED by drat_check.py "
          f"({stats['lemmas']:,} lemmas, {time.perf_counter() - t0:.1f}s)")


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Command-line entry point: test each n and print a conclusion."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--k", type=int, default=5, help="group size")
    p.add_argument("--n", type=int, nargs="+", default=[41, 42, 43, 44, 45],
                   help="party sizes to test")
    p.add_argument("--solver", default="cadical153", help="PySAT solver name")
    p.add_argument("--save", metavar="FILE",
                   help="save the largest working party as an edge list")
    p.add_argument("--proof", metavar="DIR",
                   help="for sizes with no party, write CNF + DRAT proof "
                        "files to DIR and check them")
    p.add_argument("--full", action="store_true",
                   help="use the full encoding with no symmetry (slow!)")
    p.add_argument("--time-limit", type=float, default=60,
                   help="seconds per size in --full mode")
    args = p.parse_args(argv)

    if args.full:
        run_full(args)
        return

    best: Optional[Tuple[int, List[int]]] = None
    none_sizes: List[int] = []
    for n in args.n:
        friends, n_clauses, secs = find_party(n, args.k, args.solver)
        print(f"n={n}: {n // 2} unknowns, {n_clauses:,} rules")
        if friends is None:
            print(f"  NONE EXISTS (solver {secs:.2f}s)")
            none_sizes.append(n)
            if args.proof:
                run_proof(n, args.k, args.solver, args.proof)
            continue
        print(f"  FOUND in {secs:.2f}s, friend distances: {friends}")
        t0 = time.perf_counter()
        checked = verify_party(n, args.k, friends)
        print(f"  brute-force check: all {checked:,} groups of {args.k} pass "
              f"({time.perf_counter() - t0:.2f}s, C({n},{args.k})={comb(n, args.k):,})")
        if best is None or n > best[0]:
            best = (n, friends)

    print()
    if best is not None:
        print(f"Conclusion: R({args.k},{args.k}) >= {best[0] + 1}")
        if args.save:
            save_party(args.save, best[0], args.k, best[1])
            print(f"Saved n={best[0]} party to {args.save}")
    if none_sizes:
        print("No circulant party for n = " + ", ".join(map(str, none_sizes)))
    if args.k == 5:
        print("Known today: 43 <= R(5,5) <= 46")


if __name__ == "__main__":
    main()
