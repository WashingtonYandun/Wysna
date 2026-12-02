package main

import "fmt"

func main() {
	const limit = 100000
	flags := make([]byte, limit+1)
	var count, sumLo int64
	for rep := 0; rep < 20; rep++ {
		for i := 0; i <= limit; i++ { flags[i] = 1 }
		flags[0], flags[1] = 0, 0
		for p := 2; p*p <= limit; p++ {
			if flags[p] == 1 {
				for m := p * p; m <= limit; m += p { flags[m] = 0 }
			}
		}
		count, sumLo = 0, 0
		for k := 2; k <= limit; k++ {
			if flags[k] == 1 {
				count++
				sumLo = (sumLo + int64(k)) % 1000000007
			}
		}
	}
	fmt.Printf("%d %d\n", count, sumLo)
}
