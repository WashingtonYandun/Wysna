import java.util.Arrays;

public final class Main {
    public static void main(String[] args) {
        final int limit = 100000;
        byte[] flags = new byte[limit + 1];
        long count = 0, sumLo = 0;
        for (int rep = 0; rep < 20; rep++) {
            Arrays.fill(flags, (byte)1);
            flags[0] = 0; flags[1] = 0;
            for (int p = 2; p * p <= limit; p++) {
                if (flags[p] == 1) {
                    for (int m = p * p; m <= limit; m += p) flags[m] = 0;
                }
            }
            count = 0; sumLo = 0;
            for (int k = 2; k <= limit; k++) {
                if (flags[k] == 1) { count++; sumLo = (sumLo + k) % 1000000007L; }
            }
        }
        System.out.println(count + " " + sumLo);
    }
}
