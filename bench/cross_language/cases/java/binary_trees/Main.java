public final class Main {
    static final class Node {
        Node left, right;
        Node(Node left, Node right) { this.left = left; this.right = right; }
    }
    static Node makeTree(int depth) {
        return depth > 0 ? new Node(makeTree(depth - 1), makeTree(depth - 1)) : new Node(null, null);
    }
    static long checkTree(Node n) {
        return n.left == null ? 1 : 1 + checkTree(n.left) + checkTree(n.right);
    }
    public static void main(String[] args) {
        int maxDepth = args.length > 0 ? Integer.parseInt(args[0]) : 14;
        int minDepth = 4;
        Node longLived = makeTree(maxDepth);
        long total = 0;
        for (int depth = minDepth; depth <= maxDepth; depth += 2) {
            int iterations = 1 << (maxDepth - depth + minDepth);
            for (int i = 0; i < iterations; i++) total += checkTree(makeTree(depth));
        }
        System.out.println(checkTree(longLived) + " " + total);
    }
}
