from faultboard.categories.queue import CATEGORY
from faultboard.categories.queue.ledger import Ledger
from faultboard.category import Fault

WINDOW = Fault("service_kill", 3, 10)


def ledger(jobs: dict[str, tuple[float, float | None, list[float]]]) -> Ledger:
    """jobs : identifiant -> (envoyée, confirmée, traitée aux instants…)"""
    book = Ledger(sent={job: sent for job, (sent, _, _) in jobs.items()})
    for job, (_, confirmed, seen) in jobs.items():
        if confirmed is not None:
            book.on_confirmed(job, confirmed)
        for moment in seen:
            book.on_seen(job, moment)
    return book


def test_seule_une_tache_confirmee_peut_etre_perdue():
    book = ledger({"ok": (0, 1, [2]), "perdue": (0, 1, []), "refusee": (0, None, [])})
    assert book.counts() == {"lost": 1, "duplicates": 0, "refused": 1, "unknown": 0}
    assert not book.complete()


def test_une_tache_traitee_sans_confirmation_n_est_pas_perdue():
    # La confirmation s'est perdue en route, mais le travail a bien été fait.
    counts = ledger({"a": (0, None, [1])}).counts()
    assert counts["lost"] == counts["refused"] == 0


def test_les_doublons_sont_comptes_une_fois_par_repetition():
    book = ledger({"a": (0, 1, [2, 3, 4]), "b": (0, 1, [2])})
    assert book.counts()["duplicates"] == 2
    assert book.completions() == [2, 2]  # la chronologie, elle, ignore les doublons


def test_les_lignes_inventees_ne_comptent_pas_comme_du_travail():
    book = ledger({"a": (0, 1, [])})
    book.on_seen("inventee", 2)
    assert book.counts() == {"lost": 1, "duplicates": 0, "refused": 0, "unknown": 1}


def test_la_reprise_ne_regarde_que_ce_qui_attendait():
    book = ledger({"avant": (0, 0, [1]), "attendait": (4, 9, [12.5]), "apres": (20, 20, [90])})
    assert book.recovery(WINDOW) == 2.5


def test_une_file_injoignable_ne_peut_rien_livrer():
    book = ledger({"legitime": (1, 1, [4]), "trichee": (5, 5, [6])})
    assert book.bypassed(WINDOW) == 1


def test_chaque_garantie_a_son_verdict():
    def kept(guarantee, lost, duplicates):
        return CATEGORY.kept(guarantee, {"lost": lost, "duplicates": duplicates})

    assert kept("at-least-once", 0, 9) and not kept("at-least-once", 1, 0)
    assert kept("at-most-once", 9, 0) and not kept("at-most-once", 0, 1)
    assert kept("exactly-once", 0, 0) and not kept("exactly-once", 0, 1)
