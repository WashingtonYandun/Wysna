const src = Buffer.allocUnsafe(16384);
for (let i = 0; i < 16384; i++) src[i] = (i * 73 + 19) % 256;
let totalEnc = 0, totalSum = 0;
for (let r = 0; r < 40; r++) {
  const e = src.toString("base64");
  totalEnc += e.length;
  const d = Buffer.from(e, "base64");
  for (let i = 0; i < d.length; i++) totalSum += d[i];
}
console.log(`${totalEnc} ${totalSum}`);
