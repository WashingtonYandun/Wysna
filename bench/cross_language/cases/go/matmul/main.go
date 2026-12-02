package main

import (
	"fmt"
	"math"
	"os"
	"strconv"
)

func main() {
	n := 128
	if len(os.Args) > 1 {
		if v, err := strconv.Atoi(os.Args[1]); err == nil { n = v }
	}
	nn := n * n
	a := make([]float64, nn)
	b := make([]float64, nn)
	c := make([]float64, nn)
	for i := 0; i < n; i++ {
		for j := 0; j < n; j++ {
			a[i*n+j] = float64((i*31+j*17)%100) / 100.0
			b[i*n+j] = float64((i*13+j*29)%100) / 100.0
		}
	}
	for i := 0; i < n; i++ {
		row := i * n
		for k := 0; k < n; k++ {
			aik := a[row+k]
			krow := k * n
			for j := 0; j < n; j++ { c[row+j] += aik * b[krow+j] }
		}
	}
	var trace, total float64
	for i := 0; i < n; i++ { trace += c[i*n+i] }
	for _, v := range c { total += v }
	fmt.Printf("%d %d\n", int64(math.Round(trace*1000.0)), int64(math.Round(total*10.0)))
}
