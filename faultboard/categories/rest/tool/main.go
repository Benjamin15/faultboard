// Les deux programmes que la catégorie fournit : le client qui mesure, et la dépendance que
// le service doit appeler. L'auteur d'une techno n'écrit que son API.
package main

import (
	"os"
)

var (
	address = os.Getenv("FB_HOST") + ":" + os.Getenv("FB_PORT")
	secret  = os.Getenv("FB_SECRET")
)

func main() {
	if len(os.Args) == 2 && os.Args[1] == "upstream" {
		upstream()
		return
	}
	client()
}
