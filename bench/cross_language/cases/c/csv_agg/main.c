#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    fseek(f, 0, SEEK_END);
    long fsize = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buf = (char *)malloc((size_t)fsize + 1);
    size_t read_n = fread(buf, 1, (size_t)fsize, f);
    buf[read_n] = '\0';
    fclose(f);

    long long accepted = 0, na = 0, eu = 0, apac = 0, latam = 0;
    size_t i = 0;
    while (i < read_n && buf[i] != '\n') i++;
    if (i < read_n && buf[i] == '\n') i++;
    while (i < read_n) {
        char fields[5][64];
        int fidx = 0;
        for (int k = 0; k < 5; k++) fields[k][0] = '\0';
        while (i < read_n && fidx < 5) {
            int pos = 0;
            if (buf[i] == '"') {
                i++;
                while (i < read_n) {
                    if (buf[i] == '"') {
                        if (i + 1 < read_n && buf[i + 1] == '"') {
                            if (pos < 63) fields[fidx][pos++] = '"';
                            i += 2;
                        } else { i++; break; }
                    } else {
                        if (pos < 63) fields[fidx][pos++] = buf[i];
                        i++;
                    }
                }
                while (i < read_n && buf[i] != ',' && buf[i] != '\n' && buf[i] != '\r') i++;
            } else {
                while (i < read_n && buf[i] != ',' && buf[i] != '\n' && buf[i] != '\r') {
                    if (pos < 63) fields[fidx][pos++] = buf[i];
                    i++;
                }
            }
            fields[fidx][pos] = '\0';
            fidx++;
            if (i < read_n && buf[i] == ',') { i++; continue; }
            if (i < read_n && buf[i] == '\r') i++;
            if (i < read_n && buf[i] == '\n') i++;
            break;
        }
        if (fidx == 5) {
            long id = strtol(fields[0], NULL, 10);
            if (id > 0 && strcmp(fields[4], "true") == 0) {
                long units = strtol(fields[3], NULL, 10);
                accepted++;
                if (strcmp(fields[1], "NA") == 0) na += units;
                else if (strcmp(fields[1], "EU") == 0) eu += units;
                else if (strcmp(fields[1], "APAC") == 0) apac += units;
                else if (strcmp(fields[1], "LATAM") == 0) latam += units;
            }
        }
    }
    free(buf);
    printf("%lld %lld %lld %lld %lld\n", accepted, na, eu, apac, latam);
    return 0;
}
