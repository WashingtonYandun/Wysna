let seed = 74755;
function buildTree(d) {
  seed = (seed * 1309 + 13849) & 65535;
  return d <= 0 ? [] : [buildTree(d - 1), buildTree(d - 1), buildTree(d - 1), buildTree(d - 1)];
}
function countTree(n) {
  let total = 1;
  for (let i = 0; i < n.length; i++) total += countTree(n[i]);
  return total;
}
const depth = process.argv.length > 2 ? parseInt(process.argv[2], 10) : 7;
const rounds = process.argv.length > 3 ? parseInt(process.argv[3], 10) : 5;
let total = 0;
for (let r = 0; r < rounds; r++) total += countTree(buildTree(depth));
console.log(String(total));
