package main

import (
	"fmt"
	"os"
	"strconv"
)

type node struct{ left, right *node }

func makeTree(depth int) *node {
	if depth <= 0 { return &node{} }
	return &node{left: makeTree(depth - 1), right: makeTree(depth - 1)}
}

func checkTree(n *node) int64 {
	if n.left == nil { return 1 }
	return 1 + checkTree(n.left) + checkTree(n.right)
}

func main() {
	maxDepth := 14
	if len(os.Args) > 1 {
		if v, err := strconv.Atoi(os.Args[1]); err == nil { maxDepth = v }
	}
	minDepth := 4
	longLived := makeTree(maxDepth)
	var total int64
	for depth := minDepth; depth <= maxDepth; depth += 2 {
		iterations := 1 << (maxDepth - depth + minDepth)
		for i := 0; i < iterations; i++ {
			total += checkTree(makeTree(depth))
		}
	}
	fmt.Printf("%d %d\n", checkTree(longLived), total)
}
