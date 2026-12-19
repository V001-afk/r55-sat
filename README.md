# r55-sat: SAT-based lower bounds for the Ramsey number R(5,5)

A small Python program that uses a SAT solver (CaDiCaL, through PySAT) to
reproduce two known facts about the unsolved Ramsey number R(5,5):

1. **R(5,5) ≥ 42.** It finds a 41-person party with no 5 mutual friends and
   no 5 mutual strangers, then checks it by brute force without the solver.
2. **Symmetric parties stop at 41.** It proves that no *circulant* party of
   42, 43, 44 or 45 people works, so the record bound R(5,5) ≥ 43 needs a
   party with no rotational symmetry.

**Honest scope:** both results are already known. This project does not
solve R(5,5) or find anything new. It is a demonstration of SAT encoding,
symmetry reduction, independent verification and testing.

## The problem in plain words

At a party, every pair of guests either knows each other or doesn't. R(5,5)
is the smallest party size where there are *always* 5 people who all know
each other or 5 who are all strangers. Nobody knows the exact value. Today
we only know 43 ≤ R(5,5) ≤ 46.

## Results

| n  | Unknowns | Rules  | Result                          |
|----|----------|--------|---------------------------------|
| 41 | 20       | 16,868 | Found, all 749,398 groups pass  |
| 42 | 21       | 18,122 | None exists                     |
| 43 | 21       | 20,874 | None exists                     |
| 44 | 22       | 22,462 | None exists                     |
| 45 | 22       | 25,498 | None exists                     |

Each solve takes well under a second. One 41-person party found has friends
at distances 1, 5, 8, 12, 13, 14, 17, 18, 19 and 20 (saved in
[party41.txt](party41.txt) as an edge list).

The same method gives the right answers on smaller, solved cases:
circulant parties exist for (n=5, k=3) and (n=17, k=4), and none for
(n=6, k=3) and (n=18, k=4), matching R(3,3) = 6 and R(4,4) = 18.

## How the circulant encoding works

- Seat the n guests at positions 0 to n−1 around a circle. The distance
  between seats i and j is `min((j−i) mod n, (i−j) mod n)`, from 1 to n//2.
- In a circulant party, whether two people are friends depends only on
  their distance. So there is one true/false unknown per distance
  (20 unknowns for n = 41 instead of 820 for every pair).
- For each group of 5 people, the distances between its pairs must not be
  all "friends" or all "strangers". That gives two clauses per group: the
  OR of its distance variables, and the OR of their negations.
- Rotating the circle doesn't change any distance, so every group is
  equivalent to one that contains seat 0. Only those groups are generated,
  and duplicate clauses are merged with a set. For n = 41 that cuts about
  1.5 million clauses down to 16,868.

A party the solver finds is never trusted on its own: `verify_party` builds
the full friendship matrix and checks every one of the C(41,5) = 749,398
groups directly, with no solver involved.

## Why the full R(5,5) is out of reach

Without the circulant restriction, each pair of people is its own unknown.
At n = 43 that is 903 unknowns and about 1.9 million clauses (two per group
of 5), and the search space has no symmetry to exploit. Proving that no
43-person party exists would settle R(5,5) = 43, and that is still an open
problem. The circulant search is tiny by comparison, which is why it runs in
a fraction of a second.

## Going further

### Proof certificates for "none exists"

"The solver says UNSAT" is only as trustworthy as the solver. With
`--proof DIR`, CaDiCaL also writes a **DRAT proof** for each size with no
party: a step-by-step list of the clauses it learned, ending in the empty
clause (a contradiction). [drat_check.py](drat_check.py) is a short,
independent checker that replays every step with unit propagation and
accepts the proof only if each step really follows from the ones before.

| n  | Proof steps (lemmas) | Checked by drat_check.py |
|----|----------------------|--------------------------|
| 42 | 3,283                | Verified                 |
| 43 | 6,682                | Verified                 |
| 44 | 7,166                | Verified                 |
| 45 | 6,334                | Verified                 |

The tests also make sure the checker rejects bad proofs: a "proof" that
jumps straight to the empty clause, and a proof applied to the n = 41
formula (which has a solution, so no valid proof can exist).

The `.cnf` and `.drat` files use the standard formats, so they can also be
checked with [drat-trim](https://github.com/marijnheule/drat-trim):

```bash
python r55_sat.py --n 42 43 44 45 --proof proofs
drat-trim proofs/n42_k5.cnf proofs/n42_k5.drat
```

(drat-trim is a C program; it was not available on the machine this was
built on, so the table above comes from `drat_check.py` only.)

### Hitting the wall on purpose: `--full`

`--full` drops the circulant shortcut and gives every pair of people its
own unknown, the way the real R(5,5) question has to be asked. The solver
runs in a separate process and is stopped at `--time-limit` seconds.

| n  | Unknowns | Rules     | Encoding | CaDiCaL, 5-minute limit |
|----|----------|-----------|----------|-------------------------|
| 41 | 820      | 1,498,796 | 2.2s     | No answer (timed out)   |
| 42 | 861      | 1,701,336 | 2.8s     | No answer (timed out)   |

The n = 41 row is the telling one: we *know* a solution exists (the
circulant party above is one), and the circulant search finds it in 0.02s,
yet the plain encoding can't find any solution in 5 minutes. Proving that
no party of 43 exists, which would settle R(5,5), is a far harder kind of
question than this, and it is still open. (One run per size on one laptop;
a longer limit or another solver might get further.)

### Solver benchmark

`python benchmark.py` solves each size 5 times with each solver and keeps
the median (milliseconds, including loading the clauses):

| n  | Result | CaDiCaL 1.5.3 | Glucose 4 | MiniSat 2.2 |
|----|--------|---------------|-----------|-------------|
| 41 | found  | 11            | 11        | 9           |
| 42 | none   | 51            | 39        | 26          |
| 43 | none   | 78            | 57        | 54          |
| 44 | none   | 89            | 68        | 47          |
| 45 | none   | 64            | 50        | 49          |

All three agree on every answer. On problems this small, MiniSat is
slightly fastest: with only 20–22 unknowns the run is mostly setup, and
CaDiCaL's extra techniques only pay off on much harder problems. Times will
differ on other machines.

### Picture of the 41-person party

`python draw_party.py party41.txt party41.png` draws everyone on a circle
with a line between each pair of friends. Because the party is circulant,
the picture looks the same after any rotation.

![41-person circulant party](party41.png)

## Run it

### The visual app (no Python needed)

[app/](app/) is an installable web app (a PWA) with the same method,
rewritten in JavaScript: run the search and watch the results fill in,
see each party drawn on a circle, and build your own party to check. A
failing group is drawn in red. It has its own small DPLL SAT solver, so it
runs fully offline, and `node app/test_ramsey.js` checks that it gives the
same answers as the Python version (same rule counts, same results, same
749,398 groups).

To open it locally, serve the folder and visit the address it prints:

```bash
python -m http.server 8770 --directory app     # then open http://localhost:8770
```

To **install it as an app**, open it in Chrome or Edge and click
**Install app** on the page (or the install icon in the address bar). It
then gets its own window and Start-menu entry, and works offline. If the
repo is published with GitHub Pages (Settings → Pages → branch `main`,
folder `/`), the app is at `https://<user>.github.io/r55-sat/app/`.

### The Python program

Requires Python 3.9+.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python r55_sat.py                         # n = 41..45, k = 5
python r55_sat.py --k 4 --n 17 18         # sanity check on R(4,4) = 18
python r55_sat.py --save party41.txt      # write the 41-person party
python r55_sat.py --n 42 43 44 45 --proof proofs   # DRAT proofs + check
python r55_sat.py --full --n 42 --time-limit 300   # no symmetry: hits the wall
python benchmark.py                       # CaDiCaL vs Glucose vs MiniSat
python draw_party.py party41.txt party41.png
python -m pytest -q                       # 13 tests (7 core + 6 extras)
```

Options: `--k` group size (default 5), `--n` party sizes (default 41–45),
`--solver` PySAT solver name (default `cadical153`), `--save FILE` edge list
of the largest working party, `--proof DIR` write and check DRAT proofs,
`--full` use the encoding with no symmetry, `--time-limit` seconds per size
for `--full` (default 60).

Files: [r55_sat.py](r55_sat.py) (the program),
[drat_check.py](drat_check.py) (proof checker),
[benchmark.py](benchmark.py), [draw_party.py](draw_party.py),
[tests/](tests/), and the web app in [app/](app/).

## What I learned

- How to turn a combinatorics question into CNF clauses a SAT solver can use.
- How symmetry (rotations of the circle) shrinks a problem by orders of
  magnitude: 820 unknowns → 20, ~1.5 million clauses → 16,868.
- Why solver output should be checked independently: a brute-force verifier
  is slow but simple enough to trust.
- That "UNSAT" answers are proofs too: the solver shows that no circulant
  party of 42–45 exists, not just that it couldn't find one.
- Testing against known answers (R(3,3), R(4,4)) to catch encoding bugs.
- That an UNSAT answer can come with a certificate (a DRAT proof) that a
  much simpler program can check, so you don't have to trust the solver.
- How fast the problem blows up without symmetry: the same question that
  takes 0.05s with 21 unknowns doesn't finish with 861.
- A Python concurrency lesson: `multiprocessing.Queue` sends from a
  background thread, which never ran while the solver held the GIL, so the
  child's messages got stuck. A `Pipe` sends straight away.

## References

- G. Exoo (1989). A lower bound for R(5,5). *Journal of Graph Theory* 13(1):
  97–98. Shows R(5,5) ≥ 43.
- V. Angeltveit and B. D. McKay (2024). R(5,5) ≤ 46.
  [arXiv:2409.15709](https://arxiv.org/abs/2409.15709)
- PySAT: https://pysathq.github.io/

## Credit

Built by Emmanuel Adu, BSc Computer Science, University of Roehampton.
MIT licence, see [LICENSE](LICENSE).
