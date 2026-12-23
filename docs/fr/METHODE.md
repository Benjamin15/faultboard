# Méthode et limites

[English version](../METHOD.md)

Ce qui suit vaut pour toutes les catégories. Chacune décrit en plus ce qu'elle compte et ses tests : [files de tâches](categories/queue.md), [API REST](categories/rest.md), [dataframes](categories/dataframe.md).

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
| `power_cut` | la machine de la techno perd le courant, puis redémarre |
| `program_kill` | `kill -9` sur un programme de l'auteur |

Chaque panne est répétée, et c'est le **pire** passage qui compte.

Certains tests n'injectent rien à un moment précis : ils imposent des conditions difficiles du début à la fin, comme peu de mémoire ou des centaines de clients lents. La même règle s'applique, un seul échec suffit.

### Pourquoi couper le courant

Après un `kill -9`, le système d'exploitation est toujours là : il finit d'écrire sur le disque ce que le programme lui avait confié. Une techno qui ne force jamais l'écriture (`fsync`) semble donc parfaite.

Pour `power_cut`, le dossier de données est un vrai système de fichiers ext4 posé sur une image disque. À la coupure, on fige la techno et on garde l'image dans l'état exact où elle se trouve : ce que le système gardait encore en mémoire disparaît. La techno redémarre dans un conteneur neuf avec ce disque, et ext4 rejoue son journal comme après une vraie panne. Tout ce qui date de l'installation est écrit pour de bon avant que la charge commence.

Un test pareil pourrait facilement accuser une techno à tort. Pour le vérifier, on a coupé le courant 168 fois sur douze machines de GitHub, avec Postgres et pgmq, qui écrivent tous deux sur le disque avant de répondre : pas une seule tâche n'a été perdue.

## Les chiffres

Une vitesse dépend de la machine, et celles de GitHub ne sont pas toutes égales. Chaque catégorie a donc une techno de référence, mesurée juste après chaque passage sur la même machine, et le classement utilise le **ratio**. Les chiffres qui ne dépendent pas de la machine, comme un taux d'erreur, sont comparés tels quels.

Le ratio corrige l'essentiel, pas tout : une techno peut mieux profiter d'un processeur que la référence. Lis un classement de vitesse comme un ordre de grandeur.

On garde la médiane de plusieurs passages, et on affiche la fourchette.

## Ce que ça ne dit pas

- **Une seule machine.** Rien ici ne teste une grappe de serveurs, une élection de chef ou un réseau partagé en deux. Pour ça, voir [Jepsen](https://jepsen.io).
- **Une machine seule est un cas sévère.** Certaines technos, comme Kafka, comptent sur leurs copies sur d'autres machines plutôt que sur le disque. Perdre des tâches ici ne veut pas dire en perdre dans une grappe bien réglée.
- **Le disque simulé est honnête.** Un vrai disque peut mentir en disant avoir écrit, ou n'écrire qu'une partie d'un bloc.
- **« Réseau muet » est simulé.** Le proxy accepte les nouvelles connexions sans leur répondre, alors qu'un vrai réseau coupé ne répondrait pas du tout.
- **L'adaptateur compte.** On mesure une techno *et* la façon dont les programmes de l'auteur l'utilisent, y compris leur langage. Une autre configuration donnerait d'autres chiffres.
- **Peu de passages.** Trois essais attrapent les défauts francs, pas une perte qui arrive une fois sur mille.
