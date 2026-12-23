# Méthode et limites

Ce qui suit vaut pour toutes les catégories. Chacune décrit en plus ce qu'elle compte et ses tests, par exemple les [files de tâches](categories/queue.md).

## Le principe

Une techno ne donne jamais ses propres chiffres. Le banc envoie des données aléatoires aux programmes de l'auteur, regarde ce qui en revient, et note lui-même l'heure. Une ligne inventée par un programme serait reconnue comme telle.

On ne juge que ce que la techno a **accepté**. Si elle refuse une demande pendant une panne, l'appelant sait qu'il doit réessayer, et ce n'est pas une perte.

## L'isolation

La techno et chaque programme sont dans des conteneurs séparés, sans Internet. Les programmes ne peuvent se joindre qu'à travers la techno.

Le banc vérifie aussi que rien n'aboutit pendant que la techno est injoignable. Ce serait impossible sans la contourner, et le résultat est alors refusé.

## Les pannes

| Panne | Ce qui se passe |
|---|---|
| `network_stall` | les octets sont retenus, puis relâchés |
| `network_reset` | les connexions sont fermées par RST, puis refusées un moment |
| `service_kill` | `kill -9` sur la techno, puis redémarrage |
| `program_kill` | `kill -9` sur un programme de l'auteur |

Chaque panne est répétée, et c'est le **pire** passage qui compte.

## Les chiffres

Une vitesse dépend de la machine, et celles de GitHub ne sont pas toutes égales. Chaque catégorie a donc une techno de référence, mesurée juste après chaque passage sur la même machine, et le classement utilise le **ratio**. Les chiffres qui ne dépendent pas de la machine, comme un taux d'erreur, sont comparés tels quels.

Le ratio corrige l'essentiel, pas tout : une techno peut mieux profiter d'un processeur que la référence. Lis un classement de vitesse comme un ordre de grandeur.

On garde la médiane de plusieurs passages, et on affiche la fourchette.

## Ce que ça ne dit pas

- **Une seule machine.** Rien ici ne teste une grappe de serveurs, une élection de chef ou un réseau partagé en deux. Pour ça, voir [Jepsen](https://jepsen.io).
- **`kill -9` n'est pas une panne de courant.** Le système écrit quand même sur disque ce que le processus lui avait confié. Une techno qui n'appelle jamais `fsync` peut réussir ici et perdre des données si la machine s'éteint.
- **« Réseau muet » est simulé.** Le proxy accepte les nouvelles connexions sans leur répondre, alors qu'un vrai réseau coupé ne répondrait pas du tout.
- **L'adaptateur compte.** On mesure une techno *et* la façon dont les programmes de l'auteur l'utilisent, y compris leur langage. Une autre configuration donnerait d'autres chiffres.
- **Peu de passages.** Trois essais attrapent les défauts francs, pas une perte qui arrive une fois sur mille.
