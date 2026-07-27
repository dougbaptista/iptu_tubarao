"""Testes das traduções.

Uma chave de erro que o ``config_flow`` devolve e a tradução não tem aparece
na interface como o literal cru (``cpf_not_found``) — feio e inútil para quem
está tentando configurar. Como o vínculo entre os dois arquivos é só uma
string, nada além destes testes o mantém de pé.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import const

INTEGRACAO = (
    Path(__file__).resolve().parents[1] / "custom_components" / "iptu_tubarao"
)
STRINGS = INTEGRACAO / "strings.json"
TRADUCOES = sorted((INTEGRACAO / "translations").glob("*.json"))

# Idiomas obrigatórios: pt-BR é o público real da integração; en é o fallback
# do Home Assistant para qualquer outro idioma.
IDIOMAS_OBRIGATORIOS = {"en", "pt-BR"}

CONFIG_FLOW = (INTEGRACAO / "config_flow.py").read_text(encoding="utf-8")


def _carregar(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _chaves(dado, prefixo: str = "") -> set[str]:
    """Achata o dicionário em chaves pontuadas: ``config.error.unknown``."""
    if not isinstance(dado, dict):
        return {prefixo}
    return {
        chave
        for nome, valor in dado.items()
        for chave in _chaves(valor, f"{prefixo}.{nome}" if prefixo else nome)
    }


def _erros_do_config_flow() -> set[str]:
    """Chaves de erro que o fluxo pode devolver.

    ``_async_verificar`` devolve literais e ``async_step_user`` atribui um
    literal a ``errors["base"]``; os dois formatos são cobertos.
    """
    retornados = set(re.findall(r'^\s*return "([a-z_]+)"', CONFIG_FLOW, re.MULTILINE))
    atribuidos = set(re.findall(r'errors\["base"\] = "([a-z_]+)"', CONFIG_FLOW))
    return retornados | atribuidos


def test_arquivos_de_traducao_existem():
    assert STRINGS.is_file(), "falta strings.json na raiz da integração"
    assert {caminho.stem for caminho in TRADUCOES} >= IDIOMAS_OBRIGATORIOS


def test_config_flow_declara_erros():
    """Guarda-costas do próprio teste seguinte: a regex precisa achar algo."""
    assert _erros_do_config_flow(), "nenhuma chave de erro extraída do config_flow"


@pytest.mark.parametrize("caminho", [STRINGS, *TRADUCOES], ids=lambda p: p.name)
def test_toda_chave_de_erro_do_fluxo_esta_traduzida(caminho):
    erros = _carregar(caminho)["config"]["error"]
    faltando = _erros_do_config_flow() - set(erros)

    assert not faltando, f"{caminho.name} não traduz: {sorted(faltando)}"


@pytest.mark.parametrize("caminho", [STRINGS, *TRADUCOES], ids=lambda p: p.name)
def test_nenhuma_traducao_de_erro_sobrando(caminho):
    """Chave órfã é sinal de refatoração pela metade."""
    erros = _carregar(caminho)["config"]["error"]
    sobrando = set(erros) - _erros_do_config_flow()

    assert not sobrando, f"{caminho.name} traduz erros que não existem: {sorted(sobrando)}"


@pytest.mark.parametrize("caminho", TRADUCOES, ids=lambda p: p.name)
def test_traducoes_tem_a_mesma_estrutura_de_strings_json(caminho):
    esperadas = _chaves(_carregar(STRINGS))
    obtidas = _chaves(_carregar(caminho))

    assert obtidas == esperadas, (
        f"{caminho.name} diverge de strings.json — "
        f"faltando: {sorted(esperadas - obtidas)}, "
        f"sobrando: {sorted(obtidas - esperadas)}"
    )


@pytest.mark.parametrize("caminho", [STRINGS, *TRADUCOES], ids=lambda p: p.name)
def test_todo_estado_do_sensor_de_status_esta_traduzido(caminho):
    """Sensor de enumeração sem tradução mostra o valor cru.

    O painel exibia ``sem_debito`` em vez de "Sem débito". Como o vínculo é a
    string do ``translation_key``, uma renomeação silenciosa volta ao estado
    anterior sem nenhum erro — daí este teste.
    """
    estados = _carregar(caminho)["entity"]["sensor"][const.KEY_STATUS]["state"]

    assert set(estados) == {const.STATUS_COM_DEBITO, const.STATUS_SEM_DEBITO}


def test_sensor_de_status_declara_translation_key():
    """As traduções de estado só valem se o sensor apontar para elas."""
    sensor = (INTEGRACAO / "sensor.py").read_text(encoding="utf-8")

    assert "translation_key=KEY_STATUS" in sensor


@pytest.mark.parametrize("caminho", [STRINGS, *TRADUCOES], ids=lambda p: p.name)
def test_nenhum_texto_vazio(caminho):
    vazias = [
        chave
        for chave in _chaves(_carregar(caminho))
        if not _resolver(_carregar(caminho), chave).strip()
    ]

    assert not vazias, f"{caminho.name} tem textos vazios: {vazias}"


def _resolver(dado: dict, chave: str) -> str:
    for parte in chave.split("."):
        dado = dado[parte]
    return dado
