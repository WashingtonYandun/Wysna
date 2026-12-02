public final class Main {
    public static void main(String[] args) {
        int size = args.length > 0 ? Integer.parseInt(args[0]) : 400;
        double inv = 1.0 / size;
        long inside = 0, weighted = 0;
        for (int y = 0; y < size; y++) {
            double ci = 2.0 * y * inv - 1.0;
            for (int x = 0; x < size; x++) {
                double cr = 2.0 * x * inv - 1.5;
                double zr = 0.0, zi = 0.0;
                boolean escaped = false;
                for (int it = 0; it < 50; it++) {
                    double zr2 = zr * zr, zi2 = zi * zi;
                    if (zr2 + zi2 > 4.0) { escaped = true; break; }
                    zi = 2.0 * zr * zi + ci;
                    zr = zr2 - zi2 + cr;
                }
                if (!escaped) {
                    inside++;
                    weighted = (weighted + (long)y * size + x + 1) % 1000000007L;
                }
            }
        }
        System.out.println(inside + " " + weighted);
    }
}
