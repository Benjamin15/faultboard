-- Résultats envoyés par le workflow officiel.
--
-- Tout le monde peut lire, sauf les lignes masquées. Seule la fonction `submit` écrit,
-- avec la clé secrète que Supabase lui fournit.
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

create policy "lecture publique" on public.results
  for select to anon
  using (not hidden);

revoke all on public.results from anon, authenticated;
grant select on public.results to anon;
grant select, insert, update on public.results to service_role;
