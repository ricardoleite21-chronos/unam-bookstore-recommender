![Livraria Digital: recomendação e arquitetura de dados](assets/banner.svg)

[![Curso UNAM](https://img.shields.io/badge/UNAM-Data%20Architecture-0b5a63)](https://www.coursera.org/learn/data-intensive-applications)
[![Python](https://img.shields.io/badge/Python-3.10%2B-306998?logo=python&logoColor=white)](bookstore.py)
[![SQLite](https://img.shields.io/badge/SQLite-3%20parti%C3%A7%C3%B5es-22577a?logo=sqlite&logoColor=white)](docs/arquitetura.md)
[![Dados](https://img.shields.io/badge/Dados-Sint%C3%A9ticos-775b25)](resultados/metricas.json)
[![Testes](https://img.shields.io/badge/Testes-Locais-217143)](tests/test_bookstore.py)
[![Certificado](https://img.shields.io/badge/Coursera-Certificado%20UNAM-0056d2?logo=coursera&logoColor=white)](https://coursera.org/verify/O2LB8FLGEVH6)

# Livraria Digital | Recomendação e arquitetura de dados

Reprodução autoral do [desafio público de recomendação de livros da UNAM](https://www.coursera.org/specializations/database-systems), associado ao curso [Designing data-intensive applications](https://www.coursera.org/learn/data-intensive-applications). A pergunta é: **quais cinco livros a livraria deveria recomendar a um leitor com base no que ele comprou ou leu?** O enunciado privado, a base original e os critérios de avaliação não foram verificados. O laboratório usa dados sintéticos próprios.

## Arquitetura

1. **Transacional:** 10.800 pedidos em três bases SQLite, particionadas por leitor.
2. **Analítico:** modelo estrela separado para receita e volume por mês e gênero.
3. **Documental:** catálogo JSON de 180 títulos com atributos opcionais, como edição e formato.
4. **Lake e recomendação:** partições mensais de compras e leituras em JSONL; três processos locais calculam resumos, depois consolidados para recomendar livros pela coocorrência no histórico dos leitores.

Veja o [diagrama e as decisões](docs/arquitetura.md). A execução valida o desenho em uma máquina; não simula alta disponibilidade nem comprova escala de produção.

## Evidência

Treino com eventos anteriores a 1º de março de 2025. Avaliação com compras posteriores de 720 leitores. O ranking exclui títulos já vistos; sem histórico, usa popularidade.

| Métrica @5 | Popularidade | Coocorrência |
| --- | ---: | ---: |
| Leitores com ao menos um acerto (hit rate) | 7,6% | 40,1% |
| Fração das compras futuras recuperadas (recall) | 2,7% | 14,9% |
| Qualidade da ordem (nDCG) | 2,4% | 12,3% |

O gerador atribui preferências por gênero. A vantagem observada vale para esse experimento, não para clientes reais. Os 10.800 pedidos foram reconciliados do transacional ao analítico, incluindo receita em centavos. Consulte as [métricas](resultados/metricas.json) e abra [o relatório HTML](resultados/relatorio.html) no navegador após extrair o pacote.

## Executar

Python 3.10+; não precisa instalar pacotes extras.

```bash
python bookstore.py --output execucao --reader 42
python -m unittest discover -s tests -v
```

Abra `execucao/relatorio.html` para ver o ranking e as vendas. Use uma pasta nova a cada rodada. Um ID de leitor não presente, como `--reader 900`, demonstra a recomendação por popularidade.

## Certificado

**UNAM via Coursera · 7 horas de dedicação · 03/11/2026.** [Verifique a credencial O2LB8FLGEVH6](https://coursera.org/verify/O2LB8FLGEVH6). O PDF original está no ZIP privado, em `certificado/`, e fica fora do Git por padrão.
