# r55-sat

Python project: SAT-based lower bounds for the Ramsey number R(5,5). Full spec in SPEC.md.

## Rules
- Python 3.9+, PySAT (python-sat) with the cadical153 solver, pytest.
- Run `python r55_sat.py` and `python -m pytest -q` after every change.
- Any party the solver finds must be re-checked by brute force without the solver.
- Keep code readable for a student: docstrings, type hints, short functions.
- Results reproduce known bounds (43 <= R(5,5) <= 46); never describe them as new.
- Don't commit or push to GitHub unless I ask.
