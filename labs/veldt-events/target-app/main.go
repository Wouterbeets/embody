package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"veldt-events/internal/server"
	"veldt-events/internal/store"
)

func main() {
	addr := flag.String("addr", "127.0.0.1:8080", "HTTP listen address")
	home := flag.String("home", "", "path to event-log home directory (or parent dir containing home/)")
	flag.Parse()

	if *home == "" {
		fmt.Fprintln(os.Stderr, "error: -home flag is required")
		os.Exit(2)
	}

	t0 := time.Now()
	st, err := store.Open(*home)
	if err != nil {
		log.Fatalf("open event store %q: %v", *home, err)
	}
	defer st.Close()
	log.Printf("replayed event home %s (global_rev=%d) in %s", st.HomeDir(), st.GlobalRev(), time.Since(t0).Round(time.Millisecond))

	srv := &http.Server{
		Addr:    *addr,
		Handler: server.New(st),
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	go func() {
		log.Printf("listening on http://%s", *addr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("listen: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
}
