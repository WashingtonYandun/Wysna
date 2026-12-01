package main

import (
	"encoding/base64"
	"fmt"
	"os"
)

func main() {
	src := make([]byte, 16384)
	for i := range src { src[i] = byte((i*73 + 19) % 256) }
	var totalEnc, totalSum int64
	for r := 0; r < 40; r++ {
		enc := base64.StdEncoding.EncodeToString(src)
		totalEnc += int64(len(enc))
		dec, err := base64.StdEncoding.DecodeString(enc)
		if err != nil { os.Exit(2) }
		for _, b := range dec { totalSum += int64(b) }
	}
	fmt.Printf("%d %d\n", totalEnc, totalSum)
}
