"""Draw a saved party (edge list from r55_sat.py --save) as a circle graph.

Usage: python draw_party.py party41.txt party41.png
"""

from __future__ import annotations

import math
import sys
from typing import List, Tuple

import matplotlib
matplotlib.use("Agg")                      # write a file, no window needed
import matplotlib.pyplot as plt


def read_edges(path: str) -> Tuple[int, List[Tuple[int, int]], str]:
    """Read 'i j' lines, skipping '#' comments.

    Returns (number of people, friend pairs, friend-distance comment line).
    """
    edges: List[Tuple[int, int]] = []
    distances = ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# friend distances:"):
                distances = line.split(":", 1)[1].strip()
            if line.startswith("#") or not line.strip():
                continue
            i, j = map(int, line.split())
            edges.append((i, j))
    n = max(max(e) for e in edges) + 1
    return n, edges, distances


def draw(n: int, edges: List[Tuple[int, int]], distances: str, out: str) -> None:
    """Place people on a circle and draw a line between each pair of friends."""
    pos = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))
           for i in range(n)]
    fig, ax = plt.subplots(figsize=(8, 8))
    for i, j in edges:
        ax.plot([pos[i][0], pos[j][0]], [pos[i][1], pos[j][1]],
                color="#2a6fdb", linewidth=0.4, alpha=0.6)
    xs, ys = zip(*pos)
    ax.scatter(xs, ys, s=60, color="#222222", zorder=3)
    for i, (x, y) in enumerate(pos):
        ax.text(1.09 * x, 1.09 * y, str(i), ha="center", va="center", fontsize=7)
    ax.set_title(f"{n}-person circulant party: {len(edges)} friend pairs, "
                 f"no 5 mutual friends or strangers\n"
                 f"friends at distances {distances}", fontsize=10)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=150)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python draw_party.py party41.txt party41.png")
    draw(*read_edges(sys.argv[1]), sys.argv[2])
    print(f"wrote {sys.argv[2]}")
