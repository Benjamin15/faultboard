# Files de tâches (`queue`)

[English version](../../categories/queue.md)

Des programmes déposent du travail, d'autres le font. On compte les tâches acceptées qui ne ressortent jamais.

## Le contrat

**`produce`** met les tâches dans ta queue :

1. Se connecte et prépare ce qu'il faut (table, flux, sujet…), puis affiche `READY`.
2. Lit une tâche par ligne sur stdin. C'est un texte opaque de 64 caractères.
3. Une fois la tâche **acceptée par ta queue**, réaffiche la même ligne sur stdout.

**`consume`** les traite. Le banc en lance plusieurs en parallèle :

1. Se connecte, puis affiche `READY`.
2. Reçoit une tâche et attend `FB_WORK_MS` millisecondes, pour simuler le travail.
3. Affiche la ligne sur stdout, **puis** acquitte la tâche auprès de ta queue.

| Variable | Contenu |
|---|---|
| `FB_WORK_MS` | durée du travail simulé, en millisecondes (souvent 0) |

Envoie les tâches sans attendre d'en avoir un lot complet, sinon le test de latence en souffre. Regrouper ce qui est déjà arrivé est permis.

## Les promesses

| `guarantee` | Le test échoue si |
|---|---|
| `at-least-once` | une tâche est perdue. Les doublons sont permis et affichés |
| `at-most-once` | une tâche ressort deux fois |
| `exactly-once` | l'un ou l'autre |

## Ce qu'on compte

| Terme | Définition |
|---|---|
| **Perdue** | confirmée par `produce`, mais jamais ressortie par `consume` |
| **Jamais acceptée** | ni confirmée ni ressortie. L'appelant sait qu'il doit réessayer, donc ce n'est pas une perte |
| **Doublon** | ressortie plus d'une fois |

Les deux programmes sont sur des réseaux séparés : ils ne peuvent se joindre qu'à travers la queue.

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
| Courant coupé | workers en pause 1 s, puis coupure de 3 s. Seul ce qui a atteint le disque est gardé | 3, le pire |

La pause avant les deux derniers tests est essentielle. Sans elle la queue est presque vide au moment du choc, et même une queue qui ne garde rien sur disque semble parfaite.

## Comment fonctionnent les adaptateurs de ce dépôt

Ils suivent tous la documentation officielle de leur techno, et les réglages qui comptent sont écrits à côté de chaque résultat. Pour que la comparaison soit juste, un worker prend partout jusqu'à 100 tâches à la fois. BullMQ fait exception : il n'a pas de lots, donc chaque worker traite 10 tâches en parallèle.

Quand le réglage d'origine perd des tâches au courant coupé et que l'éditeur en documente un plus sûr, les deux sont mesurés.

La référence est Postgres, avec `SELECT … FOR UPDATE SKIP LOCKED`. D'une machine de GitHub à l'autre, elle est allée de 17 000 à 25 000 tâches/s : c'est pour ça que le classement utilise le ratio, et qu'un écart de débit de moins de 25 % ne veut rien dire.

Le banc lui-même suit environ 200 000 tâches/s, mesuré avec un relais qui ne fait rien. Il ne freine donc personne, mais le client, si : à 20 000 tâches/s, un programme Python pèse autant que la queue à laquelle il parle. Lis le débit comme « avec ce client », pas comme la limite du serveur.
