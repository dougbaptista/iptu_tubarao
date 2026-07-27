"""Coordinator: consulta o site da prefeitura e compartilha o resultado."""

from __future__ import annotations

import logging
from datetime import datetime

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    BASE_URL,
    CONF_CPF,
    DOMAIN,
    MAX_RESPONSE_BYTES,
    REQUEST_TIMEOUT,
    UPDATE_INTERVAL,
)
from .parser import (
    CpfNotFoundError,
    Debitos,
    IptuError,
    SiteUnavailableError,
    UnparseableResponseError,
    mask_cpf,
    parse_response,
)

_LOGGER = logging.getLogger(__name__)


def _tamanho_declarado(cabecalho: str | None) -> int | None:
    """Lê o ``Content-Length``, ignorando valor ausente ou malformado."""
    if cabecalho is None:
        return None
    try:
        return int(cabecalho)
    except ValueError:
        return None


async def async_consultar(
    hass: HomeAssistant, session: aiohttp.ClientSession, cpf: str
) -> Debitos:
    """Faz a consulta completa e devolve o resultado já interpretado.

    A sessão precisa manter cookies entre o GET e o POST: o site abre a sessão
    na primeira requisição e só aceita o formulário depois disso.
    """
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)

    async with session.get(BASE_URL, timeout=timeout) as resposta:
        if resposta.status != 200:
            raise SiteUnavailableError(
                f"A página da prefeitura respondeu HTTP {resposta.status}."
            )
        await resposta.read()

    dados = {"documento": cpf, "inscricao": "", "st_menu": "1"}
    async with session.post(BASE_URL, data=dados, timeout=timeout) as resposta:
        if resposta.status != 200:
            raise SiteUnavailableError(
                f"A consulta respondeu HTTP {resposta.status}."
            )

        # Lido do cabeçalho em vez de ``resposta.content_length``: são a mesma
        # informação, mas o header é o que os utilitários de teste do Home
        # Assistant expõem, o que mantém este limite exercitável.
        declarado = _tamanho_declarado(resposta.headers.get("Content-Length"))
        if declarado is not None and declarado > MAX_RESPONSE_BYTES:
            raise SiteUnavailableError(
                f"Resposta de {declarado} bytes, acima do limite."
            )

        bruto = bytearray()
        async for bloco in resposta.content.iter_chunked(65536):
            bruto.extend(bloco)
            if len(bruto) > MAX_RESPONSE_BYTES:
                raise SiteUnavailableError(
                    "Resposta excedeu o limite de tamanho; download interrompido."
                )
        html = bruto.decode("utf-8", "replace")

    # BeautifulSoup sobre ~90 KB é trabalho de CPU: fora do event loop.
    return await hass.async_add_executor_job(parse_response, html)


class IptuTubaraoCoordinator(DataUpdateCoordinator[Debitos]):
    """Consulta os débitos periodicamente."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            # O nome do coordinator aparece em mensagens de log: usar o CPF
            # aqui, como antes, espalhava o dado pessoal pelo log inteiro.
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=UPDATE_INTERVAL,
        )
        self.entry = entry
        self.last_successful_update: datetime | None = None
        # Sessão dedicada: o cookie de sessão do site não deve ir parar na
        # sessão compartilhada do Home Assistant.
        self._session = async_create_clientsession(hass)

    @property
    def cpf(self) -> str:
        """CPF configurado, só dígitos."""
        return self.entry.data[CONF_CPF]

    @property
    def cpf_mascarado(self) -> str:
        """CPF em forma segura para exibição."""
        return mask_cpf(self.cpf)

    async def async_close(self) -> None:
        """Fecha a sessão HTTP. A versão anterior nunca fechava a dela."""
        await self._session.close()

    async def _async_update_data(self) -> Debitos:
        """Consulta os débitos, traduzindo cada falha em mensagem específica."""
        try:
            resultado = await async_consultar(self.hass, self._session, self.cpf)
        except CpfNotFoundError as err:
            raise UpdateFailed(str(err)) from err
        except UnparseableResponseError as err:
            # Erro explícito em vez de zeros silenciosos: um R$ 0,00 falso é
            # indistinguível de "está tudo pago".
            raise UpdateFailed(str(err)) from err
        except IptuError as err:
            raise UpdateFailed(str(err)) from err
        except aiohttp.ClientError as err:
            raise UpdateFailed(f"Erro de rede ao consultar a prefeitura: {err}") from err
        except TimeoutError as err:
            raise UpdateFailed("Tempo esgotado ao consultar a prefeitura.") from err
        except Exception as err:  # noqa: BLE001 - site externo
            _LOGGER.exception("Falha inesperada ao consultar o IPTU")
            raise UpdateFailed(f"Falha inesperada: {err}") from err

        self.last_successful_update = dt_util.utcnow()
        return resultado
