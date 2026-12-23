// L'API en Go, avec la seule bibliothèque standard.
package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"syscall"
	"time"
)

type item struct {
	SKU      string `json:"sku"`
	Quantity int    `json:"quantity"`
	Price    *int   `json:"price_cents"` // un pointeur, pour distinguer zéro de l'absence
}

type order struct {
	Customer string `json:"customer"`
	Items    []item `json:"items"`
}

func (o order) valid() bool {
	if o.Customer == "" || len(o.Customer) > 64 || len(o.Items) == 0 || len(o.Items) > 100 {
		return false
	}
	for _, it := range o.Items {
		if it.SKU == "" || it.Quantity < 1 || it.Quantity > 1000 ||
			it.Price == nil || *it.Price < 0 || *it.Price > 1_000_000 {
			return false
		}
	}
	return true
}

type receipt struct {
	Customer string `json:"customer"`
	Count    int    `json:"count"`
	Total    int    `json:"total_cents"`
}

type product struct {
	ID    string `json:"id"`
	Name  string `json:"name"`
	Price int    `json:"price_cents"`
	Taxed int    `json:"price_with_tax_cents"`
}

var (
	upstream = os.Getenv("FB_UPSTREAM")
	client   = &http.Client{
		Timeout: 30 * time.Second,
		// Par défaut, Go ne garde que 2 connexions ouvertes par serveur.
		Transport: &http.Transport{MaxIdleConns: 512, MaxIdleConnsPerHost: 512},
	}
)

func createOrder(w http.ResponseWriter, r *http.Request) {
	var o order
	if err := json.NewDecoder(r.Body).Decode(&o); err != nil || !o.valid() {
		reply(w, http.StatusBadRequest, map[string]string{"error": "invalid order"})
		return
	}
	answer := receipt{Customer: o.Customer}
	for _, it := range o.Items {
		answer.Count += it.Quantity
		answer.Total += it.Quantity * *it.Price
	}
	reply(w, http.StatusCreated, answer)
}

func readProduct(w http.ResponseWriter, r *http.Request) {
	request, err := http.NewRequestWithContext(r.Context(), "GET", upstream+"/products/"+url.PathEscape(r.PathValue("id")), nil)
	if err != nil {
		reply(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
		return
	}
	response, err := client.Do(request)
	if err != nil {
		reply(w, http.StatusBadGateway, map[string]string{"error": "upstream unreachable"})
		return
	}
	defer response.Body.Close()
	var p product
	if err := json.NewDecoder(response.Body).Decode(&p); err != nil || response.StatusCode != http.StatusOK {
		reply(w, http.StatusBadGateway, map[string]string{"error": "bad upstream answer"})
		return
	}
	p.Taxed = p.Price * 6 / 5
	reply(w, http.StatusOK, p)
}

func reply(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(body)
}

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		reply(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	mux.HandleFunc("POST /orders", createOrder)
	mux.HandleFunc("GET /products/{id}", readProduct)
	server := &http.Server{Addr: ":8000", Handler: mux, ReadHeaderTimeout: 60 * time.Second}

	stop, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	defer cancel()
	go func() {
		if err := server.ListenAndServe(); err != http.ErrServerClosed {
			log.Fatal(err)
		}
	}()
	<-stop.Done()
	// Finit les requêtes en cours avant de partir.
	if err := server.Shutdown(context.Background()); err != nil {
		log.Print(err)
	}
}
