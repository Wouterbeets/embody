package main

import (
	"flag"
	"fmt"
	"os"

	"github.com/wouterbeets/embody/bench/hydra"
)

func main() {
	n := flag.Int("organs", 16, "")
	seed := flag.Uint64("seed", 31, "")
	hidden := flag.Bool("tier2", false, "")
	batch := flag.Bool("batch", false, "")
	limit := flag.Int("ticks", 3200, "")
	flag.Parse()
	if err := hydra.ServeHH(os.Stdin, os.Stdout, *n, *seed, *hidden, *batch, *limit); err != nil {
		fmt.Fprintln(os.Stderr, "hydra-serve:", err)
		os.Exit(1)
	}
}
