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
