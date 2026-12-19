/* ramsey.js - the maths engine of the app (no UI code here).
 *
 * Same method as r55_sat.py, rewritten in JavaScript so it runs in a browser:
 *   1. circulantClauses(n, k): the circulant SAT encoding (groups with seat 0,
 *      duplicates merged).
 *   2. solve(clauses, m): a small DPLL SAT solver with unit propagation.
 *   3. verifyParty(n, k, friends): brute-force check of every k-group,
 *      completely separate from the solver.
 *
 * Variables are friend distances 1..m (m = floor(n/2) <= 30), so a whole
 * assignment fits in one 32-bit number: bit d-1 is distance d. That makes
 * the solver short and fast.
 *
 * Works in a Web Worker (importScripts) and in Node (require) for tests.
 */
(function (root) {
  "use strict";

  /** Circular distance between seats i and j in a circle of n (1..n/2). */
  function dist(i, j, n) {
    const a = (((j - i) % n) + n) % n;
    return Math.min(a, n - a);
  }

  /** Call fn(group) for every increasing k-subset of [lo, n). */
  function forEachCombination(lo, n, k, fn) {
    const c = [];
    (function rec(start) {
      if (c.length === k) { fn(c); return; }
      for (let x = start; x <= n - (k - c.length); x++) {
        c.push(x); rec(x + 1); c.pop();
      }
    })(lo);
  }

  /**
   * Circulant encoding. Returns {pos, neg, count}: clause i is
   * "OR of distances in pos[i]" or "OR of NOT distances in neg[i]",
   * stored as bitmasks. For each group containing seat 0 we add two
   * clauses: its distances are not all strangers / not all friends.
   */
  function circulantClauses(n, k) {
    const seen = new Set();
    forEachCombination(1, n, k - 1, (rest) => {
      const group = [0].concat(rest);
      let mask = 0;
      for (let a = 0; a < k; a++)
        for (let b = a + 1; b < k; b++)
          mask |= 1 << (dist(group[a], group[b], n) - 1);
      seen.add(mask >>> 0);              // a Set merges duplicate clauses
    });
    const masks = Array.from(seen);
    const count = masks.length * 2;
    const pos = new Uint32Array(count), neg = new Uint32Array(count);
    masks.forEach((m, i) => { pos[2 * i] = m; neg[2 * i + 1] = m; });
    return { pos, neg, count };
  }

  function popcount(x) {
    x = x - ((x >>> 1) & 0x55555555);
    x = (x & 0x33333333) + ((x >>> 2) & 0x33333333);
    return (((x + (x >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
  }

  /**
   * DPLL SAT solver. m = number of variables (<= 30).
   * Returns {sat, friends, nodes}. friends = distances set to true.
   * onProgress(nodes) is called every 2000 search nodes.
   */
  function solve(cnf, m, onProgress) {
    const { pos, neg, count } = cnf;
    const all = m === 32 ? 0xffffffff : ((1 << m) - 1) >>> 0;
    let nodes = 0;

    // Unit propagation. assigned/value are bitmasks. Returns the new
    // [assigned, value] or null on a conflict (a clause with every
    // literal false).
    function propagate(assigned, value) {
      let changed = true;
      while (changed) {
        changed = false;
        for (let i = 0; i < count; i++) {
          const p = pos[i], q = neg[i];
          if ((p & assigned & value) || (q & assigned & ~value)) continue;
          const free = (p | q) & ~assigned;
          if (free === 0) return null;                  // clause is false
          if ((free & (free - 1)) === 0) {              // exactly one left
            assigned |= free;
            if (free & p) value |= free;                // make it true
            changed = true;
          }
        }
      }
      return [assigned >>> 0, value >>> 0];
    }

    // Branch on the unassigned variable that appears in the most clauses
    // that are not yet satisfied (a simple, standard heuristic).
    function pickVar(assigned, value) {
      const score = new Array(m).fill(0);
      for (let i = 0; i < count; i++) {
        const p = pos[i], q = neg[i];
        if ((p & assigned & value) || (q & assigned & ~value)) continue;
        let free = (p | q) & ~assigned;
        const w = 1 / popcount(free);                   // short clauses count more
        while (free) {
          const bit = free & -free;
          score[31 - Math.clz32(bit)] += w;
          free &= free - 1;
        }
      }
      let best = -1;
      for (let v = 0; v < m; v++)
        if (!(assigned & (1 << v)) && (best < 0 || score[v] > score[best])) best = v;
      return best;
    }

    function search(assigned, value) {
      nodes++;
      if (onProgress && nodes % 2000 === 0) onProgress(nodes);
      const r = propagate(assigned, value);
      if (!r) return null;
      [assigned, value] = r;
      if (assigned === all) return value;
      const v = pickVar(assigned, value);
      const bit = 1 << v;
      const a = (assigned | bit) >>> 0;
      return search(a, (value | bit) >>> 0) ?? search(a, value);
    }

    const value = search(0, 0);
    if (value === null) return { sat: false, friends: null, nodes };
    const friends = [];
    for (let d = 1; d <= m; d++) if (value & (1 << (d - 1))) friends.push(d);
    return { sat: true, friends, nodes };
  }

  /**
   * Brute-force check, no solver. Builds the full n x n friendship table
   * and looks at every k-group. Returns {ok, checked, badGroup, kind}.
   */
  function verifyParty(n, k, friends, onProgress) {
    const isFriend = new Uint8Array(n + 1);
    friends.forEach((d) => { isFriend[d] = 1; });
    const adj = [];
    for (let i = 0; i < n; i++) {
      adj.push(new Uint8Array(n));
      for (let j = 0; j < n; j++) adj[i][j] = i !== j && isFriend[dist(i, j, n)];
    }
    let checked = 0, bad = null, kind = null;
    try {
      forEachCombination(0, n, k, (g) => {
        let f = 0, total = 0;
        for (let a = 0; a < k; a++)
          for (let b = a + 1; b < k; b++) { f += adj[g[a]][g[b]]; total++; }
        if (f === total || f === 0) {
          bad = g.slice(); kind = f ? "friends" : "strangers";
          throw bad;                                   // stop at first bad group
        }
        checked++;
        if (onProgress && checked % 50000 === 0) onProgress(checked);
      });
    } catch (e) {
      if (e !== bad) throw e;
    }
    return { ok: bad === null, checked, badGroup: bad, kind };
  }

  /** Number of k-subsets of n (exact for the sizes used here). */
  function choose(n, k) {
    let r = 1;
    for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i;
    return Math.round(r);
  }

  const api = { dist, circulantClauses, solve, verifyParty, choose };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Ramsey = api;
})(typeof self !== "undefined" ? self : this);
