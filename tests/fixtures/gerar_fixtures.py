"""Gera as fixtures de página com débitos a partir de ``sem_debitos.html``.

    python tests/fixtures/gerar_fixtures.py

A marcação da tabela reproduz a de uma resposta real do site, observada em
27/07/2026 para uma dívida de coleta de lixo parcelada. Os valores, as datas e
os identificadores são inventados: a resposta real embute uma credencial de
acesso ao Domicílio Tributário Eletrônico do contribuinte e não pode entrar num
repositório público. Veja o README desta pasta.

Se o site mudar de layout, capture uma resposta nova, compare a marcação e
ajuste este gerador — não edite o HTML na mão.
"""

from __future__ import annotations

import pathlib

FIXTURES = pathlib.Path(__file__).resolve().parent

PARCELAS = [
    ("1", "10/02/2026", "100,00"),
    ("2", "10/03/2026", "100,00"),
    ("3", "10/04/2026", "100,00"),
]

TOTAL_PRINCIPAL = "300,00"
MULTA = "2,00"
JUROS = "10,00"
CORRECAO = "3,00"
TOTAL_GERAL = "315,00"
TOTAL_UNICA = "285,00"

COL_VALOR = 'class="d-none d-lg-table-cell pt-2 d-print-table-cell"'
BORDA = 'style="border-top:#999999 1px solid;"'

# Pontos de corte no HTML real: o cartão com a mensagem de "sem débitos".
INICIO = '<div class="card border-left-primary shadow  py-2">'
FIM = "</div>\n\n\n    \n</div>   \n</div>"


def linha_parcela(numero: str, vencimento: str, valor: str) -> str:
    """Uma parcela, com o formulário de boleto que a página real traz junto.

    Os ``<input>`` escondidos ficam de propósito: têm valores monetários e uma
    data no atributo ``value``, e o parser não pode confundi-los com os totais
    nem com os vencimentos.
    """
    identificador = f"1000000{numero}"
    return f"""
        <tr>
          <td class="pt-2"><div align="center">2026</div></td>
          <td class="d-none d-lg-table-cell pt-2 "><div align="left">COLETA DE LIXO - INDIVIDUAL</div></td>
          <td class="d-lg-none pt-2"><div align="left">C.LX</div></td>
          <td class="d-none d-lg-table-cell pt-2 d-print-table-cell"><div align="center">{numero}</div></td>
          <td class="d-none d-lg-table-cell pt-2 d-print-table-cell"><div align="center">N&Atilde;O</div></td>
          <td class="pt-2"><div align="center">{vencimento}</div></td>
          <td {COL_VALOR}><div align="right">{valor}</div></td>
          <td {COL_VALOR}><div align="right">0,00</div></td>
          <td {COL_VALOR}><div align="right">0,00</div></td>
          <td {COL_VALOR}><div align="right">0,00</div></td>
          <td><div align="right">{valor}</div></td>
          <td>
            <form action="emissao_boleto.php?cartao=1" method="post" id="AForm{identificador}" name="AForm{identificador}" target="_blank">
              <input type="hidden" name="id_dividasparcelas" value="{identificador}" />
              <input type="hidden" name="nr_parcela" value="{numero}" />
              <input type="hidden" name="st_unica" value="0" />
              <input type="hidden" name="dt_corrige" value="27/01/2026" />
              <input type="hidden" name="ds_divida" value="COLETA DE LIXO - INDIVIDUAL" />
              <input type="hidden" name="vl_multa" value="0,00" />
              <input type="hidden" name="vl_juros" value="0,00" />
              <input type="hidden" name="vl_correcao" value="0,00" />
              <input type="hidden" name="vl_total_{identificador}" id="vl_total_{identificador}" value="{valor}" />
              <input type="hidden" name="id_imobiliario" value="999999" />
              <button type="submit" value="0" id="bt_boleto" name="bt_boleto" class="btn btn-light btn-sm d-print-none">
                <span class="text-xs">Boleto</span>
              </button>
            </form>
          </td>
        </tr>"""


def linha_totais() -> str:
    """Linha de totais: quatro parciais com borda e o total geral por último.

    A ordem importa. O parser lê como "total sem desconto" o último valor com
    ``border-top`` da página.
    """
    return f"""
        <tr>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td class="pt-2"><div align="right" class="text-nowrap"><b>VALORES TOTAIS:</b></div></td>
          <td {COL_VALOR}><b><div align="right" {BORDA}>{TOTAL_PRINCIPAL}</div></b></td>
          <td {COL_VALOR}><b><div align="right" {BORDA}>{MULTA}</div></b></td>
          <td {COL_VALOR}><b><div align="right" {BORDA}>{JUROS}</div></b></td>
          <td {COL_VALOR}><b><div align="right" {BORDA}>{CORRECAO}</div></b></td>
          <td class="pt-2"><b><div align="right" {BORDA}>{TOTAL_GERAL}</div></b></td>
          <td>&nbsp;</td>
        </tr>"""


def linha_cota_unica() -> str:
    """Cota única — a única linha sem respaldo numa captura real.

    Fica deliberadamente sem ``border-top``: com ela, passaria a ser o último
    valor com borda da página e roubaria a leitura do total geral.
    """
    return f"""
        <tr>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td class="pt-2"><div align="right" class="text-nowrap"><b>VALOR TOTAL &Uacute;NICA:</b></div></td>
          <td {COL_VALOR}><b><div align="right">{TOTAL_UNICA}</div></b></td>
          <td>&nbsp;</td>
        </tr>"""


def tabela(com_cota_unica: bool) -> str:
    linhas = "".join(linha_parcela(*parcela) for parcela in PARCELAS)
    extra = linha_cota_unica() if com_cota_unica else ""
    return f"""<div class="card shadow mb-4">
      <div class="card-body table-responsive">
        <table class="table table-sm table-hover" id="tabela_debitos" width="100%">
          <thead>
            <tr>
              <th><div align="center">Ano</div></th>
              <th class="d-none d-lg-table-cell"><div align="left">D&iacute;vida</div></th>
              <th class="d-lg-none"><div align="left">Div.</div></th>
              <th class="d-none d-lg-table-cell"><div align="center">Parcela</div></th>
              <th class="d-none d-lg-table-cell"><div align="center">&Uacute;nica</div></th>
              <th><div align="center">Vencimento</div></th>
              <th class="d-none d-lg-table-cell"><div align="right">Valor</div></th>
              <th class="d-none d-lg-table-cell"><div align="right">Multa</div></th>
              <th class="d-none d-lg-table-cell"><div align="right">Juros</div></th>
              <th class="d-none d-lg-table-cell"><div align="right">Corre&ccedil;&atilde;o</div></th>
              <th><div align="right">Total</div></th>
              <th><div align="center">Boleto</div></th>
            </tr>
          </thead>
          <tbody>{linhas}{linha_totais()}{extra}
          </tbody>
        </table>
      </div>
    </div>"""


def main() -> None:
    base = (FIXTURES / "sem_debitos.html").read_text(encoding="utf-8")
    inicio = base.index(INICIO)
    fim = base.index(FIM, inicio)

    for nome, com_unica in [("com_debitos", False), ("com_debitos_cota_unica", True)]:
        saida = base[:inicio] + tabela(com_unica) + "\n" + base[fim + len("</div>") :]
        assert "localizados" not in saida.lower(), "sobrou a mensagem de sem débitos"
        destino = FIXTURES / f"{nome}.html"
        destino.write_text(saida, encoding="utf-8", newline="")
        print(f"{destino.name}: {len(saida)} caracteres")


if __name__ == "__main__":
    main()
