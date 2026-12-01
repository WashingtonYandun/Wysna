#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t b64_encode(const unsigned char *in, size_t len, char *out) {
    size_t j = 0;
    for (size_t i = 0; i < len; i += 3) {
        unsigned int a = in[i];
        unsigned int b = (i + 1 < len) ? in[i + 1] : 0;
        unsigned int c = (i + 2 < len) ? in[i + 2] : 0;
        unsigned int v = (a << 16) | (b << 8) | c;
        out[j++] = B64[(v >> 18) & 63];
        out[j++] = B64[(v >> 12) & 63];
        out[j++] = (i + 1 < len) ? B64[(v >> 6) & 63] : '=';
        out[j++] = (i + 2 < len) ? B64[v & 63] : '=';
    }
    out[j] = '\0';
    return j;
}

static size_t b64_decode(const char *in, size_t len, unsigned char *out, const int *dec_tab) {
    size_t j = 0;
    for (size_t i = 0; i < len; i += 4) {
        int v0 = dec_tab[(unsigned char)in[i]];
        int v1 = dec_tab[(unsigned char)in[i + 1]];
        int v2 = in[i + 2] == '=' ? 0 : dec_tab[(unsigned char)in[i + 2]];
        int v3 = in[i + 3] == '=' ? 0 : dec_tab[(unsigned char)in[i + 3]];
        unsigned int v = ((unsigned int)v0 << 18) | ((unsigned int)v1 << 12) | ((unsigned int)v2 << 6) | (unsigned int)v3;
        out[j++] = (unsigned char)((v >> 16) & 255);
        if (in[i + 2] != '=') out[j++] = (unsigned char)((v >> 8) & 255);
        if (in[i + 3] != '=') out[j++] = (unsigned char)(v & 255);
    }
    return j;
}

int main(void) {
    const size_t n = 16384;
    int dec_tab[256];
    for (int i = 0; i < 256; i++) dec_tab[i] = -1;
    for (int i = 0; i < 64; i++) dec_tab[(unsigned char)B64[i]] = i;
    unsigned char *src = (unsigned char *)malloc(n);
    unsigned char *dec = (unsigned char *)malloc(n + 4);
    char *enc = (char *)malloc(((n + 2) / 3) * 4 + 4);
    for (size_t i = 0; i < n; i++) src[i] = (unsigned char)((i * 73 + 19) % 256);
    long long total_enc = 0, total_sum = 0;
    for (int r = 0; r < 40; r++) {
        size_t elen = b64_encode(src, n, enc);
        total_enc += (long long)elen;
        size_t dlen = b64_decode(enc, elen, dec, dec_tab);
        for (size_t i = 0; i < dlen; i++) total_sum += dec[i];
    }
    free(src); free(dec); free(enc);
    printf("%lld %lld\n", total_enc, total_sum);
    return 0;
}
