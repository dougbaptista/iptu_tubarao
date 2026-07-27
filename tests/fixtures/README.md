# Fixtures HTML

Respostas do site da Prefeitura de Tubarão usadas pelos testes do `parser`.

| Arquivo | Origem | O que representa |
|---|---|---|
| `pagina_inicial.html` | capturado do site | `GET` da página, antes de qualquer consulta — só o formulário |
| `cpf_invalido.html` | capturado do site | `POST` com CPF não cadastrado ("as informações de acesso estão inválidas") |
| `sem_debitos.html` | capturado do site | `POST` com CPF válido e nada em aberto |
| `com_debitos.html` | **sintético** | `POST` com CPF válido e três parcelas em aberto |

## Sobre `com_debitos.html`

Não é uma captura: é o `sem_debitos.html` real com o bloco "Não foram
localizados débitos" substituído por uma tabela de parcelas. A marcação da
tabela reproduz os seletores que a versão pré-refatoração da integração raspava
do site em produção (`git show b675ddb:custom_components/iptu_tubarao/sensor.py`):

- `<td>VALORES TOTAIS:</td><td>valor</td>`
- `<td>VALOR TOTAL ÚNICA:</td><td>valor</td>`
- `<td class="pt-2">` contendo `<div align="center">dd/mm/aaaa</div>`
- `<div style="border-top:#999999 1px solid;">` no último total da coluna

Ou seja, o esqueleto veio de código que comprovadamente funcionava contra a
página real, mas os valores e as datas foram inventados.

**Se você conseguir capturar uma página real com débitos, troque este arquivo
por ela** — é a única fixture cuja fidelidade não está garantida, e justamente
a do caminho mais crítico do parser.

## Anonimização

Todas as fixtures tiveram o nome do contribuinte trocado por `FULANO DE TAL` e
o CPF por `00000000000`. Confira isso antes de acrescentar qualquer captura
nova: estes arquivos vão para o repositório público.
