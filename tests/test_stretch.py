"""Tests for the stretch goals: DRAT proofs, the full encoding, drawing."""

import os

import pytest

from drat_check import check_drat, check_files
from draw_party import read_edges
from r55_sat import (circulant_clauses, find_party, full_search, pair_var,
                     save_party, write_cnf)


def test_drat_proof_for_n42_is_verified(tmp_path) -> None:
    """CaDiCaL's DRAT proof that no circulant 42-party exists checks out."""
    cnf, drat = str(tmp_path / "n42.cnf"), str(tmp_path / "n42.drat")
    write_cnf(cnf, circulant_clauses(42, 5), 21)
    friends, _, _ = find_party(42, 5, proof_path=drat)
    assert friends is None
    assert check_files(cnf, drat)["lemmas"] > 0


def test_drat_checker_rejects_bad_proofs() -> None:
    """A proof that skips straight to the empty clause must fail, and so
    must any 'proof' that a satisfiable formula (n = 41) has no solution."""
    with pytest.raises(AssertionError):
        check_drat([list(c) for c in circulant_clauses(42, 5)], [(False, [])])
    with pytest.raises(AssertionError):
        check_drat([list(c) for c in circulant_clauses(41, 5)], [(False, [])])
    # Tiny hand-checked example: all four 2-variable clauses are UNSAT.
    assert check_drat([[1, 2], [-1, 2], [1, -2], [-1, -2]],
                      [(False, [2]), (False, [])])["lemmas"] == 2


def test_pair_var_numbers_every_pair_once() -> None:
    """pair_var is a one-to-one numbering of pairs onto 1..C(n,2)."""
    n = 9
    nums = [pair_var(i, j, n) for i in range(n) for j in range(i + 1, n)]
    assert sorted(nums) == list(range(1, n * (n - 1) // 2 + 1))


@pytest.mark.parametrize("n,expected", [(5, "SAT"), (6, "UNSAT")])
def test_full_encoding_matches_r33(n: int, expected: str) -> None:
    """With no symmetry at all, the full encoding still gets R(3,3) = 6."""
    assert full_search(n, 3, "cadical153", time_limit=60)["status"] == expected


def test_saved_party_reads_back(tmp_path) -> None:
    """The edge list written by save_party reads back with the same edges."""
    path = str(tmp_path / "p.txt")
    save_party(path, 17, 4, [1, 2, 4, 8])
    n, edges, distances = read_edges(path)
    assert n == 17 and len(edges) == 17 * 4 and distances == "1 2 4 8"
    assert os.path.getsize(path) > 0
