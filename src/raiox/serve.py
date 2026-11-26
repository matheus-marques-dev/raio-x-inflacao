"""Agenda o pipeline para rodar todo dia às 10h (horário de Brasília).

O IBGE divulga o IPCA por volta das 9h; rodar às 10h pega o dado no mesmo dia.
"""

from raiox.pipeline import pipeline

if __name__ == "__main__":
    pipeline.serve(
        name="diario",
        cron="0 10 * * *",
        timezone="America/Sao_Paulo",
        tags=["etl", "inflacao"],
    )
