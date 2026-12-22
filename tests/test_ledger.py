from faultboard.ledger import Fault, Ledger, promise_kept


def ledger(jobs: dict[str, tuple[float, float | None, list[float]]]) -> Ledger:
    """jobs : identifiant -> (envoyée, confirmée, traitée aux instants…)"""
    book = Ledger()
    for job, (sent, confirmed, seen) in jobs.items():
        book.on_sent(job, sent)
        if confirmed is not None:
            book.on_confirmed(job, confirmed)
        for moment in seen:
            book.on_seen(job, moment)
    return book


def test_seule_une_tache_confirmee_peut_etre_perdue():
    book = ledger({"ok": (0, 1, [2]), "perdue": (0, 1, []), "refusee": (0, None, [])})
    assert book.lost == ["perdue"]
    assert book.unconfirmed == ["refusee"]
    assert not book.complete()


def test_une_tache_traitee_sans_confirmation_n_est_pas_perdue():
    # La confirmation s'est perdue en route, mais le travail a bien été fait.
    book = ledger({"a": (0, None, [1])})
    assert book.lost == [] and book.unconfirmed == []


def test_les_doublons_sont_comptes_une_fois_par_repetition():
    assert ledger({"a": (0, 1, [2, 3, 4]), "b": (0, 1, [2])}).duplicates == 2


def test_les_lignes_inventees_ne_comptent_pas_comme_du_travail():
    book = ledger({"a": (0, 1, [])})
    book.on_seen("inventee", 2)
    assert book.unknown == 1 and book.lost == ["a"]


def test_la_reprise_ne_regarde_que_ce_qui_attendait():
    book = ledger({"avant": (0, 0, [1]), "attendait": (4, 9, [12.5]), "apres": (20, 20, [90])})
    assert book.recovery(Fault("queue_kill", 3, 10)) == 2.5


def test_une_queue_injoignable_ne_peut_rien_livrer():
    book = ledger({"legitime": (1, 1, [4]), "trichee": (5, 5, [6])})
    assert book.bypassed(Fault("queue_kill", 3, 10)) == 1
    assert book.bypassed(Fault("worker_kill", 3, 3)) == 0


def test_la_chronologie_ignore_les_doublons():
    assert ledger({"a": (0, 0, [0.1, 0.7]), "b": (0, 0, [1.2])}).timeline(0, 0.5, 1.5) == [1, 0, 1, 0]


def test_chaque_garantie_a_son_verdict():
    assert promise_kept("at-least-once", lost=0, duplicates=9)
    assert not promise_kept("at-least-once", lost=1, duplicates=0)
    assert promise_kept("at-most-once", lost=9, duplicates=0)
    assert not promise_kept("at-most-once", lost=0, duplicates=1)
    assert not promise_kept("exactly-once", lost=0, duplicates=1)
    assert promise_kept("exactly-once", lost=0, duplicates=0)
