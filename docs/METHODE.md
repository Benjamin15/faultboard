# Méthode et limites

## Le principe

Une queue ne donne jamais ses propres chiffres. Le banc envoie des identifiants aléatoires de 64 caractères à `produce`, et note lui-même l'heure à laquelle :

- `produce` les confirme, ce qui veut dire que la queue a pris la responsabilité de la tâche ;
- `consume` les ressort.

| Terme | Définition |
|---|---|
| **Perdue** | confirmée, mais jamais ressortie après 40 s sans aucune activité |
| **Non confirmée** | jamais acceptée ni ressortie. L'appelant sait qu'il doit réessayer, donc ce n'est pas une perte |
| **Doublon** | ressortie plus d'une fois |
| **Retard rattrapé** | temps, après la fin de la panne, pour écouler tout ce qui attendait à ce moment |

## L'isolation

`produce`, `consume` et la queue sont dans des conteneurs sur des réseaux Docker séparés, sans Internet. Les deux programmes ne peuvent se joindre qu'à travers la queue.

Le banc vérifie aussi qu'aucune tâche envoyée pendant une coupure ne ressort avant la fin de celle-ci. Ce serait impossible sans contourner la queue, et le résultat est alors refusé.

## Les tests

| Test | Charge | Passages |
|---|---|---|
| Débit | 20 000 tâches d'un coup, 2 workers | 3, médiane |
| Latence | 200 tâches/s pendant 10 s | 3, médiane |
| Réseau muet 2 s | 200 tâches/s, octets retenus puis relâchés | 3, le pire |
| Réseau muet 30 s | idem | 1 |
| Connexions coupées | fermées par RST, refusées pendant 5 s | 3, le pire |
| Worker tué | `kill -9` sur un worker sur deux, 20 ms de travail par tâche | 3, le pire |
| Queue tuée | workers en pause 1 s, puis `kill -9` et redémarrage après 3 s | 3, le pire |

La pause avant « queue tuée » est essentielle. Sans elle la queue est presque vide au moment du choc, et même une queue qui ne garde rien sur disque semble parfaite.

En débit et en latence, la queue de référence (Postgres) est mesurée juste après chaque passage, sur la même machine. Le classement utilise le **ratio**, car les machines gratuites de GitHub n'ont pas toutes la même vitesse.

## Ce que ça ne dit pas

- **Une seule machine.** Rien ici ne teste une grappe de serveurs, une élection de chef ou un réseau partagé en deux. Pour ça, voir [Jepsen](https://jepsen.io).
- **`kill -9` n'est pas une panne de courant.** Le système écrit quand même sur disque ce que le processus lui avait confié. Une queue qui n'appelle jamais `fsync` peut réussir ici et perdre des tâches si la machine s'éteint.
- **« Réseau muet » est simulé.** Le proxy accepte les nouvelles connexions sans leur répondre, alors qu'un vrai réseau coupé ne répondrait pas du tout.
- **L'adaptateur compte.** On mesure une queue *et* la façon dont `produce` et `consume` l'utilisent, y compris leur langage. Une autre configuration donnerait d'autres chiffres.
- **Le bruit des machines.** Sur celle des résultats vérifiés (2 cœurs), Postgres est passé d'environ 5 000 à 9 300 tâches/s d'un essai à l'autre. Un écart de débit de moins de 25 % n'est pas significatif.
- **Peu de passages.** Trois essais attrapent les défauts francs, pas une perte qui arrive une fois sur mille.
