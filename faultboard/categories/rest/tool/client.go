package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"slices"
	"sync"
	"sync/atomic"
	"time"
)

// order du banc : une ligne JSON sur stdin. Chaque ordre finit par une ligne JSON sur stdout.
type command struct {
	Do          string  `json:"do"`
	What        string  `json:"what"` // "orders" ou "products"
	Connections int     `json:"connections"`
	Rate        float64 `json:"rate"`
	Seconds     float64 `json:"seconds"`
	Warmup      float64 `json:"warmup"`
	Within      float64 `json:"within"` // secondes au-delà desquelles une réponse est en retard ; 0 = peu importe
}

const patience = 10 * time.Second // au-delà, une requête est perdue

// tally compte ce que les requêtes sont devenues.
type tally struct {
	sync.Mutex
	OK       int     `json:"ok"`
	Wrong    int     `json:"wrong"`
	Lost     int     `json:"lost"`
	Late     int     `json:"late"`
	Accepted int     `json:"accepted"` // requêtes invalides acceptées
	Seconds  float64 `json:"seconds"`
	P50      float64 `json:"p50_ms"`
	P99      float64 `json:"p99_ms"`
	Done     string  `json:"done"`
	times    []time.Duration
	within   time.Duration
}

func (c command) tally() *tally {
	return &tally{within: time.Duration(c.Within * float64(time.Second))}
}

func (t *tally) add(err error, right bool, took time.Duration) {
	t.Lock()
	defer t.Unlock()
	switch {
	case err != nil:
		t.Lost++
	case !right:
		t.Wrong++
	default:
		t.OK++
		t.times = append(t.times, took)
		if t.within > 0 && took > t.within {
			t.Late++
		}
	}
}

func (t *tally) report(name string, elapsed time.Duration) {
	slices.Sort(t.times)
	if n := len(t.times); n > 0 {
		t.P50 = float64(t.times[n/2].Microseconds()) / 1000
		t.P99 = float64(t.times[min(n-1, n*99/100)].Microseconds()) / 1000
	}
	t.Done, t.Seconds = name, elapsed.Seconds()
	say(t)
}

func say(value any) {
	line, _ := json.Marshal(value)
	os.Stdout.Write(append(line, '\n'))
}

func client() {
	waitForService()
	os.Stdout.WriteString("READY\n")
	var held []*conn
	lines := bufio.NewScanner(os.Stdin)
	for lines.Scan() {
		var c command
		if err := json.Unmarshal(lines.Bytes(), &c); err != nil {
			panic(err)
		}
		switch c.Do {
		case "load":
			load(c)
		case "pace":
			pace(c)
		case "invalid":
			sendInvalid()
		case "burst":
			together(c, newOrder)
		case "inflight":
			go together(c, func() request { return newProduct("pause") })
		case "block":
			held = append(held, block(c)...)
			say(map[string]string{"done": "block"})
		default:
			panic("ordre inconnu : " + c.Do)
		}
	}
}

func waitForService() {
	probe := []byte("GET /health HTTP/1.1\r\nHost: service\r\nConnection: close\r\n\r\n")
	for {
		if c, err := dial(); err == nil {
			status, _, _, err := c.exchange(probe, time.Now().Add(2*time.Second))
			c.Close()
			if err == nil && status == 200 {
				return
			}
		}
		time.Sleep(50 * time.Millisecond)
	}
}

// pool garde les connexions ouvertes, comme le ferait un répartiteur de charge.
type pool struct{ idle chan *conn }

// send échange sur une connexion libre. Un serveur a le droit de fermer une connexion inactive :
// dans ce cas seulement, on recommence sur une neuve.
func (p *pool) send(r request, deadline time.Time) (bool, error) {
	for {
		var c *conn
		select {
		case c = <-p.idle:
		default:
			var err error
			if c, err = dial(); err != nil {
				return false, err
			}
		}
		status, body, keep, err := c.exchange(r.wire, deadline)
		if err != nil {
			c.Close()
			if errors.Is(err, errStale) {
				continue
			}
			complain(r, "perdue : "+err.Error())
			return false, err
		}
		if keep {
			select {
			case p.idle <- c:
			default:
				c.Close()
			}
		} else {
			c.Close()
		}
		return judge(r, status, body), nil
	}
}

var complaints atomic.Int32

// judge explique les premières mauvaises réponses à l'auteur, dans le journal du client.
func judge(r request, status int, body []byte) bool {
	right := r.right(status, body)
	if !right {
		complain(r, fmt.Sprintf("mauvaise réponse : %d %.300s", status, body))
	}
	return right
}

func complain(r request, problem string) {
	if complaints.Add(1) <= 20 {
		sent, _, _ := bytes.Cut(r.wire, []byte("\r\n"))
		fmt.Fprintf(os.Stderr, "%s %s : %s\n", time.Now().Format("15:04:05.000"), sent, problem)
	}
}

// ready fabrique des requêtes d'avance, pour ne pas mesurer leur fabrication.
func ready(what string) []request {
	requests := make([]request, 4096)
	for i := range requests {
		if what == "products" {
			requests[i] = newProduct("p")
		} else {
			requests[i] = newOrder()
		}
	}
	return requests
}

// visit est le nombre de requêtes qu'un client envoie avant de se reconnecter. Des connexions
// éternelles, ouvertes toutes au même instant, se répartiraient au hasard et une fois pour toutes
// entre les processus du serveur : le même serveur donnerait des débits du simple au triple.
const visit = 50

func (p *pool) leave() {
	select {
	case c := <-p.idle:
		c.Close()
	default:
	}
}

// load : chaque connexion envoie une requête dès que la précédente a reçu sa réponse.
func load(c command) {
	requests := ready(c.What)
	begin := time.Now().Add(time.Duration(c.Warmup * float64(time.Second)))
	end := begin.Add(time.Duration(c.Seconds * float64(time.Second)))
	parts := make([]tally, c.Connections)
	var group sync.WaitGroup
	for i := range parts {
		group.Go(func() {
			own := &pool{make(chan *conn, 1)}
			for n := i * 61; ; n++ {
				start := time.Now()
				if start.After(end) {
					return
				}
				if n%visit == 0 {
					own.leave()
				}
				right, err := own.send(requests[n%len(requests)], start.Add(patience))
				if now := time.Now(); err != nil || !right || (now.After(begin) && now.Before(end)) {
					parts[i].add(err, right, now.Sub(start))
				}
				if err != nil {
					time.Sleep(10 * time.Millisecond) // ne pas s'acharner sur un serveur tombé
				}
			}
		})
	}
	group.Wait()
	total := c.tally()
	for i := range parts {
		total.OK += parts[i].OK
		total.Wrong += parts[i].Wrong
		total.Lost += parts[i].Lost
		total.Late += parts[i].Late
		total.times = append(total.times, parts[i].times...)
	}
	total.report("load", end.Sub(begin))
}

// pace : un rythme fixe, que le serveur suive ou non. Le temps d'attente compte depuis l'heure
// prévue, sinon un serveur bloqué cacherait les requêtes qu'il a empêchées de partir.
func pace(c command) {
	requests := ready(c.What)
	shared := &pool{make(chan *conn, 512)}
	step := time.Duration(float64(time.Second) / c.Rate)
	start := time.Now()
	begin := start.Add(time.Duration(c.Warmup * float64(time.Second)))
	total := c.tally()
	var group sync.WaitGroup
	for n := range int((c.Warmup + c.Seconds) * c.Rate) {
		due := start.Add(time.Duration(n) * step)
		time.Sleep(time.Until(due))
		group.Go(func() {
			right, err := shared.send(requests[n%len(requests)], due.Add(patience))
			if err != nil || !right || due.After(begin) {
				total.add(err, right, time.Since(due))
			}
		})
	}
	group.Wait()
	total.report("pace", time.Duration(c.Seconds*float64(time.Second)))
}

// together : une seule requête par connexion, toutes en même temps.
func together(c command, make func() request) {
	total := c.tally()
	start := time.Now()
	var group, sent sync.WaitGroup
	sent.Add(c.Connections)
	for range c.Connections {
		r := make()
		group.Go(func() {
			begin := time.Now()
			one, err := dial()
			sent.Done()
			if err != nil {
				total.add(err, false, 0)
				return
			}
			defer one.Close()
			status, body, _, err := one.exchange(r.wire, begin.Add(patience))
			total.add(err, err == nil && judge(r, status, body), time.Since(begin))
		})
	}
	if c.Do == "inflight" {
		sent.Wait()
		time.Sleep(500 * time.Millisecond) // le temps que le service appelle sa dépendance
		say(map[string]string{"done": "sent"})
	}
	group.Wait()
	total.report(c.Do, time.Since(start))
}

// sendInvalid vérifie que chaque requête invalide est refusée, et que le service s'en remet.
func sendInvalid() {
	total := &tally{}
	shared := &pool{make(chan *conn, 1)}
	for range 5 {
		for _, body := range invalid {
			refused := false
			r := request{post([]byte(body)), func(status int, _ []byte) bool {
				refused = status >= 400 && status < 500
				return refused || (status >= 200 && status < 300)
			}}
			answered, err := shared.send(r, time.Now().Add(patience))
			if answered && !refused {
				total.Accepted++
				os.Stderr.WriteString("accepté à tort : " + body + "\n")
			} else {
				total.add(err, answered, 0)
				if !answered {
					os.Stderr.WriteString("ni accepté ni refusé : " + body + "\n")
				}
			}
			right, err := shared.send(newOrder(), time.Now().Add(patience))
			total.add(err, right, 0)
		}
	}
	total.report("invalid", 0)
}

// block occupe des connexions : soit avec des appels à une dépendance très lente, soit avec des
// clients qui n'envoient jamais la fin de leur requête.
func block(c command) (held []*conn) {
	for range c.Connections {
		one, err := dial()
		if err != nil {
			continue
		}
		wire := newProduct("slow").wire
		if c.What == "half" {
			wire = []byte("POST /orders HTTP/1.1\r\nHost: service\r\nContent-Type: application/json\r\nContent-Le")
		}
		one.Write(wire)
		held = append(held, one)
	}
	time.Sleep(500 * time.Millisecond)
	return held
}
