#include <math.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 128;
    size_t nn = (size_t)n * (size_t)n;
    double *a = (double *)malloc(nn * sizeof(double));
    double *b = (double *)malloc(nn * sizeof(double));
    double *c = (double *)calloc(nn, sizeof(double));
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            a[i * n + j] = (double)((i * 31 + j * 17) % 100) / 100.0;
            b[i * n + j] = (double)((i * 13 + j * 29) % 100) / 100.0;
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
    for (size_t i = 0; i < nn; i++) total += c[i];
    free(a); free(b); free(c);
    printf("%lld %lld\n", llround(trace * 1000.0), llround(total * 10.0));
    return 0;
}
