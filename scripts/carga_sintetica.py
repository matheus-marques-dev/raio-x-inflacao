"""Roda o pipeline completo contra APIs simuladas (dados sintéticos).

Uso: python scripts/carga_sintetica.py

Útil para o CI e para ver o dashboard funcionando sem internet.
Os números gerados NÃO são dados oficiais.
"""

import logging

from raiox.pipeline import pipeline
from raiox.sintetico import transporte_sintetico

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.warning("Carregando DADOS SINTÉTICOS (não oficiais) para teste/demonstração")
    resultado = pipeline(notificar=False, transport=transporte_sintetico())
    print(resultado)
