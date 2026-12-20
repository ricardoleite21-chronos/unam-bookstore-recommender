![Livraria Digital: recomendação e arquitetura de dados](assets/banner.svg)

# Livraria Digital | Recomendação e arquitetura de dados

[![Curso UNAM](https://img.shields.io/badge/UNAM-Arquitetura%20de%20Dados-0b5a63)](https://www.coursera.org/learn/data-intensive-applications)
[![Python](https://img.shields.io/badge/Python-3.10%2B-306998?logo=python&logoColor=white)](bookstore.py)
[![SQLite](https://img.shields.io/badge/SQLite-3%20parti%C3%A7%C3%B5es-22577a?logo=sqlite&logoColor=white)](docs/arquitetura.md)
[![Dados](https://img.shields.io/badge/Dados-Sint%C3%A9ticos-775b25)](resultados/metricas.json)
[![Testes](https://img.shields.io/badge/Testes-4%20locais-217143)](tests/test_bookstore.py)
[![Certificado](https://img.shields.io/badge/Coursera-Certificado%20UNAM-0056d2?logo=coursera&logoColor=white)](https://coursera.org/verify/O2LB8FLGEVH6)

**Quais cinco livros recomendar a cada leitor sem repetir o que ele já comprou ou leu?** A Livraria Digital recomenda títulos pelo histórico do leitor, compara esse ranking com o de livros mais populares e reconcilia os números de vendas entre a origem e o relatório.

É uma reprodução autoral do [desafio de recomendação da UNAM](https://www.coursera.org/specializations/database-systems), usando dados sintéticos em vez da base original da atividade.

[Resultados](#resultados) · [Arquitetura](#arquitetura) · [Como executar](#como-executar) · [Certificado](#certificado)

## Resultados

Na avaliação com **720 leitores sintéticos**, **40,1%** tiveram pelo menos uma compra futura entre as cinco recomendações personalizadas. Com o ranking por popularidade, foram **7,6%**.

| Métrica | Popularidade | Coocorrência |
| --- | ---: | ---: |
| Leitores com pelo menos um acerto (Hit Rate@5) | 7,6% | 40,1% |
| Compras futuras recuperadas (Recall@5) | 2,7% | 14,9% |
| Qualidade da posição dos acertos (nDCG@5) | 0,024 | 0,123 |

Para recomendar, o modelo procura livros que aparecem com frequência nos mesmos históricos e exclui títulos que o leitor já conhece. Para um leitor novo, usa popularidade. O ranking foi construído com eventos anteriores a **01/03/2025** e avaliado com compras a partir dessa data.

O gerador de dados simula preferências por gênero. O ganho mostra que o método recuperou esse padrão neste experimento, não que aumentaria vendas em uma livraria real. Confira as [métricas em JSON](resultados/metricas.json) ou baixe o [relatório HTML](resultados/relatorio.html) para abrir no navegador.

## Arquitetura

| Módulo do curso | Entrega e decisão de arquitetura |
| --- | --- |
| Sistema transacional | **10.800 pedidos** em três bancos SQLite, particionados por leitor. Cada histórico fica em uma única partição, com restrições de integridade locais. |
| Sistema analítico | Um modelo estrela separado agrega pedidos e receita por mês e gênero, sem usar as tabelas operacionais nas consultas analíticas. |
| Alternativa ao relacional | Os **180 títulos** ficam em um catálogo documental JSON, com atributos opcionais de formato e edição. O laboratório não usa um servidor NoSQL. |
| Análise em data lake | Compras e leituras são exportadas para JSONL particionado por mês. Três processos locais calculam os resumos que alimentam o ranking. |

**O que foi verificado:** os totais de pedidos e receita em centavos conferem entre o transacional e o analítico. As contagens de coocorrência das partições também conferem com o cálculo centralizado. Os quatro testes locais incluem integridade transacional, corte temporal, ranking e execução de ponta a ponta.

A execução paralela acontece **em uma única máquina**. O projeto não comprova alta disponibilidade, escala de produção ou desempenho em um cluster. Veja o [diagrama e as decisões](docs/arquitetura.md).

## Como executar

Requisitos: **Python 3.10+**, sem dependências externas. Execute na raiz do repositório:

```bash
python bookstore.py --output execucao --reader 42
python -m unittest discover -s tests -v
```

Abra `execucao/relatorio.html` para ver as cinco recomendações e o resumo de vendas. Use uma pasta de saída nova em cada execução. Para testar o cenário sem histórico, rode `python bookstore.py --output execucao-novo --reader 900`.

## Certificado

**Designing data-intensive applications** · Universidad Nacional Autónoma de México (UNAM), via Coursera · **7 horas** · conclusão em **03/11/2026**.

[Verificar a credencial O2LB8FLGEVH6](https://coursera.org/verify/O2LB8FLGEVH6)

