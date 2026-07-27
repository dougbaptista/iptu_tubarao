# Fixtures HTML

Respostas do site da Prefeitura de Tubarão usadas pelos testes do `parser`.

| Arquivo | O que representa |
|---|---|
| `pagina_inicial.html` | `GET` da página, antes de qualquer consulta — só o formulário |
| `cpf_invalido.html` | `POST` com CPF não cadastrado ("as informações de acesso estão inválidas") |
| `sem_debitos.html` | `POST` com CPF válido e nada em aberto |
| `com_debitos.html` | `POST` com CPF válido e três parcelas de coleta de lixo em aberto |
| `com_debitos_cota_unica.html` | o mesmo, com a linha de cota única |

## Procedência

As três primeiras são capturas diretas do site.

As duas de débitos são **montadas**: partem do `sem_debitos.html` real, com o
bloco "Não foram localizados débitos" substituído por uma tabela de parcelas.
A marcação dessa tabela reproduz a de uma resposta real observada em
27/07/2026, para uma dívida de coleta de lixo parcelada — mas os valores, as
datas e os identificadores são inventados.

A resposta real não entrou no repositório de propósito: além do nome e do CPF,
ela embute uma credencial de acesso automático à caixa do Domicílio Tributário
Eletrônico do contribuinte, o código do imóvel e os identificadores internos de
cada parcela. Este repositório é público.

Os detalhes de marcação que vieram da observação, e que os testes dependem:

- o rótulo fica dentro de um `<div>` no `<td>`, com o valor no `<td>` seguinte,
  também embrulhado em `<div>`;
- a linha de totais tem quatro colunas com `border-top` (principal, multa,
  juros e correção) e, por último, o total geral — também com `border-top`. É
  esse último que o parser lê como "valor total sem desconto";
- os vencimentos aparecem em `<div align="center">`;
- cada parcela carrega um formulário de boleto com `<input>` escondidos cujos
  `value` contêm valores monetários e uma data. Eles estão nas fixtures de
  propósito: o parser não pode confundi-los com os totais nem com os
  vencimentos.

A única parte sem respaldo em captura é a linha `VALOR TOTAL ÚNICA:` do
`com_debitos_cota_unica.html`. A dívida observada era parcelada e não tinha
cota única — é justamente o que o `com_debitos.html` cobre, e o motivo de
`valor_taxa_unica` ficar desconhecido em vez de `0,00`. A linha foi montada por
analogia com a de `VALORES TOTAIS:`, que essa sim foi observada.

## Regenerar

As duas fixtures de débitos são geradas por script a partir do
`sem_debitos.html`. Se o layout do site mudar, o caminho é capturar uma
resposta nova, conferir em que a marcação difere e ajustar o gerador — não
editar o HTML na mão.

## Anonimização

Todas as fixtures têm o nome do contribuinte como `FULANO DE TAL` e o CPF como
`00000000000`. **Confira isso antes de acrescentar qualquer captura nova**, e
não só o nome e o CPF: a página traz também `id_imobiliario`,
`id_dividasparcelas`, código de contribuinte, tokens de comunicação e o campo
`password` do login automático do DTE.
