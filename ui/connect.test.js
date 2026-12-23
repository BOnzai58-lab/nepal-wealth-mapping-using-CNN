// node ui/connect.test.js
const assert = require("node:assert"), { applyWealth } = require("./connect.js");
const make = () => ({ provinces: [{ id: "1" }], districts: [{ id: "1.1" }, { id: "1.10" }],
  munis: [{ id: "1.1.1", homes: 100 }, { id: "1.1.2", homes: 300 }, { id: "1.10.1", homes: 100 }, { id: "1.10.2" }] });      // the last one is a park

let d = make();
applyWealth(d, { model: "test", values: { "1.1.1": 1, "1.1.2": -1, "1.10.1": 2, "1.10.2": 9 } });
assert.deepStrictEqual(d.districts.map((r) => r.wealth), [-0.5, 2]);        // weighted by homes; 1.10 is not part of 1.1
assert.strictEqual(d.provinces[0].wealth, 0);
assert.strictEqual(d.munis[3].wealth, undefined);                          // parks stay empty
assert.deepStrictEqual([d.state, d.model, d.covered], ["model", "test", 3]);

d = make();
applyWealth(d, { values: { "1.1.1": 0, "1.1.2": null } });
assert.deepStrictEqual([d.munis[0].wealth, d.munis[1].wealth, d.munis[2].wealth, d.districts[1].wealth, d.covered], [0, null, null, null, 1]);

for (const wrong of [null, {}, { values: [1] }, { values: {} }, { values: { "9.9": 1 } }, { values: { "1.1.1": "1" } }, { values: { "1.1.1": null } }]) {
  d = make();
  assert.throws(() => applyWealth(d, wrong), Error, JSON.stringify(wrong));
  assert.deepStrictEqual(d, make());        // a wrong answer changes nothing
}
console.log("connect: all checks passed");
