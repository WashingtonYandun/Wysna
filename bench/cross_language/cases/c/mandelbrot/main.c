#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    int size = argc > 1 ? atoi(argv[1]) : 400;
    long long inside = 0, weighted = 0;
    double inv = 1.0 / (double)size;
    for (int y = 0; y < size; y++) {
        double ci = 2.0 * (double)y * inv - 1.0;
        for (int x = 0; x < size; x++) {
            double cr = 2.0 * (double)x * inv - 1.5;
            double zr = 0.0, zi = 0.0;
            int escaped = 0;
            for (int it = 0; it < 50; it++) {
                double zr2 = zr * zr, zi2 = zi * zi;
                if (zr2 + zi2 > 4.0) { escaped = 1; break; }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            if (!escaped) {
                inside++;
                weighted = (weighted + (long long)y * size + x + 1) % 1000000007LL;
            }
        }
    }
    printf("%lld %lld\n", inside, weighted);
    return 0;
}
