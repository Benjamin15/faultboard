-- Résultats envoyés par le workflow officiel. Seul le serveur y touche : RLS est activé
-- sans aucune règle, donc les clés publiques ne peuvent ni lire ni écrire.
create table public.results (
  repository_id bigint not null,
  queue_id text not null,
  result jsonb not null,
  source jsonb not null,
  submitted_at timestamptz not null default now(),
  hidden boolean not null default false, -- pour retirer une ligne contestée sans la supprimer
  primary key (repository_id, queue_id)
);

alter table public.results enable row level security;
revoke all on public.results from anon, authenticated;
