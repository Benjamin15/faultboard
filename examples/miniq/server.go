package main

import (
	"bufio"
	"fmt"
	"log"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
)

// broker garde les tâches en mémoire et note chaque changement dans un journal.
//
// Le journal est écrit avant de répondre, mais sans fsync : miniq survit à la mort
// de son processus, pas à une panne de courant.
type broker struct {
	mu      sync.Mutex
	arrived *sync.Cond
	journal *os.File
	bodies  map[int]string // tâches non acquittées
	waiting []int          // tâches prêtes à être distribuées
	next    int
}

func serve(address, path string) {
	b, err := open(path)
	if err != nil {
		log.Fatal(err)
	}
	listener, err := net.Listen("tcp", address)
	if err != nil {
		log.Fatal(err)
	}
	log.Printf("miniq écoute sur %s, %d tâche(s) récupérée(s)", address, len(b.waiting))
	for {
		conn, err := listener.Accept()
		if err != nil {
			log.Fatal(err)
		}
		go b.handle(conn)
	}
}

func open(path string) (*broker, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, err
	}
	journal, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR|os.O_APPEND, 0o644)
	if err != nil {
		return nil, err
	}
	b := &broker{journal: journal, bodies: map[int]string{}}
	b.arrived = sync.NewCond(&b.mu)
	lines := bufio.NewScanner(journal)
	for lines.Scan() {
		parts := strings.SplitN(lines.Text(), " ", 3)
		if len(parts) < 2 {
			continue // dernière ligne coupée par un arrêt brutal
		}
		id, _ := strconv.Atoi(parts[1])
		if parts[0] == "P" && len(parts) == 3 {
			b.bodies[id] = parts[2]
			b.next = max(b.next, id+1)
		} else if parts[0] == "A" {
			delete(b.bodies, id)
		}
	}
	for id := range b.next {
		if _, pending := b.bodies[id]; pending {
			b.waiting = append(b.waiting, id)
		}
	}
	return b, lines.Err()
}

func (b *broker) handle(conn net.Conn) {
	held := map[int]bool{} // tâches confiées à cette connexion
	defer func() {
		conn.Close()
		b.release(held)
	}()
	commands := bufio.NewScanner(conn)
	for commands.Scan() {
		verb, argument, _ := strings.Cut(commands.Text(), " ")
		reply := "OK"
		switch verb {
		case "PING":
		case "PUB":
			if err := b.publish(argument); err != nil {
				reply = "ERR " + err.Error()
			}
		case "GET":
			id, body := b.take()
			held[id] = true
			reply = fmt.Sprintf("JOB %d %s", id, body)
		case "ACK":
			id, _ := strconv.Atoi(argument)
			if err := b.acknowledge(id); err != nil {
				reply = "ERR " + err.Error()
			}
			delete(held, id)
		default:
			reply = "ERR commande inconnue"
		}
		if _, err := fmt.Fprintf(conn, "%s\n", reply); err != nil {
			return
		}
	}
}

func (b *broker) publish(body string) error {
	b.mu.Lock()
	defer b.mu.Unlock()
	if _, err := fmt.Fprintf(b.journal, "P %d %s\n", b.next, body); err != nil {
		return err
	}
	b.bodies[b.next] = body
	b.waiting = append(b.waiting, b.next)
	b.next++
	b.arrived.Signal()
	return nil
}

// take attend qu'une tâche soit disponible.
func (b *broker) take() (int, string) {
	b.mu.Lock()
	defer b.mu.Unlock()
	for len(b.waiting) == 0 {
		b.arrived.Wait()
	}
	id := b.waiting[0]
	b.waiting = b.waiting[1:]
	return id, b.bodies[id]
}

func (b *broker) acknowledge(id int) error {
	b.mu.Lock()
	defer b.mu.Unlock()
	if _, err := fmt.Fprintf(b.journal, "A %d\n", id); err != nil {
		return err
	}
	delete(b.bodies, id)
	return nil
}

// release remet en jeu les tâches d'un client disparu.
func (b *broker) release(held map[int]bool) {
	b.mu.Lock()
	defer b.mu.Unlock()
	for id := range held {
		b.waiting = append(b.waiting, id)
	}
	b.arrived.Broadcast()
}
