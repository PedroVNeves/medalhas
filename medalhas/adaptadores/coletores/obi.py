"""Coletor da OBI (Olimpíada Brasileira de Informática): o "Quadro de Medalhas" de cada edição.

Cada edição (olimpiada.ic.unicamp.br/passadas/OBIAAAA/) aponta para o quadro de cada modalidade
(qmerito/i1, i2, ij, p1, p2, pj, pm, ps, pu…). A medalha vem da imagem medalhinha_<ouro|prata|bronze>.gif;
"HM" é Honra ao Mérito.

A edição do ano corrente só entra em /passadas/ no ano seguinte: até lá os quadros ficam em
/resultados/qmerito/<código>/, e o ano sai do título do quadro ("Quadro de Medalhas - OBI2026 - …").
"""
import re

from ...dominio.premiacao import MENCAO, Premiacao
from .html import nota, registrar_periodo, texto
from .http import baixar

BASE = "https://olimpiada.ic.unicamp.br"
COLUNAS = {"nome": "nome", "escola": "escola", "cidade": "municipio", "estado": "uf",
           "pontos": "pontos", "nota": "pontos", "nota1": "pontos"}

# Código da página -> nível (os títulos das páginas antigas nem sempre trazem o nome)
NIVEIS = {
    "i1": "Iniciação Nível 1", "i2": "Iniciação Nível 2", "ij": "Iniciação Nível Júnior",
    "p0": "Programação", "p1": "Programação Nível 1", "p2": "Programação Nível 2",
    "pj": "Programação Nível Júnior", "pm": "Programação Nível Mirim", "ps": "Programação Nível Sênior",
    "pu": "Programação Nível Universitário",
}


def edicoes() -> list[tuple[int, str]]:
    """(ano, página da edição) de cada OBI listada em /passadas/, em ordem de ano."""
    pagina = baixar(f"{BASE}/passadas/", esperado="/passadas/OBI") or ""
    return sorted({(int(a), f"{BASE}/passadas/OBI{a}/") for a in re.findall(r'href="/passadas/OBI(\d{4})/"', pagina)})


def quadros_da_edicao(ano: int, indice: str) -> list[tuple[str, str]]:
    """(código, endereço) de cada quadro de mérito linkado na página de uma edição passada."""
    codigos = sorted(set(re.findall(rf'href="/passadas/OBI{ano}/qmerito/(\w+)/"', indice)))
    return [(c, f"{BASE}/passadas/OBI{ano}/qmerito/{c}/") for c in codigos]


def quadros_correntes(indice: str) -> list[tuple[str, str]]:
    """(código, endereço) de cada quadro de mérito da edição corrente, linkado em /resultados/qmerito."""
    codigos = sorted(set(re.findall(r'href="/resultados/qmerito/(\w+)/"', indice)))
    return [(c, f"{BASE}/resultados/qmerito/{c}/") for c in codigos]


def ano_do_quadro(pagina: str) -> int | None:
    """Ano da edição no título do quadro ("Quadro de Medalhas - OBI2026 - …"), ou None se não há."""
    m = re.search(r"Quadro de Medalhas\s*-\s*OBI\s*(\d{4})", texto(pagina), re.I)
    return int(m.group(1)) if m else None


def nivel_da_pagina(pagina: str, codigo: str) -> str:
    """Nome do nível de um quadro: pelo código da página (NIVEIS), senão pelo título "Modalidade …",
    senão o próprio código em maiúsculas."""
    if codigo.lower() in NIVEIS:
        return NIVEIS[codigo.lower()]
    m = re.search(r"<h2[^>]*>(.*?)</h2>", pagina, re.S | re.I)
    m = re.search(r"Modalidade\s+(.+)$", texto(m.group(1)) if m else "")
    return m.group(1).strip() if m else codigo.upper()


def ler_quadro(pagina: str) -> list[dict]:
    """Medalhistas de um quadro de mérito: as colunas do cabeçalho (nome, escola, cidade, estado, pontos)
    mais a medalha, tirada da imagem da primeira célula ou do texto "HM". Linhas sem medalha ficam de fora."""
    linhas, colunas = [], None
    for trecho in re.findall(r"<tr\b[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        brutas = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", trecho, re.S | re.I)
        celulas = [texto(c) for c in brutas]
        chaves = [re.sub(r"[^a-z0-9]", "", c.lower()) for c in celulas]
        if "nome" in chaves:
            # "Nota<sup>1</sup}" (2024+, com a chave errada no HTML) vira "nota1sup": toda "nota…" é a pontuação
            colunas = [COLUNAS.get(c) or ("pontos" if c.startswith("nota") else None) for c in chaves]
            continue
        if not colunas or not brutas:
            continue
        imagem = re.search(r"medalhinha_(ouro|prata|bronze)", brutas[0], re.I)
        medalha = imagem.group(1).capitalize() if imagem else (MENCAO if celulas[0].upper() == "HM" else None)
        if not medalha:
            continue
        # a coluna da medalha não tem cabeçalho em todos os anos: alinha as colunas pelo fim da linha
        deslocamento = len(celulas) - len(colunas)
        registro = {col: celulas[i + deslocamento] for i, col in enumerate(colunas)
                    if col and 0 <= i + deslocamento < len(celulas)}
        if registro.get("nome"):
            registro["medalha"] = medalha
            linhas.append(registro)
    return linhas


def _premiacoes_do_quadro(ano: int, codigo: str, url_quadro: str, pagina: str) -> list[Premiacao]:
    nivel = nivel_da_pagina(pagina, codigo)
    premiacoes: list[Premiacao] = []
    for r in ler_quadro(pagina):
        uf = (r.get("uf") or "").strip().upper()
        premiacoes.append({
            "competicao": "OBI", "ano": ano, "nivel": nivel, "nome": r["nome"],
            "escola": r.get("escola") or None, "rede": None, "esfera": None,
            "municipio": r.get("municipio") or None, "uf": uf if re.fullmatch(r"[A-Z]{2}", uf) else None,
            "premio": "Honra ao Mérito" if r["medalha"] == MENCAO else r["medalha"],
            "medalha": r["medalha"], "pontos": nota(r.get("pontos")), "fonte": url_quadro,
        })
    return premiacoes


def coletar(log=print) -> list[Premiacao]:
    """Premiações de todas as edições e modalidades: as de /passadas/ e a corrente, se ainda não está lá.
    "HM" vira o prêmio "Honra ao Mérito" (medalha Menção Honrosa); a UF só é aceita se tiver duas letras."""
    premiacoes: list[Premiacao] = []
    anos = set()
    for ano, url in edicoes():
        anos.add(ano)
        for codigo, url_quadro in quadros_da_edicao(ano, baixar(url) or ""):
            pagina = baixar(url_quadro)
            if pagina:
                premiacoes += _premiacoes_do_quadro(ano, codigo, url_quadro, pagina)
    # edição corrente: cada quadro diz o ano; um ano que já está em /passadas/ não entra duas vezes
    for codigo, url_quadro in quadros_correntes(baixar(f"{BASE}/resultados/qmerito") or ""):
        pagina = baixar(url_quadro)
        ano = ano_do_quadro(pagina or "")
        if ano and ano not in anos:
            premiacoes += _premiacoes_do_quadro(ano, codigo, url_quadro, pagina)
    registrar_periodo(log, "OBI", premiacoes)
    return premiacoes
