"""Coletor das outras competições nacionais ligadas à associação que organiza a OBM: o Torneio Meninas na Matemática
(TM²), a Competição Jacob Palis Júnior e a Competição Elon Lages Lima (universitária).

Cada competição tem um índice com o link de cada edição, e cada edição é uma página no formato da OBM: uma tabela por
nível. Os nomes das colunas mudam de ano a ano (COLUNAS), e a Jacob Palis de 2022 é um PDF. Nenhuma lista informa a
escola; as duas edições de 2021 da Elon Lages Lima também não informam a cidade.
"""
import re
from dataclasses import dataclass, field

from ...dominio.premiacao import Premiacao
from .html import nota, registrar_periodo, texto
from .http import baixar, baixar_bytes
from .obm import COLUNAS as COLUNAS_OBM
from .obm import NIVEIS as NIVEIS_OBM
from .obm import categoria_do_premio, ler_pagina, nivel_no_texto, separar_cidade
from .pdf import linhas as linhas_do_pdf
from .pdf import paginas

_OBM = "https://www.obm.org.br"
COLUNAS = {**COLUNAS_OBM, "prêmios": "premio", "premiação": "premio", "pontuação": "pontos",
           "cidade/estado": "cidade", "nome completo": "nome"}


@dataclass(frozen=True)
class Competicao:
    """Onde estão as listas de uma competição e o que é próprio dela."""
    indice: str
    titulo: str                              # trecho do texto do link de cada edição no índice
    colunas: dict[str, str | None] = field(default_factory=lambda: COLUNAS)
    niveis: list[tuple[str, str]] = field(default_factory=lambda: NIVEIS_OBM)
    nivel_fixo: str | None = None            # competição de um nível só, que a lista não cita


COMPETICOES = {
    # de 2021 a 2024 os níveis eram A (8º e 9º anos) e B (ensino médio). Em 2021, a tabela do nível B chama de
    # "Nascimento" a coluna que traz a cidade
    "TM2": Competicao("https://www.tm2.org.br/premiacao/", "Torneio Meninas na Matemática",
                      colunas={**COLUNAS, "nascimento": "cidade"},
                      niveis=[*NIVEIS_OBM, (r"n[íi]vel\s*A\b", "A"), (r"n[íi]vel\s*B\b", "B")]),
    "CJP": Competicao(f"{_OBM}/premiados-da-competicao-jacob-palis-junior-de-matematica/", "Jacob Palis"),
    # duas edições em 2021 (a 1ª e a 2ª): o mesmo nome nas duas é a mesma pessoa premiada duas vezes
    "CEL": Competicao(f"{_OBM}/premiados-da-competicao-elon-lages-lima-de-matematica/", "Elon Lages Lima",
                      nivel_fixo="Universitário"),
}


def edicoes(indice: str, titulo: str) -> list[tuple[int, str]]:
    """(ano, endereço) de cada edição linkada no índice, da mais antiga para a mais nova. O ano vem do texto do link:
    o endereço pode trazer outro."""
    achadas = {}
    for url, conteudo in re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>', indice, re.S | re.I):
        rotulo = texto(conteudo)
        ano = re.search(r"\b(20\d\d)$", rotulo)
        if ano and titulo.lower() in rotulo.lower():   # "Elon lages Lima" no link de 2024
            achadas[url] = int(ano.group(1))
    return sorted((ano, url) for url, ano in achadas.items())


def ler_pdf(paginas_do_pdf, niveis: list[tuple[str, str]] = NIVEIS_OBM) -> list[dict]:
    """Linhas Nome | Cidade - Estado | Total | Prêmio de um PDF, com o nível citado no título de cada parte."""
    registros, nivel = [], None
    for pagina in paginas_do_pdf:
        for _, linha in linhas_do_pdf(pagina):
            textos = [t for _, t in linha]
            if len(textos) == 1:
                nivel = nivel_no_texto(textos[0], niveis) or nivel
            elif len(textos) == 4 and textos[0] != "Nome":
                registros.append({**dict(zip(("nome", "cidade", "pontos", "premio"), textos)), "nivel": nivel})
            elif textos[0] != "Nome":
                raise ValueError(f"linha do PDF com {len(textos)} colunas, esperadas 4")
    return registros


def _linhas_da_edicao(c: Competicao, url: str) -> list[dict]:
    """Linhas da lista de uma edição, em página ou em PDF; vazia se ela não existe."""
    if url.lower().endswith(".pdf"):
        conteudo = baixar_bytes(url)
        return ler_pdf(paginas(conteudo), c.niveis) if conteudo else []
    pagina = baixar(url, esperado="<table")
    return ler_pagina(pagina, c.colunas, c.niveis)[1] if pagina else []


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
        linhas = _linhas_da_edicao(c, url)
        if not linhas:
            raise LookupError(f"edição de {ano} sem premiados ({url})")
        premiacoes += [_premiacao(sigla, ano, {**r, "nivel": c.nivel_fixo or r["nivel"]}, url) for r in linhas]
    registrar_periodo(log, sigla, premiacoes)
    return premiacoes
