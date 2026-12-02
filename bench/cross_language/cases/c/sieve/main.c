#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    const int limit = 100000;
    unsigned char *flags = (unsigned char *)malloc((size_t)(limit + 1));
    long long count = 0, sum_lo = 0;
    for (int rep = 0; rep < 20; rep++) {
        memset(flags, 1, (size_t)(limit + 1));
        flags[0] = 0; flags[1] = 0;
        for (int p = 2; p * p <= limit; p++) {
            if (flags[p]) {
                for (int m = p * p; m <= limit; m += p) flags[m] = 0;
            }
        }
        count = 0; sum_lo = 0;
        for (int k = 2; k <= limit; k++) {
            if (flags[k]) { count++; sum_lo = (sum_lo + k) % 1000000007LL; }
        }
    }
    free(flags);
    printf("%lld %lld\n", count, sum_lo);
    return 0;
}
