package main

// Les requêtes envoyées, et la bonne réponse à chacune.

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math/rand/v2"
)

type item struct {
	SKU      string `json:"sku"`
	Quantity int    `json:"quantity"`
	Price    int    `json:"price_cents"`
}

type order struct {
	Customer string `json:"customer"`
	Items    []item `json:"items"`
}

type product struct {
	ID    string `json:"id"`
	Name  string `json:"name"`
	Price int    `json:"price_cents"`
}

// request est prête à partir sur le réseau. `right` contrôle la réponse.
type request struct {
	wire  []byte
	right func(status int, body []byte) bool
}

func newOrder() request {
	sent := order{Customer: fmt.Sprintf("c-%d", rand.IntN(1_000_000))}
	count, total := 0, 0
	for range 1 + rand.IntN(5) {
		it := item{fmt.Sprintf("sku-%d", rand.IntN(10_000)), 1 + rand.IntN(20), 5 * rand.IntN(20_000)}
		sent.Items = append(sent.Items, it)
		count += it.Quantity
		total += it.Quantity * it.Price
	}
	body, _ := json.Marshal(sent)
	return request{post(body), func(status int, body []byte) bool {
		var got struct {
			Customer string `json:"customer"`
			Count    int    `json:"count"`
			Total    int    `json:"total_cents"`
		}
		return status == 201 && json.Unmarshal(body, &got) == nil &&
			got.Customer == sent.Customer && got.Count == count && got.Total == total
	}}
}

// newProduct demande un produit que le service doit aller chercher chez la dépendance.
// Le préfixe de l'identifiant décide du temps qu'elle met à répondre.
func newProduct(prefix string) request {
	want := describe(fmt.Sprintf("%s-%016x", prefix, rand.Uint64()))
	wire := fmt.Appendf(nil, "GET /products/%s HTTP/1.1\r\nHost: service\r\nAccept: application/json\r\n\r\n", want.ID)
	return request{wire, func(status int, body []byte) bool {
		var got struct {
			product
			Taxed int `json:"price_with_tax_cents"`
		}
		return status == 200 && json.Unmarshal(body, &got) == nil &&
			got.product == want && got.Taxed == want.Price/5*6
	}}
}

// describe calcule un produit à partir d'un secret : le service ne peut pas l'inventer.
func describe(id string) product {
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(id))
	price := 5 * (1 + int(binary.BigEndian.Uint32(mac.Sum(nil))%20_000))
	return product{id, "Product " + id, price}
}

// Tout ce qu'une API doit refuser avec une erreur 4xx. Les cas discutables, comme un nombre
// écrit entre guillemets, n'y sont pas : certaines technos les convertissent volontairement.
var invalid = []string{
	``,
	`{`,
	`not json`,
	`[]`,
	`null`,
	`{}`,
	`{"customer":"c-1"}`,
	`{"customer":"c-1","items":[]}`,
	`{"customer":"c-1","items":"sku-1"}`,
	`{"customer":"","items":[{"sku":"sku-1","quantity":1,"price_cents":100}]}`,
	`{"customer":null,"items":[{"sku":"sku-1","quantity":1,"price_cents":100}]}`,
	`{"customer":"c-1","items":[null]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":0,"price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":-3,"price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":1001,"price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":"many","price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":1.5,"price_cents":100}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":1,"price_cents":-1}]}`,
	`{"customer":"c-1","items":[{"sku":"sku-1","quantity":1,"price_cents":99999999999999999999}]}`,
}

func post(body []byte) []byte {
	head := fmt.Sprintf("POST /orders HTTP/1.1\r\nHost: service\r\nAccept: application/json\r\n"+
		"Content-Type: application/json\r\nContent-Length: %d\r\n\r\n", len(body))
	return append([]byte(head), body...)
}
