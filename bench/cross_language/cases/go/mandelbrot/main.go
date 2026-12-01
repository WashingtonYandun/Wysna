package main

import (
	"fmt"
	"os"
	"strconv"
)

func main() {
	size := 400
	if len(os.Args) > 1 {
		if v, err := strconv.Atoi(os.Args[1]); err == nil { size = v }
	}
	inv := 1.0 / float64(size)
	var inside, weighted int64
	for y := 0; y < size; y++ {
		ci := 2.0*float64(y)*inv - 1.0
		for x := 0; x < size; x++ {
			cr := 2.0*float64(x)*inv - 1.5
			var zr, zi float64
			escaped := false
			for it := 0; it < 50; it++ {
				zr2, zi2 := zr*zr, zi*zi
				if zr2+zi2 > 4.0 { escaped = true; break }
				zi = 2.0*zr*zi + ci
				zr = zr2 - zi2 + cr
			}
			if !escaped {
				inside++
				weighted = (weighted + int64(y*size+x+1)) % 1000000007
			}
		}
	}
	fmt.Printf("%d %d\n", inside, weighted)
}
