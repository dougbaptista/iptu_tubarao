"""Configuração comum dos testes.

O ``parser`` é carregado direto do arquivo, sem passar pelo pacote: importar
``custom_components.iptu_tubarao`` executaria o ``__init__.py`` da integração,
que depende do Home Assistant. Como ``parser.py`` não importa nada do HA, esta
suíte roda só com ``pytest`` e ``beautifulsoup4`` — não é preciso ter um
ambiente Home Assistant montado para validar a leitura da página.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _carregar_parser() -> ModuleType:
    caminho = RAIZ / "custom_components" / "iptu_tubarao" / "parser.py"
    spec = importlib.util.spec_from_file_location("iptu_tubarao_parser", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    # Registrar antes de executar: o @dataclass de ``Debitos`` consulta
    # ``sys.modules[cls.__module__]`` e estoura se o módulo ainda não estiver lá.
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


parser = _carregar_parser()


@pytest.fixture
def html():
    """Devolve o conteúdo de uma fixture de ``tests/fixtures`` pelo nome."""

    def _ler(nome: str) -> str:
        return (FIXTURES / f"{nome}.html").read_text(encoding="utf-8")

    return _ler
