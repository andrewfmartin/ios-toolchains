const assert = require('node:assert/strict');
const { exercise } = require(process.argv[2]);
assert.equal(exercise(() => gc()), true);
assert.equal(exercise(() => {
  const live = new Array(2 ** 21).fill(17);
  gc();
  assert.equal(live.at(-1), 17);
}), false);
assert.equal(exercise(() => gc()), true);
