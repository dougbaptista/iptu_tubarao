"""Fluxo de configuração da integração IPTU Tubarão."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .const import CONF_CPF, DOMAIN
from .coordinator import async_consultar
from .parser import (
    CpfNotFoundError,
    SiteUnavailableError,
    UnparseableResponseError,
    is_valid_cpf,
    mask_cpf,
    parse_cpf_digits,
)

_LOGGER = logging.getLogger(__name__)

SCHEMA = vol.Schema({vol.Required(CONF_CPF): str})


class IptuTubaraoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configuração inicial."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pede o CPF, valida localmente e confirma junto à prefeitura."""
        errors: dict[str, str] = {}

        if user_input is not None:
            cpf = parse_cpf_digits(user_input[CONF_CPF])

            if not is_valid_cpf(cpf):
                # Verificação dos dígitos verificadores, local e instantânea.
                errors["base"] = "invalid_cpf"
            else:
                await self.async_set_unique_id(cpf)
                self._abort_if_unique_id_configured()

                erro = await self._async_verificar(cpf)
                if erro:
                    errors["base"] = erro
                else:
                    return self.async_create_entry(
                        # O título aparece na UI e nos logs: CPF mascarado.
                        title=f"IPTU Tubarão ({mask_cpf(cpf)})",
                        data={CONF_CPF: cpf},
                    )

        return self.async_show_form(
            step_id="user", data_schema=SCHEMA, errors=errors
        )

    async def _async_verificar(self, cpf: str) -> str | None:
        """Confirma o CPF no site. Devolve a chave do erro, ou None.

        Distingue "CPF não cadastrado" de "site fora do ar": a versão anterior
        tratava qualquer falha de rede como CPF inválido, mandando o usuário
        conferir um número que estava certo.
        """
        session = async_create_clientsession(self.hass)
        try:
            await async_consultar(self.hass, session, cpf)
        except CpfNotFoundError:
            return "cpf_not_found"
        except UnparseableResponseError:
            return "unexpected_layout"
        except (SiteUnavailableError, aiohttp.ClientError, TimeoutError):
            # SiteUnavailableError cobre o site no ar mas respondendo errado
            # (um HTTP 500, por exemplo). Sem ele a resposta caía em "unknown",
            # que manda o usuário procurar nos logs um problema que não é dele.
            return "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Falha inesperada ao validar o CPF")
            return "unknown"
        finally:
            await session.close()
        return None
