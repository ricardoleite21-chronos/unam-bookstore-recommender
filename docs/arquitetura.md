# Decisões de arquitetura

O objetivo público do projeto é recomendar leituras a partir de vendas armazenadas em uma base distribuída. A reprodução trabalha com armazenamento particionado e três processos locais. Não é uma implantação Hortonworks/Hadoop nem reproduz uma atividade avaliativa palavra por palavra.

```mermaid
flowchart LR
  A[Pedidos sintéticos] --> B[3 bancos SQLite por leitor]
  B --> C[3 processos: contagens e pares]
  D[Leituras sintéticas] --> E[Lake JSONL por mês]
  A --> E
  C --> F[Agregação das partições]
  E --> F
  E --> G[Modelo estrela: receita e volume]
  F --> H[Ranking Top 5 e validação temporal]
  G --> I[Relatório HTML]
  H --> I
```

| Módulo da UNAM | Entrega do laboratório | Decisão |
|---|---|---|
| Sistema transacional | Pedidos e restrições de integridade por partição | Usar chave de pedido, relacionamento com catálogo e transações locais; rotear pelo ID do leitor. |
| Sistema analítico | Fato de vendas e dimensões de livro e data em SQLite separado | Isolar consultas históricas do registro de pedidos; medir receita e volume por gênero e mês. |
| Alternativa ao relacional | Catálogo documental JSON com atributos de edição e formato opcionais | Um documento facilita evolução por tipo de livro; JSON é a implementação local, não um servidor MongoDB. Atributos que exijam integridade ficam no relacional. |
| Analytics no data lake | Compras e leituras em JSONL particionado por mês; resumos locais agregados em paralelo | Preservar eventos semiestruturados e combinar contagens por livro e par. |

## Controles e limites

- Particionar por leitor evita repartir o mesmo histórico entre trabalhadores. Identificação de duplicidade de leitores entre partições impede agregação silenciosamente parcial.
- Transações e restrições valem **em cada banco**, não entre servidores. O projeto não promete transações globais, replicação, failover ou atomicidade do lote inteiro; o caminho de saída deve ser novo.
- Compras são reconciliadas por contagem e centavos entre bases transacionais e modelo analítico. A coocorrência agregada é conferida contra cálculo centralizado.
- Usa passado anterior a 1º de março e valida com compras a partir do corte; eventos futuros nunca alimentam a recomendação. Contagens de leituras e compras do mesmo livro não duplicam um item no perfil. Se não houver histórico, o ranking usa popularidade.
- O plano para múltiplas máquinas é manter a chave de partição, usar um banco distribuído/serviço que suporte o volume medido e mover eventos para armazenamento de objetos com catálogo. Antes, medir tamanho das partições, tempo de agregação e latência de entrega. Não há benchmark de escala, custo ou SLA neste laboratório.
- Os dados foram gerados com preferências por gênero. A vantagem sobre popularidade mede capacidade de recuperar esse padrão sintético; não é estimativa de impacto comercial.
