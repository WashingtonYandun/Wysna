const limit = 100000;
const flags = new Uint8Array(limit + 1);
let count = 0, sumLo = 0;
for (let rep = 0; rep < 20; rep++) {
  flags.fill(1);
  flags[0] = 0; flags[1] = 0;
  for (let p = 2; p * p <= limit; p++) {
    if (flags[p] === 1) {
      for (let m = p * p; m <= limit; m += p) flags[m] = 0;
    }
  }
  count = 0; sumLo = 0;
  for (let k = 2; k <= limit; k++) {
    if (flags[k] === 1) { count++; sumLo = (sumLo + k) % 1000000007; }
  }
}
console.log(`${count} ${sumLo}`);
