"""Tests for r55_sat.py (7 in total)."""

import pytest

from r55_sat import find_party, verify_party


def test_41_party_found_and_verified() -> None:
    """A 41-person circulant party exists and passes all 749,398 groups."""
    friends, _, _ = find_party(41, 5)
    assert friends is not None
    assert verify_party(41, 5, friends) == 749_398


@pytest.mark.parametrize("n", [42, 43, 44, 45])
def test_no_circulant_party(n: int) -> None:
    """No circulant party of 42-45 people avoids 5 friends and 5 strangers."""
    friends, _, _ = find_party(n, 5)
    assert friends is None


def test_known_small_cases() -> None:
    """Match known answers: R(3,3)=6 (Paley 5), R(4,4)=18 (Paley 17)."""
    for n, k in [(5, 3), (17, 4)]:
        friends, _, _ = find_party(n, k)
        assert friends is not None
        verify_party(n, k, friends)
    for n, k in [(6, 3), (18, 4)]:
        assert find_party(n, k)[0] is None


def test_checker_rejects_bad_party() -> None:
    """Friend distances [1, 2, 3] at n=41 contain 5 mutual strangers."""
    with pytest.raises(AssertionError):
        verify_party(41, 5, [1, 2, 3])
