package main

// Un client HTTP/1.1 réduit au strict nécessaire : celui de la bibliothèque standard coûte
// plus cher que certains des serveurs mesurés, et ce serait lui qu'on mesurerait.

import (
	"bufio"
	"bytes"
	"errors"
	"io"
	"net"
	"strconv"
	"time"
)

type conn struct {
	net.Conn
	reader *bufio.Reader
	used   bool // a déjà servi : le serveur a le droit de l'avoir fermée entre-temps
}

var errStale = errors.New("connexion réutilisée, fermée par le serveur")

func dial() (*conn, error) {
	raw, err := net.DialTimeout("tcp", address, 5*time.Second)
	if err != nil {
		return nil, err
	}
	return &conn{Conn: raw, reader: bufio.NewReader(raw)}, nil
}

// exchange envoie une requête et lit la réponse. `keep` dit si la connexion peut resservir.
func (c *conn) exchange(request []byte, deadline time.Time) (status int, body []byte, keep bool, err error) {
	c.SetDeadline(deadline)
	if _, err = c.Write(request); err == nil {
		status, body, keep, err = c.read()
	}
	if err != nil && c.used && !errors.Is(err, errPartial) && !isTimeout(err) {
		err = errStale
	}
	c.used = true
	return
}

var errPartial = errors.New("réponse interrompue")

func isTimeout(err error) bool {
	var network net.Error
	return errors.As(err, &network) && network.Timeout()
}

func (c *conn) read() (status int, body []byte, keep bool, err error) {
	line, err := c.reader.ReadSlice('\n')
	if err != nil {
		if len(line) > 0 {
			err = errPartial
		}
		return
	}
	if len(line) < 12 || !bytes.HasPrefix(line, []byte("HTTP/1.")) {
		return 0, nil, false, errPartial
	}
	keep = line[7] == '1'
	if status, err = strconv.Atoi(string(line[9:12])); err != nil {
		return 0, nil, false, errPartial
	}
	length, chunked := -1, false
	for {
		line, err = c.reader.ReadSlice('\n')
		if err != nil {
			return 0, nil, false, errPartial
		}
		line = bytes.TrimRight(line, "\r\n")
		if len(line) == 0 {
			break
		}
		name, value, _ := bytes.Cut(line, []byte(":"))
		value = bytes.TrimSpace(value)
		switch {
		case bytes.EqualFold(name, []byte("content-length")):
			length, _ = strconv.Atoi(string(value))
		case bytes.EqualFold(name, []byte("transfer-encoding")):
			chunked = bytes.EqualFold(value, []byte("chunked"))
		case bytes.EqualFold(name, []byte("connection")):
			keep = !bytes.EqualFold(value, []byte("close"))
		}
	}
	switch {
	case chunked:
		body, err = c.readChunks()
	case length >= 0:
		body = make([]byte, length)
		_, err = io.ReadFull(c.reader, body)
	default: // ni taille ni morceaux : le corps va jusqu'à la fermeture
		keep = false
		body, err = io.ReadAll(c.reader)
	}
	if err != nil {
		return 0, nil, false, errPartial
	}
	return
}

func (c *conn) readChunks() (body []byte, err error) {
	for {
		line, err := c.reader.ReadSlice('\n')
		if err != nil {
			return nil, err
		}
		size, err := strconv.ParseInt(string(bytes.TrimSpace(line)), 16, 32)
		if err != nil {
			return nil, err
		}
		chunk := make([]byte, size+2) // avec le retour à la ligne qui suit
		if _, err = io.ReadFull(c.reader, chunk); err != nil {
			return nil, err
		}
		if size == 0 {
			return body, nil
		}
		body = append(body, chunk[:size]...)
	}
}
