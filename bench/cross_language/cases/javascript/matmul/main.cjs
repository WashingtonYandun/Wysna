const n = process.argv.length > 2 ? parseInt(process.argv[2], 10) : 128;
const nn = n * n;
const a = new Float64Array(nn), b = new Float64Array(nn), c = new Float64Array(nn);
for (let i = 0; i < n; i++) {
  for (let j = 0; j < n; j++) {
    a[i * n + j] = ((i * 31 + j * 17) % 100) / 100.0;
    b[i * n + j] = ((i * 13 + j * 29) % 100) / 100.0;
  }
}
for (let i = 0; i < n; i++) {
  const row = i * n;
  for (let k = 0; k < n; k++) {
    const aik = a[row + k], krow = k * n;
    for (let j = 0; j < n; j++) c[row + j] += aik * b[krow + j];
  }
}
let trace = 0, total = 0;
for (let i = 0; i < n; i++) trace += c[i * n + i];
for (let i = 0; i < nn; i++) total += c[i];
console.log(`${Math.round(trace * 1000.0)} ${Math.round(total * 10.0)}`);
