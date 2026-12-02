class Node { constructor(left = null, right = null) { this.left = left; this.right = right; } }
function makeTree(d) { return d > 0 ? new Node(makeTree(d - 1), makeTree(d - 1)) : new Node(); }
function checkTree(n) { return n.left === null ? 1 : 1 + checkTree(n.left) + checkTree(n.right); }
const maxDepth = process.argv.length > 2 ? parseInt(process.argv[2], 10) : 14;
const minDepth = 4;
const longLived = makeTree(maxDepth);
let total = 0;
for (let depth = minDepth; depth <= maxDepth; depth += 2) {
  const iterations = 1 << (maxDepth - depth + minDepth);
  for (let i = 0; i < iterations; i++) total += checkTree(makeTree(depth));
}
console.log(`${checkTree(longLived)} ${total}`);
