import sqlite3
import tempfile
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path
from bookstore import synthesize, profile, seed_shards, recommend, at_k, run, CUTOFF


class BookstoreTests(unittest.TestCase):
    def test_temporal_split_excludes_future_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            books,sales,_=synthesize()
            paths=seed_shards(base,books,sales)
            # Este livro não comprado pelo leitor é visto apenas após o corte.
            existing={s.book for s in sales if s.reader==0}
            future=next(b for b in books if b not in existing)
            history,hold,_,_,_=profile((paths[0],[{"reader":0,"book":future,"at":CUTOFF}],CUTOFF))
            self.assertNotIn(future,history[0])
            for s in sales:
                if s.reader==0:
                    self.assertIn(s.book, (history if s.sold_at<CUTOFF else hold)[0])
            with self.assertRaises(sqlite3.OperationalError):
                profile((base/"missing.sqlite",[],CUTOFF))

    def test_duplicate_rolls_back_local_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            books,sales,_=synthesize()
            path=seed_shards(Path(tmp),books,sales)[0]
            with closing(sqlite3.connect(path)) as cx:
                with self.assertRaises(sqlite3.IntegrityError):
                    with cx:
                        cx.execute("INSERT INTO sale VALUES (?,?,?,?,?)",(11000,0,179,"2025-06-01",1000))
                        cx.execute("INSERT INTO sale VALUES (?,?,?,?,?)",(11000,0,179,"2025-06-01",1000))
                self.assertIsNone(cx.execute("SELECT 1 FROM sale WHERE order_id=11000").fetchone())

    def test_ranking_cold_start_and_seen(self):
        counts=Counter({1:6,2:2,3:9})
        pairs=Counter({(1,2):2})
        self.assertEqual(recommend(set(),[1,2,3],counts,pairs,2), ([3,1],[3,1]))
        self.assertEqual(recommend({1},[1,2,3],counts,pairs,2), ([3,2],[2,3]))
        self.assertEqual(at_k([2,3],{2}), (1,1.,1.))

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            r=run(out,reader=900)
            self.assertEqual(r["compras"],10800)
            self.assertEqual(len(r["recomendacoes_exemplo"]),5)
            self.assertEqual(sum(x["pedidos"] for x in r["particoes"]),r["compras"])
            self.assertEqual(r["leitores_teste"],720)
            self.assertTrue((out/"relatorio.html").is_file())
            self.assertGreater(r["metricas"]["Coocorrência"]["ndcg@5"],r["metricas"]["Popularidade"]["ndcg@5"])
            with self.assertRaises(FileExistsError):
                run(out)


if __name__ == "__main__":
    unittest.main()


def test_duplicate_reader_across_temporal_partitions():
    from bookstore import aggregate

    parts = [
        ({1: {0}}, {}, Counter({0: 1}), Counter(), (1, 1900)),
        ({}, {1: {2}}, Counter(), Counter(), (1, 2000)),
    ]
    with unittest.TestCase().assertRaisesRegex(ValueError, "Leitor duplicado"):
        aggregate(parts)


def test_zero_support_and_empty_truth():
    # A book without training support must still be a deterministic candidate.
    assert recommend({1}, [1, 2, 3], Counter({1: 4, 2: 2}),
                     Counter({(1, 2): 1}), 5) == ([2, 3], [2, 3])
    assert at_k([1, 2], set()) == (0, 0., 0.)
    assert at_k([3, 1], {1}, 2)[0:2] == (1, 1.)


def test_reconciliation_rejects_wrong_pair_counts():
    from bookstore import validate_reconciliation

    with unittest.TestCase().assertRaisesRegex(ValueError, "coocorrência"):
        validate_reconciliation({1: {0, 1}}, Counter({0: 1, 1: 1}),
                                Counter(), [], [], [])


def test_reconciliation_rejects_mismatched_order_count():
    from bookstore import Sale, validate_reconciliation

    parts = [({}, {}, Counter(), Counter(), (0, 1900))]
    with unittest.TestCase().assertRaisesRegex(ValueError, "pedidos"):
        validate_reconciliation({}, Counter(), Counter(), parts,
                                [("2025-01", "Dados", 1, 1900)],
                                [Sale(1, 1, 0, "2025-01-01", 1900)])


def test_reconciliation_rejects_mismatched_revenue():
    from bookstore import Sale, validate_reconciliation

    parts = [({}, {}, Counter(), Counter(), (1, 1901))]
    with unittest.TestCase().assertRaisesRegex(ValueError, "Receita"):
        validate_reconciliation({}, Counter(), Counter(), parts,
                                [("2025-01", "Dados", 1, 1900)],
                                [Sale(1, 1, 0, "2025-01-01", 1900)])


def test_recommendation_guard_rejects_seen_books(monkeypatch):
    from bookstore import evaluate_predictions

    # Inject a faulty ranker to check the independent safety invariant.
    monkeypatch.setattr("bookstore.recommend", lambda *args: ([1], [2]))
    with unittest.TestCase().assertRaisesRegex(ValueError, "livro já conhecido"):
        evaluate_predictions({0: {1}}, {0: {2}}, [1, 2], Counter(), Counter())


def test_recommendation_skips_already_known_future_purchase():
    from bookstore import evaluate_predictions

    assert not evaluate_predictions({0: {1}}, {0: {1}}, [1, 2], Counter(), Counter())


def test_metrics_against_recorded_experiment(tmp_path):
    import json

    expected = json.loads((Path(__file__).resolve().parents[1] /
                           "resultados/metricas.json").read_text(encoding="utf8"))
    result = run(tmp_path)
    assert result == expected
    assert [x["pedidos"] for x in result["particoes"]] == [3600] * 3
    assert sum(x["receita_centavos"] for x in result["particoes"]) == 57725153
    assert len(list((tmp_path / "lake").glob("mes=*/eventos.jsonl"))) == 4
    html = (tmp_path / "relatorio.html").read_text(encoding="utf8")
    assert all(title in html for title in result["recomendacoes_exemplo"])

def test_profile_includes_pre_cutoff_reads(tmp_path):
    from bookstore import Sale
    books = {0: {}, 1: {}, 2: {}}
    path = seed_shards(tmp_path, books, [Sale(1, 0, 0, "2025-01-01", 1900)])[0]
    history, future, counts, pairs, control = profile((
        path, [{"reader": 0, "book": 1, "at": "2025-02-28"},
               {"reader": 0, "book": 2, "at": CUTOFF}], CUTOFF))
    assert history == {0: {0, 1}}
    assert future == {}
    assert counts == Counter({0: 1, 1: 1})
    assert pairs == Counter({(0, 1): 1})
    assert control == (1, 1900)
