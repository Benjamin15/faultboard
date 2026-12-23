-- Le classement n'est plus réservé à une seule famille de technos.
alter table public.results rename column queue_id to tech_id;
alter table public.results add column category text not null;
alter table public.results drop constraint results_pkey;
alter table public.results add primary key (repository_id, category, tech_id);
