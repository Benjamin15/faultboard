package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// upstream est le service que l'API testée doit appeler. Il répond juste, mais jamais tout de suite.
func upstream() {
	http.HandleFunc("GET /products/{id}", func(w http.ResponseWriter, r *http.Request) {
		id := r.PathValue("id")
		delay := 50 * time.Millisecond
		switch {
		case strings.HasPrefix(id, "slow-"):
			delay = 8 * time.Second
		case strings.HasPrefix(id, "pause-"):
			delay = 2 * time.Second
		}
		select {
		case <-time.After(delay):
		case <-r.Context().Done():
			return
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(describe(id))
	})
	go func() {
		for { // prêt dès que le port répond
			if response, err := http.Get("http://127.0.0.1:9000/products/x-1"); err == nil {
				response.Body.Close()
				fmt.Println("READY")
				return
			}
			time.Sleep(20 * time.Millisecond)
		}
	}()
	panic(http.ListenAndServe(":9000", nil))
}
