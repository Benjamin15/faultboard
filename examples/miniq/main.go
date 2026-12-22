// miniq est une petite file de tâches inventée pour l'exemple.
//
// Le même programme sert de serveur, de `produce` et de `consume` :
//
//	miniq serve | produce | consume
package main

import (
	"bufio"
	"fmt"
	"log"
	"net"
	"os"
	"strconv"
	"strings"
	"time"
)

func main() {
	log.SetFlags(log.Ltime)
	if len(os.Args) != 2 {
		log.Fatal("usage : miniq serve | produce | consume")
	}
	switch os.Args[1] {
	case "serve":
		serve(":7000", "/data/miniq.log")
	case "produce":
		produce()
	case "consume":
		consume()
	default:
		log.Fatalf("commande inconnue : %s", os.Args[1])
	}
}

// client est une connexion au serveur, rouverte autant de fois que nécessaire.
type client struct {
	conn net.Conn
	in   *bufio.Reader
}

func dial() *client {
	address := net.JoinHostPort(os.Getenv("FB_HOST"), os.Getenv("FB_PORT"))
	for {
		conn, err := net.DialTimeout("tcp", address, 3*time.Second)
		if err == nil {
			c := &client{conn, bufio.NewReader(conn)}
			// Le proxy de test accepte parfois la connexion avant que le serveur soit là.
			if reply, err := c.ask("PING"); err == nil && reply == "OK" {
				return c
			}
			conn.Close()
		}
		time.Sleep(100 * time.Millisecond)
	}
}

func (c *client) ask(command string) (string, error) {
	if _, err := fmt.Fprintf(c.conn, "%s\n", command); err != nil {
		return "", err
	}
	reply, err := c.in.ReadString('\n')
	return strings.TrimSuffix(reply, "\n"), err
}

func produce() {
	c := dial()
	fmt.Println("READY")
	jobs := bufio.NewScanner(os.Stdin)
	for jobs.Scan() {
		for {
			reply, err := c.ask("PUB " + jobs.Text())
			if err == nil && reply == "OK" {
				break
			}
			log.Printf("PUB : %q %v, nouvelle tentative", reply, err)
			c.conn.Close()
			c = dial()
		}
		fmt.Println(jobs.Text())
	}
}

func consume() {
	ms, _ := strconv.Atoi(os.Getenv("FB_WORK_MS"))
	work := time.Duration(ms) * time.Millisecond
	c := dial()
	fmt.Println("READY")
	for {
		reply, err := c.ask("GET")
		if err == nil {
			parts := strings.SplitN(reply, " ", 3) // JOB <id> <contenu>
			time.Sleep(work)
			fmt.Println(parts[2])
			_, err = c.ask("ACK " + parts[1])
		}
		if err != nil {
			log.Printf("connexion perdue : %v", err)
			c.conn.Close()
			c = dial()
		}
	}
}
