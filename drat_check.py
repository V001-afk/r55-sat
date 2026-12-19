"""A small, independent DRAT proof checker (forward checking).

When a SAT solver says "UNSAT" it can also write a DRAT proof: a list of
clauses it learned ("lemmas") and clauses it deleted, ending with the empty
clause. This module re-checks such a proof without trusting the solver:

- Every lemma must be RUP (reverse unit propagation): assume every literal
  of the lemma is false, run unit propagation on the clauses so far, and a
  conflict must appear. If not, the lemma must be RAT on its first literal.
- At the end, the empty clause must follow, so the formula is UNSAT.

It is much slower than drat-trim (written in C), but it is short enough to
read in one sitting, and it is fine for the small circulant proofs here.

Usage: python drat_check.py formula.cnf proof.drat
"""

from __future__ import annotations

import sys
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def parse_dimacs(lines: Iterable[str]) -> List[List[int]]:
    """Read DIMACS CNF clauses, skipping comments and the 'p cnf' header."""
    clauses: List[List[int]] = []
    current: List[int] = []
    for line in lines:
        line = line.strip()
        if not line or line[0] in "cp%":
            continue
        for tok in line.split():
            lit = int(tok)
            if lit == 0:
                clauses.append(current)
                current = []
            else:
                current.append(lit)
    return clauses


def parse_drat(lines: Iterable[str]) -> List[Tuple[bool, List[int]]]:
    """Read a text DRAT proof into (is_deletion, clause) steps."""
    steps: List[Tuple[bool, List[int]]] = []
    for line in lines:
        line = line.strip()
        if not line or line[0] == "c":
            continue
        is_del = line.startswith("d ")
        toks = line[2:].split() if is_del else line.split()
        steps.append((is_del, [int(t) for t in toks if t != "0"]))
    return steps


class Checker:
    """Clause database with two watched literals for fast unit propagation."""

    def __init__(self) -> None:
        self.clauses: List[Optional[List[int]]] = []   # None = deleted
        self.watches: Dict[int, List[int]] = {}        # literal -> clause ids
        self.units: List[int] = []                     # unit clauses
        self.by_key: Dict[Tuple[int, ...], List[int]] = {}
        self.value: Dict[int, bool] = {}               # var -> True/False
        self.trail: List[int] = []

    # ----- clause database -------------------------------------------------
    def add(self, clause: Sequence[int]) -> None:
        """Add a clause (an input clause or a checked lemma)."""
        c = list(dict.fromkeys(clause))                # drop repeated literals
        if len(c) == 1:
            self.units.append(c[0])
            return
        cid = len(self.clauses)
        self.clauses.append(c)
        self.by_key.setdefault(tuple(sorted(c)), []).append(cid)
        for lit in c[:2]:
            self.watches.setdefault(lit, []).append(cid)

    def delete(self, clause: Sequence[int]) -> None:
        """Delete one copy of a clause. Unit deletions are ignored, as in
        drat-trim; keeping extra clauses never makes a wrong proof pass."""
        ids = self.by_key.get(tuple(sorted(set(clause))))
        if ids:
            self.clauses[ids.pop()] = None             # watch lists skip it

    # ----- unit propagation ------------------------------------------------
    def lit_value(self, lit: int) -> Optional[bool]:
        """True/False if the literal is assigned, None if not."""
        v = self.value.get(abs(lit))
        return None if v is None else v == (lit > 0)

    def assign(self, lit: int) -> bool:
        """Make lit true. Returns False if lit is already false (conflict)."""
        val = self.lit_value(lit)
        if val is not None:
            return val
        self.value[abs(lit)] = lit > 0
        self.trail.append(lit)
        return True

    def propagate(self, start: int) -> bool:
        """Run unit propagation from trail[start]. True means conflict."""
        head = start
        while head < len(self.trail):
            false_lit = -self.trail[head]
            head += 1
            ws = self.watches.get(false_lit, [])
            keep: List[int] = []
            for pos, cid in enumerate(ws):
                c = self.clauses[cid]
                if c is None:
                    continue                           # deleted clause
                if c[0] == false_lit:
                    c[0], c[1] = c[1], c[0]            # false watch in c[1]
                if self.lit_value(c[0]) is True:
                    keep.append(cid)                   # already satisfied
                    continue
                for k in range(2, len(c)):             # look for a new watch
                    if self.lit_value(c[k]) is not False:
                        c[1], c[k] = c[k], c[1]
                        self.watches.setdefault(c[1], []).append(cid)
                        break
                else:
                    keep.append(cid)
                    if not self.assign(c[0]):          # all literals false
                        keep.extend(ws[pos + 1:])
                        self.watches[false_lit] = keep
                        return True
            self.watches[false_lit] = keep
        return False

    def reset(self) -> None:
        """Undo every assignment."""
        self.value.clear()
        self.trail.clear()

    def is_rup(self, clause: Sequence[int]) -> bool:
        """True if assuming the clause is false leads to a conflict."""
        self.reset()
        try:
            for lit in self.units:
                if not self.assign(lit):
                    return True
            for lit in clause:
                if not self.assign(-lit):
                    return True                        # clause is a tautology
            return self.propagate(0)
        finally:
            self.reset()

    def is_rat(self, clause: Sequence[int]) -> bool:
        """RAT check on the first literal p: every resolvent with a clause
        containing -p must be RUP (or a tautology)."""
        if not clause:
            return False
        p = clause[0]
        others = [c for c in self.clauses if c is not None and -p in c]
        others += [[u] for u in self.units if u == -p]
        for d in others:
            resolvent = list(clause) + [x for x in d if x != -p]
            if any(-x in resolvent for x in resolvent):
                continue                               # tautology: fine
            if not self.is_rup(resolvent):
                return False
        return True


def check_drat(cnf: List[List[int]],
               proof: List[Tuple[bool, List[int]]]) -> Dict[str, int]:
    """Check that proof refutes cnf. Raises AssertionError if it does not.

    Returns counts of lemmas checked, RAT lemmas and deletions.
    """
    chk = Checker()
    for c in cnf:
        if not c:
            return {"lemmas": 0, "rat": 0, "deletions": 0}   # trivially UNSAT
        chk.add(c)
    lemmas = rat = deletions = 0
    for is_del, clause in proof:
        if is_del:
            chk.delete(clause)
            deletions += 1
            continue
        lemmas += 1
        if not chk.is_rup(clause):
            assert chk.is_rat(clause), f"lemma {lemmas} {clause} is not RUP/RAT"
            rat += 1
        if not clause:
            return {"lemmas": lemmas, "rat": rat, "deletions": deletions}
        chk.add(clause)
    # Some solvers stop before writing "0"; the empty clause must still follow.
    assert chk.is_rup([]), "proof never reaches the empty clause"
    return {"lemmas": lemmas, "rat": rat, "deletions": deletions}


def check_files(cnf_path: str, proof_path: str) -> Dict[str, int]:
    """Check a DIMACS file against a text DRAT proof file."""
    with open(cnf_path, encoding="utf-8") as f:
        cnf = parse_dimacs(f)
    with open(proof_path, encoding="utf-8") as f:
        proof = parse_drat(f)
    return check_drat(cnf, proof)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python drat_check.py formula.cnf proof.drat")
    stats = check_files(sys.argv[1], sys.argv[2])
    print(f"s VERIFIED  ({stats['lemmas']} lemmas, {stats['rat']} RAT, "
          f"{stats['deletions']} deletions)")
