import java.util.ArrayList;

public final class Main {
    static int seed = 74755;
    static final class SNode {
        ArrayList<SNode> children;
        SNode(ArrayList<SNode> children) { this.children = children; }
    }
    static SNode buildTree(int depth) {
        seed = (seed * 1309 + 13849) & 65535;
        if (depth <= 0) return new SNode(new ArrayList<>(0));
        ArrayList<SNode> kids = new ArrayList<>(4);
        for (int i = 0; i < 4; i++) kids.add(buildTree(depth - 1));
        return new SNode(kids);
    }
    static long countTree(SNode n) {
        long total = 1;
        for (int i = 0; i < n.children.size(); i++) total += countTree(n.children.get(i));
        return total;
    }
    public static void main(String[] args) {
        int depth = args.length > 0 ? Integer.parseInt(args[0]) : 7;
        int rounds = args.length > 1 ? Integer.parseInt(args[1]) : 5;
        long total = 0;
        for (int r = 0; r < rounds; r++) total += countTree(buildTree(depth));
        System.out.println(total);
    }
}
