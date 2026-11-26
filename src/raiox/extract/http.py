"""Cliente HTTP compartilhado, com retry e backoff exponencial."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

log = logging.getLogger(__name__)

USER_AGENT = "raio-x-inflacao/0.1 (+pipeline de dados publicos)"
STATUS_RETENTAVEIS = {429, 500, 502, 503, 504}


def novo_cliente(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(60.0, connect=15.0),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
        transport=transport,
    )


def get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    tentativas: int = 4,
    espera_base: float = 2.0,
) -> Any:
    """GET que devolve JSON, retentando erros de rede e respostas 429/5xx."""
    for tentativa in range(1, tentativas + 1):
        try:
            resp = client.get(url, params=params)
            if resp.status_code in STATUS_RETENTAVEIS:
                raise httpx.HTTPStatusError(f"status {resp.status_code}", request=resp.request, response=resp)
            resp.raise_for_status()
            return resp.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            retentavel = not isinstance(exc, httpx.HTTPStatusError) or (exc.response.status_code in STATUS_RETENTAVEIS)
            if not retentavel or tentativa == tentativas:
                raise
            espera = espera_base * 2 ** (tentativa - 1)
            log.warning("Falha em %s (%s). Nova tentativa em %.0fs", url, exc, espera)
            time.sleep(espera)
    raise RuntimeError("inalcançável")
