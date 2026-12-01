public final class Main {
    public static void main(String[] args) {
        int n = args.length > 0 ? Integer.parseInt(args[0]) : 128;
        int nn = n * n;
        double[] a = new double[nn], b = new double[nn], c = new double[nn];
        for (int i = 0; i < n; i++) {
            for (int j = 0; j < n; j++) {
                a[i * n + j] = ((i * 31 + j * 17) % 100) / 100.0;
                b[i * n + j] = ((i * 13 + j * 29) % 100) / 100.0;
            }
        }
        for (int i = 0; i < n; i++) {
            int row = i * n;
            for (int k = 0; k < n; k++) {
                double aik = a[row + k];
                int krow = k * n;
                for (int j = 0; j < n; j++) c[row + j] += aik * b[krow + j];
            }
        }
        double trace = 0.0, total = 0.0;
        for (int i = 0; i < n; i++) trace += c[i * n + i];
        for (int i = 0; i < nn; i++) total += c[i];
        System.out.println(Math.round(trace * 1000.0) + " " + Math.round(total * 10.0));
    }
}
