"""Coletor da OMM (Olimpíada Mineira de Matemática): listas de premiados em PDF, por edição.

O acervo oficial aponta, por ano, para os PDFs no Google Drive; a edição corrente tem página própria (omm-AAAA) até ir
para o acervo. Os PDFs mudam de ano para ano, mas são sempre tabelas com nome, escola e cidade, lidas pela posição:
- até 2019 o nível e a faixa vêm em títulos ("Nível III", "Medalhistas de Ouro") e, desde 2013, as menções ficam num
  segundo PDF, com a faixa no título da página e o nível depois dele;
- desde 2024 há um PDF por nível, com a faixa na 4ª coluna e duas tabelas: a geral e a "exclusiva para escolas
  municipais e estaduais". Os classificados para a OBM e o TM², no fim, não são premiação e ficam de fora;
- 2008 e 2025 (níveis 2 e 3) não têm texto: as letras são desenhos, lidos por coletores.letras.
A lista não informa o estado; a olimpíada é só para escolas de Minas Gerais. Sem lista publicada: 2004 a 2007 e 2010.
"""
import html
import re
from statistics import median

from ...dominio.premiacao import BRONZE, MENCAO, OURO, PRATA, Premiacao
from ...dominio.texto import normalizar
from . import letras, pdf
from .html import registrar_periodo
from .http import baixar, baixar_bytes

SITE = "https://sites.google.com"
ACERVO = f"{SITE}/view/omm-rmm/acervo"
EXCLUSIVA = "escolas municipais e estaduais"
_FAIXAS = {"OURO": OURO, "PRATA": PRATA, "BRONZE": BRONZE, "MENCAOHONROSA": MENCAO, "MENCOESHONROSAS": MENCAO}
_NIVEIS = {"I": "1", "II": "2", "III": "3"}
_NIVEL = re.compile(r"^(?:PREMIADOSDAOMM\d{4})?NIVEL([1-3]|I{1,3})$")
_FOLGA = 3.0   # pontos: quanto o começo de uma célula varia na mesma coluna

Linha = list[tuple[float, str]]


def _compacto(texto: str) -> str:
    """Sem acento, pontuação nem espaço: os títulos vêm partidos de formas diferentes ("N", "í", "vel I")."""
    return re.sub(r"[^A-Z0-9]", "", normalizar(texto))


def _faixa(compacto: str) -> str | None:
    """'MEDALHISTASDEOURO', 'MEDALHADEOURO', 'OURO', 'MENCOESHONROSASOMM2013' -> faixa; None se não é."""
    return _FAIXAS.get(re.sub(r"^MEDALH(?:AS?|ISTAS?)DE|OMM\d{4}$", "", compacto))


def _links_dos_premiados(trecho: str) -> list[str]:
    """Id no Drive de cada PDF que vem depois de "Premiados", sem repetir."""
    _, _, depois = trecho.partition("Premiados")
    return list(dict.fromkeys(re.findall(r"\{([\w-]+)\}", depois)))


def _com_links(pagina: str) -> str:
    """Texto da página sem espaços (o site parte "2025" em "2", "02" e "5"), com cada link do Drive como {id}."""
    corpo = re.sub(r"<(script|style)\b.*?</\1>", "", pagina, flags=re.S | re.I)
    corpo = re.sub(r'<a\b[^>]*href="https://drive\.google\.com/file/d/([\w-]+)[^>]*>', r"{\1}", corpo)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", corpo)))


def edicoes_do_acervo(pagina: str) -> dict[int, list[str]]:
    """{ano: ids dos PDFs de premiados} do acervo; os anos citados sem link ficam de fora."""
    partes = re.split(r"(20\d\d)(?=Regulamento:|1ªfase|Faseúnica)", _com_links(pagina))
    achadas = {int(ano): _links_dos_premiados(trecho) for ano, trecho in zip(partes[1::2], partes[2::2])}
    return {ano: ids for ano, ids in achadas.items() if ids}


def paginas_de_edicao(pagina: str) -> dict[int, str]:
    """{ano: endereço} das páginas de edição (omm-2026) no menu do site."""
    return {int(ano): SITE + caminho
            for caminho, ano in re.findall(r'href="(/view/omm-rmm/omm/omm-(20\d\d))"', pagina)}


def edicoes() -> dict[int, list[str]]:
    """{ano: ids dos PDFs de premiados} de todas as edições. Se a edição está nas duas páginas, vale o acervo."""
    acervo = baixar(ACERVO, esperado="Premiados", renovar=True) or ""   # ganha uma edição por ano
    achadas = edicoes_do_acervo(acervo)
    if not achadas:
        raise LookupError(f"nenhuma lista de premiados no acervo ({ACERVO})")
    for ano, url in paginas_de_edicao(acervo).items():
        if ano not in achadas:
            ids = _links_dos_premiados(_com_links(baixar(url, renovar=True) or ""))
            if ids:   # antes do resultado, a página existe sem os links
                achadas[ano] = ids
    return dict(sorted(achadas.items()))


def _juntar(pedacos: list[str]) -> str:
    """Texto de uma célula. O PDF de 2009 parte as palavras nos acentos ("Col", "é", "gio") e perde o espaço da
    emenda, que volta antes de maiúscula ("José", "Eugênio"); nele o "ãe" sai fora do lugar ("Magalha s", "ẽ")."""
    texto = ""
    for pedaco in pedacos:
        texto += (" " if texto and texto[-1].islower() and pedaco[:1].isupper() else "") + pedaco
    texto = re.sub(r"a sẽ$", "ães", texto)
    return re.sub(r"\s+", " ", texto.replace("\xa0", " ")).strip()


def _colunas(tabela: list[Linha], quantas: int) -> list[float] | None:
    """Onde começa cada coluna, pelas linhas completas (uma célula por coluna); None se não há nenhuma."""
    completas = [[x for x, _ in linha] for linha in tabela if len(linha) == quantas]
    return [median(xs) for xs in zip(*completas)] if completas else None


def _celulas(linha: Linha, colunas: list[float]) -> list[str | None]:
    """O texto de cada coluna; None na que a linha não tem."""
    pedacos: list[list[str]] = [[] for _ in colunas]
    for x, texto in linha:
        pedacos[max([i for i, inicio in enumerate(colunas) if x >= inicio - _FOLGA], default=0)].append(texto)
    return [_juntar(p) or None for p in pedacos]


def _tabelas(linhas_do_pdf: list[Linha]) -> list[tuple[str | None, str | None, bool, int, list[Linha]]]:
    """(nível, faixa, exclusiva, número de colunas, linhas) de cada tabela, separadas pelos títulos."""
    tabelas, nivel, faixa, exclusiva, colunas = [], None, None, False, 3
    tabela: list[Linha] = []
    for linha in linhas_do_pdf:
        titulo = _compacto("".join(t for _, t in linha))
        if titulo.startswith(("CLASSIFICADOSPARA", "CLASSIFICADASPARA")):
            break
        if achado := _NIVEL.match(titulo):
            nivel = _NIVEIS.get(achado[1], achado[1])
        elif _faixa(titulo):
            faixa = _faixa(titulo)
        elif titulo.startswith(("PREMIACAOGERAL", "PREMIACAOEXCLUSIVA")):
            exclusiva, colunas = titulo.startswith("PREMIACAOEXCLUSIVA"), 4
        elif titulo.startswith(("NOMEESCOLA", "PREMIADOSDAOLIMPIADA", "OLIMPIADAMINEIRA")):
            continue   # cabeçalho da tabela ou da página
        else:
            tabela.append(linha)
            continue
        tabela = []
        tabelas.append((nivel, faixa, exclusiva, colunas, tabela))
    return tabelas


def ler_pdf(linhas_do_pdf: list[Linha]) -> list[dict]:
    """(nome, escola, cidade, nível, faixa, exclusiva) de cada premiado, na ordem do arquivo.

    A escola que ocupa uma linha a mais, acima da do aluno (2016), é emendada. Linha sem nome é rodapé."""
    tabelas = _tabelas(linhas_do_pdf)
    registros = []
    for nivel, faixa, exclusiva, quantas, tabela in tabelas:
        colunas = _colunas(tabela, quantas) or _colunas([li for t in tabelas for li in t[4]], quantas)
        if not nivel or not colunas:
            continue
        escola_acima = None
        for linha in tabela:
            nome, escola, cidade, *premio = _celulas(linha, colunas)
            if not nome:
                escola_acima = escola if not cidade else None
                continue
            premiado = _faixa(_compacto(premio[0] or "")) if premio else faixa
            if not (escola or cidade) or not premiado or "/" in nome:
                continue   # rodapé (2008 traz a data e o endereço do arquivo)
            escola = " ".join(filter(None, (escola_acima, escola))) or None
            escola_acima = None
            registros.append({"nome": nome, "escola": escola, "cidade": cidade, "nivel": nivel, "faixa": premiado,
                              "exclusiva": exclusiva})
    return registros


def _linhas(conteudo: bytes) -> list[Linha]:
    """As linhas de todas as páginas do PDF; as páginas sem texto são lidas pelas letras desenhadas."""
    return [linha for pagina in pdf.paginas(conteudo)
            for _, linha in pdf.linhas(pagina) or letras.linhas(pagina)]


def coletar(log=print) -> list[Premiacao]:
    """Premiações de todas as edições com lista publicada.

    Um PDF que não abre, ou de onde não sai nenhum premiado, levanta LookupError: são poucas listas, e uma a menos
    passaria despercebida. Uma letra desenhada que não se reconhece também interrompe (letras.LetraDesconhecida)."""
    premiacoes: list[Premiacao] = []
    for ano, ids in edicoes().items():
        for arquivo in ids:
            fonte = f"https://drive.google.com/file/d/{arquivo}/view"
            conteudo = baixar_bytes(f"https://drive.google.com/uc?export=download&id={arquivo}")
            try:
                registros = ler_pdf(_linhas(conteudo)) if conteudo else []
            except letras.LetraDesconhecida as erro:
                raise letras.LetraDesconhecida(f"OMM {ano} ({fonte}): {erro}") from erro
            if not registros:
                raise LookupError(f"edição de {ano} da OMM sem premiados ({fonte})")
            for r in registros:
                premio = f"{r['faixa']} ({EXCLUSIVA})" if r["exclusiva"] else r["faixa"]
                premiacoes.append({
                    "competicao": "OMM", "ano": ano, "nivel": r["nivel"], "nome": r["nome"], "escola": r["escola"],
                    "rede": None, "esfera": None, "municipio": r["cidade"], "uf": "MG", "premio": premio,
                    "medalha": r["faixa"], "pontos": None, "fonte": fonte,
                })
    registrar_periodo(log, "OMM", premiacoes)
    return premiacoes
