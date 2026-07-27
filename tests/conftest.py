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

# Torna ``custom_components.iptu_tubarao`` importável nos testes que rodam com
# o Home Assistant de verdade, e é também por onde o loader do HA descobre a
# integração ao montar a instância de teste.
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def _carregar_avulso(nome: str) -> ModuleType:
    """Importa um módulo da integração sem passar pelo pacote.

    ``parser`` e ``const`` só dependem da biblioteca padrão e do BeautifulSoup,
    mas importá-los por ``custom_components.iptu_tubarao`` executaria o
    ``__init__.py`` da integração, que exige o Home Assistant.
    """
    caminho = RAIZ / "custom_components" / "iptu_tubarao" / f"{nome}.py"
    spec = importlib.util.spec_from_file_location(f"iptu_tubarao_{nome}", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    # Registrar antes de executar: o @dataclass de ``Debitos`` consulta
    # ``sys.modules[cls.__module__]`` e estoura se o módulo ainda não estiver lá.
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


parser = _carregar_avulso("parser")
const = _carregar_avulso("const")


# Tudo daqui até o fim deste bloco existe só para acomodar o
# pytest-homeassistant-custom-component na Windows. Sem ele instalado, sobra a
# suíte do parser, que não precisa de nada disso.
COM_HOME_ASSISTANT = (
    importlib.util.find_spec("pytest_homeassistant_custom_component") is not None
)

try:
    import pytest_socket
except ImportError:  # ambiente enxuto, só com pytest e beautifulsoup4
    pytest_socket = None


def _restringir_socket_ao_loopback(allow_unix_socket: bool = False) -> None:
    """Troca a proibição total de sockets por uma lista de hosts permitidos.

    O pytest-homeassistant-custom-component chama
    ``disable_socket(allow_unix_socket=True)``, que substitui ``socket.socket``
    por uma classe que recusa qualquer criação fora do domínio unix. No Windows
    isso inviabiliza toda a suíte: o ProactorEventLoop monta o self-pipe dele
    com ``socket.socketpair()``, que sem AF_UNIX cai em AF_INET e esbarra no
    bloqueio — antes de o teste sequer começar.

    ``socket_allow_hosts`` protege o que realmente importa: em vez de impedir a
    criação do socket, ele intercepta o ``connect`` e só deixa passar os hosts
    listados. Uma requisição que escape para o site da prefeitura continua
    barrada; o loopback do event loop passa.

    A substituição é feita na importação do conftest porque a ordem dos hooks
    não permite corrigir isso depois: o ``pytest_runtest_setup`` do próprio
    pytest é quem monta as fixtures, e ele roda antes de qualquer hook nosso
    marcado como ``trylast``.
    """
    pytest_socket.socket_allow_hosts(
        ["127.0.0.1", "::1"], allow_unix_socket=allow_unix_socket
    )


if pytest_socket is not None:
    pytest_socket.disable_socket = _restringir_socket_ao_loopback


def _usar_selector_event_loop() -> None:
    """Troca o event loop dos testes para SelectorEventLoop na Windows.

    ``async_create_clientsession`` monta um TCPConnector, e o resolvedor de DNS
    dele (aiodns) recusa o ProactorEventLoop, que é o padrão na Windows. Como o
    pytest-homeassistant-custom-component fixa a política do Home Assistant e
    ainda anula ``asyncio.set_event_loop_policy``, o ajuste possível é trocar a
    fábrica de loops da política que já está instalada.

    Só afeta os testes, e o que se perde no SelectorEventLoop — suporte a
    subprocessos — nada aqui usa.
    """
    import asyncio

    asyncio.get_event_loop_policy()._loop_factory = asyncio.SelectorEventLoop


if COM_HOME_ASSISTANT and sys.platform == "win32":
    _usar_selector_event_loop()


def _preaquecer_thread_do_pycares() -> None:
    """Sobe antes da suíte a thread daemon que o pycares cria sob demanda.

    O pycares mantém um único worker para destruir canais de DNS, criado na
    primeira destruição de canal — que cai no meio de um teste qualquer. O
    detector de vazamentos do phacc fotografa as threads antes e depois de cada
    teste e reprova a que apareceu no meio, ainda que não seja nossa e nem seja
    um vazamento. Subindo-a antes, ela entra no retrato inicial.
    """
    try:
        import pycares
    except ImportError:
        return
    pycares._shutdown_manager.start()


_preaquecer_thread_do_pycares()


def ler_fixture(nome: str) -> str:
    """Conteúdo de uma fixture de ``tests/fixtures`` pelo nome, sem extensão."""
    return (FIXTURES / f"{nome}.html").read_text(encoding="utf-8")


@pytest.fixture
def html():
    """Versão em fixture de :func:`ler_fixture`."""
    return ler_fixture


@pytest.fixture
def sessao_mockada(aioclient_mock, monkeypatch):
    """Aponta a integração para a sessão HTTP mockada do Home Assistant.

    ``async_create_clientsession`` monta um TCPConnector de verdade, e o
    resolvedor de DNS por trás dele (pycares) deixa uma thread viva que o
    detector de vazamentos do phacc acusa no fim de cada teste. O
    ``aioclient_mock`` já substitui ``_async_create_clientsession``; basta
    apontar os nossos módulos para ele.

    Só é usada pelos testes que sobem o Home Assistant — nada aqui é importado
    quando a suíte roda no ambiente enxuto.
    """
    from homeassistant.helpers import aiohttp_client

    from custom_components.iptu_tubarao import config_flow, coordinator

    for modulo in (config_flow, coordinator):
        monkeypatch.setattr(
            modulo,
            "async_create_clientsession",
            aiohttp_client._async_create_clientsession,
        )
    return aioclient_mock
