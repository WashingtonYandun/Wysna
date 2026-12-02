package main

import (
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"strconv"
)

func main() {
	if len(os.Args) < 2 { os.Exit(2) }
	f, err := os.Open(os.Args[1])
	if err != nil { os.Exit(2) }
	defer f.Close()
	r := csv.NewReader(f)
	if _, err := r.Read(); err != nil { os.Exit(2) }
	var accepted, na, eu, apac, latam int64
	for {
		rec, err := r.Read()
		if err == io.EOF { break }
		if err != nil { os.Exit(2) }
		id, _ := strconv.ParseInt(rec[0], 10, 64)
		if id > 0 && rec[4] == "true" {
			units, _ := strconv.ParseInt(rec[3], 10, 64)
			accepted++
			switch rec[1] {
			case "NA": na += units
			case "EU": eu += units
			case "APAC": apac += units
			case "LATAM": latam += units
			}
		}
	}
	fmt.Printf("%d %d %d %d %d\n", accepted, na, eu, apac, latam)
}
