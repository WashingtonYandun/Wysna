const size = process.argv.length > 2 ? parseInt(process.argv[2], 10) : 400;
const inv = 1.0 / size;
let inside = 0, weighted = 0;
for (let y = 0; y < size; y++) {
  const ci = 2.0 * y * inv - 1.0;
  for (let x = 0; x < size; x++) {
    const cr = 2.0 * x * inv - 1.5;
    let zr = 0, zi = 0, escaped = false;
    for (let it = 0; it < 50; it++) {
      const zr2 = zr * zr, zi2 = zi * zi;
      if (zr2 + zi2 > 4.0) { escaped = true; break; }
      zi = 2.0 * zr * zi + ci;
      zr = zr2 - zi2 + cr;
    }
    if (!escaped) {
      inside++;
      weighted = (weighted + y * size + x + 1) % 1000000007;
    }
  }
}
console.log(`${inside} ${weighted}`);
