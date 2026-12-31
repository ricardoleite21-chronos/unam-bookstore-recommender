"""Laboratório autoral: vendas de livros e recomendação em três partições."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from html import escape
import itertools
import json
from math import log2, sqrt
from pathlib import Path
import random
import sqlite3

PARTITIONS = 3
CUTOFF = "2025-03-01"
GENRES = ["Dados", "Ficção", "História", "Negócios", "Educação", "Ciência"]
K = 5


@dataclass(frozen=True)
class Sale:
    order_id: int
    reader: int
    book: int
    sold_at: str
    cents: int


def synthesize():
    # PRNG determinístico apenas para dados sintéticos, sem finalidade criptográfica.
    rng = random.Random(31)  # nosec B311
    books = {}
    for g, genre in enumerate(GENRES):
        for i in range(30):
            b = g * 30 + i
            specifics = {"edicao": 1 + i % 4} if i % 2 else {"formato_digital": True}
            books[b] = {"id": b, "titulo": f"{genre} · Volume {i+1:02d}", "genero": genre, **specifics}
    sales, reads = [], []
    start = date(2025, 1, 1)
    for u in range(720):
        primary = rng.randrange(len(GENRES))
        candidates = list(books)
        weights = [16 if b // 30 == primary else 1 for b in candidates]
        used = set()
        early = sorted(rng.sample(range(0, 58), 12))
        later = sorted(rng.sample(range(59, 88), 3))
        for day in early + later:
            b = rng.choices(candidates, weights)[0]
            while b in used:
                b = rng.choices(candidates, weights)[0]
            used.add(b)
            ts = (start + timedelta(days=day)).isoformat()
            sales.append(Sale(len(sales) + 1, u, b, ts, 1900 + (b * 331) % 7010))
            if rng.random() < .66:
                read_date = (date.fromisoformat(ts) + timedelta(days=rng.randint(1, 14))).isoformat()
                reads.append({"reader": u, "book": b, "at": read_date, "tipo": "leitura",
                              "minutos": rng.randint(15, 180)})
    return books, sales, reads


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE book(id INTEGER PRIMARY KEY);
CREATE TABLE sale(
  order_id INTEGER PRIMARY KEY,
  reader INTEGER NOT NULL CHECK(reader>=0),
  book INTEGER NOT NULL REFERENCES book(id),
  sold_at TEXT NOT NULL,
  cents INTEGER NOT NULL CHECK(cents>0),
  UNIQUE(reader,book)
);
CREATE INDEX ix_sale_date ON sale(sold_at,reader);
"""


def seed_shards(work, books, sales):
    files = [work / f"shard-{i}.sqlite" for i in range(PARTITIONS)]
    grouped = [[] for _ in files]
    for s in sales:
        grouped[s.reader % PARTITIONS].append(tuple(asdict(s).values()))
    if any(f.exists() for f in files):
        raise FileExistsError("Escolha um --output novo: as bases de uma execução não serão sobrescritas.")
    for f, rows in zip(files, grouped):
        with closing(sqlite3.connect(f)) as c, c:
            c.executescript(SCHEMA)
            c.executemany("INSERT INTO book VALUES (?)", ((b,) for b in books))
            c.executemany("INSERT INTO sale VALUES (?,?,?,?,?)", rows)
    return files


def profile(inputs):
    path, read_rows, cutoff = inputs
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as c:
        rows = c.execute("SELECT reader, book, sold_at FROM sale ORDER BY sold_at,order_id").fetchall()
        control = c.execute("SELECT COUNT(*),SUM(cents) FROM sale").fetchone()
    histories = defaultdict(set)
    holdings = defaultdict(set)
    for uid, b, at in rows:
        (histories if at < cutoff else holdings)[uid].add(b)
    for e in read_rows:
        if e["at"] < cutoff:
            histories[e["reader"]].add(e["book"])
    count = Counter()
    pairs = Counter()
    for seen in histories.values():
        count.update(seen)
        pairs.update(itertools.combinations(sorted(seen), 2))
    return dict(histories), dict(holdings), count, pairs, control


def aggregate(parts):
    hist, hold, counts, pairs = {}, {}, Counter(), Counter()
    for h, t, c, p, _ in parts:
        if (hist.keys() | hold.keys()) & (h.keys() | t.keys()):
            raise ValueError("Leitor duplicado entre partições.")
        hist.update(h)
        hold.update(t)
        counts.update(c)
        pairs.update(p)
    return hist, hold, counts, pairs


def recommend(seen, books, counts, pairs, k=K):
    eligible = set(books) - set(seen)
    popular = sorted(eligible, key=lambda b: (-counts[b], b))[:k]
    scores = {}
    for b in eligible:
        score = sum(pairs[tuple(sorted((b,s)))] / sqrt(counts[b] * counts[s])
                    for s in seen if counts[b] and counts[s])
        scores[b] = score
    personalized = sorted(eligible, key=lambda b: (-scores[b], -counts[b], b))[:k]
    return popular, personalized


def at_k(recs, truth, k=K):
    truth = set(truth)
    hit_count = len(set(recs[:k]) & truth)
    dcg = sum(1 / log2(i+2) for i,b in enumerate(recs[:k]) if b in truth)
    ideal = sum(1 / log2(i+2) for i in range(min(k, len(truth))))
    return (int(hit_count > 0), hit_count / len(truth), dcg / ideal) if truth else (0,0.,0.)


def write_lake(root, books, sales, reads):
    root.mkdir()
    (root / "catalogo.json").write_text(json.dumps(list(books.values()), ensure_ascii=False, indent=2), encoding="utf8")
    buckets = defaultdict(list)
    for s in sales:
        buckets[s.sold_at[:7]].append({"tipo": "compra", "at": s.sold_at, **asdict(s)})
    for e in reads:
        buckets[e["at"][:7]].append(e)
    for month, rows in buckets.items():
        path = root / ("mes=" + month)
        path.mkdir()
        with (path / "eventos.jsonl").open("w", encoding="utf8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return buckets


def analytical(work, books, lake):
    with closing(sqlite3.connect(work / "analitico.sqlite")) as c, c:
        c.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE dim_book(id INTEGER PRIMARY KEY, genre TEXT NOT NULL);
        CREATE TABLE dim_day(day TEXT PRIMARY KEY, month TEXT NOT NULL);
        CREATE TABLE fact_sales(order_id INTEGER PRIMARY KEY,
          book REFERENCES dim_book(id), day REFERENCES dim_day(day), cents INTEGER NOT NULL);
        """)
        c.executemany("INSERT INTO dim_book VALUES (?,?)", ((b,x["genero"]) for b,x in books.items()))
        buys = []
        for f in sorted(lake.glob("mes=*/eventos.jsonl")):
            with f.open(encoding="utf8") as rows:
                for line in rows:
                    e = json.loads(line)
                    if e["tipo"] == "compra":
                        buys.append((e["order_id"],e["book"],e["at"],e["cents"]))
        c.executemany("INSERT INTO dim_day VALUES (?,?)", sorted({(e[2], e[2][:7]) for e in buys}))
        c.executemany("INSERT INTO fact_sales VALUES (?,?,?,?)", buys)
        return c.execute("""SELECT d.month,b.genre,COUNT(*),SUM(f.cents)
           FROM fact_sales AS f JOIN dim_day AS d ON f.day=d.day
           JOIN dim_book AS b ON f.book=b.id GROUP BY 1,2 ORDER BY 1,2""").fetchall()


def report(out, result, olap, sample):
    (out / "metricas.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    cards = "".join(f'<tr><th scope="row">{escape(name)}</th>'+ "".join(f"<td>{v:.1%}</td>" for v in vals.values())+"</tr>" for name,vals in result["metricas"].items())
    sales = "".join(f"<tr><td>{escape(m)}</td><td>{escape(g)}</td><td>{n}</td><td>{c/100:.2f}</td></tr>" for m,g,n,c in olap)
    titles = "".join("<li>"+escape(x)+"</li>" for x in sample)
    (out / "relatorio.html").write_text(f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Livraria | Recomendações</title>
<style>body{{font:16px system-ui;max-width:880px;margin:48px auto;padding:0 24px;color:#14283a;background:#f5f9fc}}table{{border-collapse:collapse;width:100%;background:white;margin-bottom:26px}}td,th{{text-align:left;padding:10px;border-bottom:1px solid #d9e2eb}}h1{{color:#10464e}}</style>
<h1>Livraria: recomendação e vendas</h1><p>Experimento com dados sintéticos. Treino anterior a {escape(result["corte"])}; teste com compras posteriores. Métricas para {result['leitores_teste']} leitores.</p>
<h2>Ranking de 5 livros</h2><table><thead><tr><th>Método</th><th>Hit rate@5</th><th>Recall@5</th><th>nDCG@5</th></tr></thead><tbody>{cards}</tbody></table>
<h2>Exemplo de recomendações</h2><p>Histórico pré-corte do leitor sintético {result["leitor_exemplo"]}. Títulos já vistos são removidos.</p><ol>{titles}</ol>
<h2>Vendas por mês e gênero</h2><table><thead><tr><th>Mês</th><th>Gênero</th><th>Pedidos</th><th>Receita simulada</th></tr></thead><tbody>{sales}</tbody></table>
<footer>Laboratório autoral inspirado no curso da UNAM. Não representa resultados de uma empresa.</footer></html>""", encoding="utf8")


def validate_reconciliation(hist, counts, pairs, parts, olap, sales):
    """Valida consistência mesmo quando o Python é executado com -O."""
    single_counts = Counter()
    single_pairs = Counter()
    for seen in hist.values():
        single_counts.update(seen)
        single_pairs.update(itertools.combinations(sorted(seen), 2))
    if counts != single_counts or pairs != single_pairs:
        raise ValueError("Contagens de coocorrência divergentes.")
    if not sum(p[4][0] for p in parts) == sum(s[2] for s in olap) == len(sales):
        raise ValueError("Contagem de pedidos divergente.")
    if not sum(p[4][1] for p in parts) == sum(s[3] for s in olap) == sum(s.cents for s in sales):
        raise ValueError("Receita divergente.")


def evaluate_predictions(hist, hold, books, counts, pairs):
    scores = defaultdict(list)
    for uid, real in hold.items():
        seen = hist.get(uid, set())
        truth = real - seen
        if truth:
            for name, prediction in zip(("Popularidade", "Coocorrência"), recommend(seen, books, counts, pairs)):
                if set(prediction) & seen:
                    raise ValueError("Recomendação contém livro já conhecido.")
                scores[name].append(at_k(prediction, truth))
    return scores


def run(out, cutoff=CUTOFF, reader=42):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    books,sales,reads = synthesize()
    shards = seed_shards(out,books,sales)
    write_lake(out / "lake", books, sales, reads)
    books = {b["id"]: b for b in json.loads((out / "lake" / "catalogo.json").read_text(encoding="utf8"))}
    olap = analytical(out,books,out / "lake")
    args = [(p, [e for e in reads if e["reader"] % PARTITIONS == i], cutoff) for i,p in enumerate(shards)]
    with ProcessPoolExecutor(max_workers=PARTITIONS) as pool:
        parts = list(pool.map(profile,args))
    hist,hold,counts,pairs = aggregate(parts)
    validate_reconciliation(hist, counts, pairs, parts, olap, sales)
    scores = evaluate_predictions(hist, hold, books, counts, pairs)
    sample = [books[b]["titulo"] for b in recommend(hist.get(reader, set()),books,counts,pairs)[1]]
    result = {"leitor_exemplo":reader,"recomendacoes_exemplo":sample,"origem":"sintetica", "livros":len(books),"compras":len(sales),"leituras":len(reads),
              "particoes":[{"pedidos":p[4][0],"receita_centavos":p[4][1]} for p in parts],
              "receita_centavos":sum(s.cents for s in sales), "corte":cutoff,
              "leitores_teste":len(scores["Popularidade"]),
              "metricas":{n:dict(zip(["hit_rate@5","recall@5","ndcg@5"],(sum(x)/len(x) for x in zip(*v)))) for n,v in scores.items()},
              "reconciliacao":"totais de venda e agregados de coocorrência conferidos"}
    report(out,result,olap,sample)
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("execucao"))
    parser.add_argument("--reader",type=int,default=42,help="Leitor sintético a exibir no relatório; um novo recebe livros populares")
    args=parser.parse_args()
    print(json.dumps(run(args.output,reader=args.reader), ensure_ascii=False, indent=2))
