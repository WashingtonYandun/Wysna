#include <stdio.h>
#include <stdlib.h>

typedef struct SNode { struct SNode **children; int count; } SNode;

static SNode *build_tree(int depth, unsigned int *seed) {
    *seed = (*seed * 1309u + 13849u) & 65535u;
    SNode *n = (SNode *)malloc(sizeof(SNode));
    if (depth <= 0) {
        n->children = NULL; n->count = 0;
        return n;
    }
    n->count = 4;
    n->children = (SNode **)malloc(4 * sizeof(SNode *));
    for (int i = 0; i < 4; i++) n->children[i] = build_tree(depth - 1, seed);
    return n;
}

static long long count_tree(const SNode *n) {
    long long total = 1;
    for (int i = 0; i < n->count; i++) total += count_tree(n->children[i]);
    return total;
}

static void free_tree(SNode *n) {
    for (int i = 0; i < n->count; i++) free_tree(n->children[i]);
    free(n->children);
    free(n);
}

int main(int argc, char **argv) {
    int depth = argc > 1 ? atoi(argv[1]) : 7;
    int rounds = argc > 2 ? atoi(argv[2]) : 5;
    unsigned int seed = 74755u;
    long long total = 0;
    for (int r = 0; r < rounds; r++) {
        SNode *t = build_tree(depth, &seed);
        total += count_tree(t);
        free_tree(t);
    }
    printf("%lld\n", total);
    return 0;
}
