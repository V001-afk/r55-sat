// Checks the app's JavaScript engine gives the same answers as r55_sat.py.
// Run with: node app/test_ramsey.js
"use strict";
const assert = require("assert");
const R = require("./ramsey.js");

let passed = 0;
function test(name, fn) {
  const t = Date.now();
  fn();
  passed++;
  console.log(`ok  ${name} (${Date.now() - t} ms)`);
}

// Same rule counts and answers as the Python table.
const expected = { 41: [16868, true], 42: [18122, false], 43: [20874, false],
                   44: [22462, false], 45: [25498, false] };
for (const [n, [rules, sat]] of Object.entries(expected)) {
  test(`n=${n}: ${rules} rules, ${sat ? "found" : "none exists"}`, () => {
    const cnf = R.circulantClauses(+n, 5);
    assert.strictEqual(cnf.count, rules);
    const res = R.solve(cnf, Math.floor(n / 2));
    assert.strictEqual(res.sat, sat);
    if (sat) assert.strictEqual(R.verifyParty(+n, 5, res.friends).checked, 749398);
  });
}

test("known small cases: R(3,3)=6, R(4,4)=18", () => {
  for (const [n, k, sat] of [[5, 3, true], [6, 3, false], [17, 4, true], [18, 4, false]]) {
    const res = R.solve(R.circulantClauses(n, k), Math.floor(n / 2));
    assert.strictEqual(res.sat, sat, `n=${n} k=${k}`);
    if (sat) assert.ok(R.verifyParty(n, k, res.friends).ok);
  }
});

test("checker rejects distances [1,2,3] at n=41", () => {
  const r = R.verifyParty(41, 5, [1, 2, 3]);
  assert.strictEqual(r.ok, false);
  assert.deepStrictEqual(r.badGroup, [0, 4, 8, 12, 16]);   // same as Python
  assert.strictEqual(r.kind, "strangers");
});

test("the spec's example party passes", () => {
  assert.ok(R.verifyParty(41, 5, [1, 5, 8, 12, 13, 14, 17, 18, 19, 20]).ok);
});

console.log(`\n${passed} passed`);
