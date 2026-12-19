/* worker.js - runs the heavy maths off the page's main thread, so the
 * window stays responsive and can show live progress. */
importScripts("ramsey.js");

self.onmessage = (e) => {
  const msg = e.data;
  if (msg.type === "solve") {
    const { n, k } = msg;
    const m = Math.floor(n / 2);
    let t = performance.now();
    const cnf = Ramsey.circulantClauses(n, k);
    const encodeMs = performance.now() - t;
    self.postMessage({ type: "encoded", n, unknowns: m, rules: cnf.count });
    t = performance.now();
    const res = Ramsey.solve(cnf, m, (nodes) =>
      self.postMessage({ type: "progress", n, stage: "solve", nodes }));
    const solveMs = performance.now() - t;
    let check = null;
    if (res.sat) {
      t = performance.now();
      const total = Ramsey.choose(n, k);
      const v = Ramsey.verifyParty(n, k, res.friends, (checked) =>
        self.postMessage({ type: "progress", n, stage: "check", checked, total }));
      check = { ...v, ms: performance.now() - t };
    }
    self.postMessage({ type: "solved", n, k, unknowns: m, rules: cnf.count,
                       sat: res.sat, friends: res.friends, nodes: res.nodes,
                       encodeMs, solveMs, check });
  } else if (msg.type === "check") {
    const { n, k, friends } = msg;
    const t = performance.now();
    const v = Ramsey.verifyParty(n, k, friends);
    self.postMessage({ type: "checked", n, k, friends, ...v,
                       ms: performance.now() - t });
  }
};
