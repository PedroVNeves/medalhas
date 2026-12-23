"""Coletor das outras competições nacionais ligadas à associação que organiza a OBM: o Torneio Meninas na
Matemática (TM²).

Cada competição tem um índice com o link de cada edição, e cada edição é uma página no formato da OBM: uma tabela por
nível. Os nomes das colunas mudam de ano a ano (COLUNAS). Nenhuma lista informa a escola.
"""
import re
from dataclasses import dataclass, field

from ...dominio.premiacao import Premiacao
from .html import nota, registrar_periodo, texto
from .http import baixar
from .obm import COLUNAS as COLUNAS_OBM
from .obm import NIVEIS as NIVEIS_OBM
from .obm import categoria_do_premio, ler_pagina, separar_cidade

COLUNAS = {**COLUNAS_OBM, "prêmios": "premio", "premiação": "premio", "cidade/estado": "cidade"}


@dataclass(frozen=True)
class Competicao:
    """Onde estão as listas de uma competição e o que é próprio dela."""
    indice: str
    titulo: str                              # trecho do texto do link de cada edição no índice
    colunas: dict[str, str | None] = field(default_factory=lambda: COLUNAS)
    niveis: list[tuple[str, str]] = field(default_factory=lambda: NIVEIS_OBM)


COMPETICOES = {
    # de 2021 a 2024 os níveis eram A (8º e 9º anos) e B (ensino médio). Em 2021, a tabela do nível B chama de
    # "Nascimento" a coluna que traz a cidade
    "TM2": Competicao("https://www.tm2.org.br/premiacao/", "Torneio Meninas na Matemática",
                      colunas={**COLUNAS, "nascimento": "cidade"},
                      niveis=[*NIVEIS_OBM, (r"n[íi]vel\s*A\b", "A"), (r"n[íi]vel\s*B\b", "B")]),
}


def edicoes(indice: str, titulo: str) -> list[tuple[int, str]]:
    """(ano, endereço) de cada edição linkada no índice, da mais antiga para a mais nova. O ano vem do texto do link:
    o endereço pode trazer outro."""
    achadas = {}
    for url, conteudo in re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>', indice, re.S | re.I):
        rotulo = texto(conteudo)
        ano = re.search(r"\b(20\d\d)$", rotulo)
        if ano and titulo in rotulo:
            achadas[url] = int(ano.group(1))
    return sorted((ano, url) for url, ano in achadas.items())


def _premiacao(sigla: str, ano: int, r: dict, url: str) -> Premiacao:
    """Linha de uma lista no formato do domínio. O texto do prêmio só fica quando diz mais que a categoria ("Ouro
    especial"): "OURO" e "Menção" são só outro jeito de escrevê-la."""
    premio = r.get("premio") or ""
    medalha = categoria_do_premio(premio)
    if premio.lower() in ("ouro", "prata", "bronze", "menção", "menção honrosa"):
        premio = medalha
    municipio, uf = separar_cidade(re.sub(r"(?<=\()\s+|\s+(?=\))", "", r.get("cidade") or ""))   # "Recife ( PE )"
    return {
        "competicao": sigla, "ano": ano, "nivel": r.get("nivel"), "nome": r["nome"],
        "escola": None, "rede": None, "esfera": None,
        "municipio": municipio, "uf": (r.get("estado") or "").strip().upper() or uf,
        "premio": premio or None, "medalha": medalha, "pontos": nota(r.get("pontos")), "fonte": url,
    }


def coletar(sigla: str, log=print) -> list[Premiacao]:
    """Premiações de todas as edições da competição `sigla` (uma de COMPETICOES).

    Uma edição que está no índice e não abre, ou vem sem premiados, levanta LookupError: são poucas listas, e uma a
    menos passaria despercebida."""
    c = COMPETICOES[sigla]
    indice = baixar(c.indice, esperado=c.titulo, renovar=True) or ""   # todo ano ganha uma edição
    premiacoes: list[Premiacao] = []
    for ano, url in edicoes(indice, c.titulo):
        pagina = baixar(url, esperado="<table")
        linhas = ler_pagina(pagina, c.colunas, c.niveis)[1] if pagina else []
        if not linhas:
            raise LookupError(f"edição de {ano} sem premiados ({url})")
        premiacoes += [_premiacao(sigla, ano, r, url) for r in linhas]
    registrar_periodo(log, sigla, premiacoes)
    return premiacoes
