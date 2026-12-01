package main

import (
	"fmt"
	"os"
	"strconv"
)

type snode struct{ children []*snode }

func buildTree(depth int, seed *uint32) *snode {
	*seed = (*seed*1309 + 13849) & 65535
	if depth <= 0 { return &snode{} }
	kids := make([]*snode, 4)
	for i := 0; i < 4; i++ { kids[i] = buildTree(depth-1, seed) }
	return &snode{children: kids}
}

func countTree(n *snode) int64 {
	var total int64 = 1
	for _, c := range n.children { total += countTree(c) }
	return total
}

func main() {
	depth, rounds := 7, 5
	if len(os.Args) > 1 { if v, err := strconv.Atoi(os.Args[1]); err == nil { depth = v } }
	if len(os.Args) > 2 { if v, err := strconv.Atoi(os.Args[2]); err == nil { rounds = v } }
	var seed uint32 = 74755
	var total int64
	for r := 0; r < rounds; r++ { total += countTree(buildTree(depth, &seed)) }
	fmt.Println(total)
}
