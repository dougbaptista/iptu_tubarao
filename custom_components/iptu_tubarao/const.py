"""Constantes da integração IPTU Tubarão."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "iptu_tubarao"
PLATFORMS: Final = ["sensor"]

CONF_CPF: Final = "cpf"

BASE_URL: Final = (
    "https://tubarao-sc.prefeituramoderna.com.br/meuiptu/index.php?cidade=tubarao"
)
ALLOWED_HOST: Final = "tubarao-sc.prefeituramoderna.com.br"

# O IPTU muda de situação no máximo algumas vezes por ano. Duas consultas por
# dia são de sobra e mantêm o peso sobre o site da prefeitura desprezível.
UPDATE_INTERVAL: Final = timedelta(hours=12)

REQUEST_TIMEOUT: Final = 30
MAX_RESPONSE_BYTES: Final = 10 * 1024 * 1024

# Chaves dos sensores. Compõem o unique_id junto do entry_id.
KEY_CPF: Final = "cpf"
KEY_OWNER: Final = "nome"
KEY_STATUS: Final = "status"
KEY_TOTAL: Final = "valores_totais"
KEY_TOTAL_UNICA: Final = "valor_taxa_unica"
KEY_TOTAL_SEM_DESCONTO: Final = "valor_total_sem_desconto"
KEY_NEXT_DUE: Final = "proxima_data_vencimento"

# unique_ids usados até a v1.4.1, para migração. Traziam o CPF em claro.
LEGACY_KEYS: Final = {
    KEY_CPF: "cpf",
    KEY_OWNER: "nome",
    KEY_STATUS: "status",
    KEY_TOTAL: "valores_totais",
    KEY_TOTAL_UNICA: "valor_taxa_unica",
    KEY_TOTAL_SEM_DESCONTO: "valor_total_sem_desconto",
    KEY_NEXT_DUE: "proxima_data_vencimento",
}

STATUS_COM_DEBITO: Final = "com_debito"
STATUS_SEM_DEBITO: Final = "sem_debito"
