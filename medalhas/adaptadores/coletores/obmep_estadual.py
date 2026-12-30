"""Coleta as medalhas estaduais/regionais da OBMEP, separadas da premiação nacional.

Fontes oficiais: relatórios por UF, nível e categoria em premiacao.obmep.org.br.
As edições de 2023 e 2024 usam o caminho Regional; a partir de 2025, Estadual.
A edição é descoberta pelo índice oficial, sem manter uma lista fixa de anos.
As listas estaduais não dão direito ao PIC nem integram a premiação nacional/edital IMPA Tech.
"""
from ...dominio.premiacao import BRONZE, OURO, PRATA, UFS, Premiacao
from . import obmep
from .http import baixar

MEDALHAS = {OURO.lower(): OURO, PRATA.lower(): PRATA, BRONZE.lower(): BRONZE}


def prefixo_da_edicao(ano: int) -> str | None:
    """Nome usado pelo portal nos relatórios estaduais/regionais de cada edição."""
    if ano < 2023:
        return None
    return "Regional" if ano <= 2024 else "Estadual"


def coletar(log=print) -> list[Premiacao]:
    """Lê relatórios publicados, incluindo automaticamente novas edições descobertas no índice oficial."""
    premiacoes: list[Premiacao] = []
    for pasta in obmep.pastas_das_edicoes():
        ano_edicao = obmep.ano_da_pasta(pasta)
        if ano_edicao is None:
            continue
        prefixo = prefixo_da_edicao(ano_edicao)
        if not prefixo:
            continue
        quantidade = 0
        for uf in UFS:
            for sufixo, rede in obmep.REDES:
                for nivel in obmep.NIVEIS:
                    url = (f"{obmep.BASE}/{pasta}/verRelatorioPremiados{prefixo}PorNivel-"
                           f"{uf}.{nivel}{sufixo}")
                    pagina = baixar(url, esperado="<table")
                    if not pagina:
                        raise LookupError(f"relatório estadual ausente: {url}")
                    ano, linhas = obmep.ler_relatorio(pagina)
                    if not linhas:
                        raise LookupError(f"relatório estadual sem premiados ou com formato inesperado: {url}")
                    if ano is not None and ano != ano_edicao:
                        raise ValueError(f"{url}: relatório da edição {ano}, esperado {ano_edicao}")
                    ano = ano or ano_edicao
                    for linha in linhas:
                        medalha_bruta = (linha.get("medalha") or "").strip()
                        # Alguns relatórios regionais usam "---" para indicar que a linha
                        # não corresponde a uma medalha. Não pontuar essa linha, mas manter
                        # erro explícito para qualquer outro valor inesperado.
                        if medalha_bruta == "---":
                            log(f"OBMEP estadual: linha sem medalha ignorada ({uf}, nível {nivel}, {linha.get('nome', 'sem nome')})")
                            continue
                        medalha = MEDALHAS.get(medalha_bruta.lower())
                        if not medalha:
                            raise ValueError(f"{url}: medalha estadual desconhecida: {medalha_bruta!r}")
                        uf_linha = (linha.get("uf") or uf).strip().upper()
                        if uf_linha not in UFS or uf_linha != uf:
                            raise ValueError(f"{url}: UF inesperada na linha: {uf_linha!r}")
                        nivel_linha = str(linha.get("nivel") or nivel)
                        if nivel_linha != nivel:
                            raise ValueError(f"{url}: nível {nivel_linha!r} no relatório do nível {nivel}")
                        tipo = (linha.get("tipo") or "").strip().upper()
                        rede_linha = ("Privada" if tipo == "P" else
                                      "Pública" if tipo in ("E", "M", "F") else rede)
                        premiacoes.append({
                            "competicao": "OBMEP-E", "ano": ano, "nivel": nivel_linha,
                            "nome": linha["nome"], "escola": linha.get("escola") or None,
                            "rede": rede_linha, "esfera": obmep.ESFERAS.get(tipo, tipo or None),
                            "municipio": linha.get("municipio") or None, "uf": uf_linha,
                            "premio": medalha, "medalha": medalha, "pontos": None, "fonte": url,
                        })
                        quantidade += 1
        log(f"OBMEP estadual {ano_edicao}: {quantidade} medalhas")
    return premiacoes
