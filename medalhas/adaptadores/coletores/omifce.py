"""Coletor da OMIFCE: resultados finais publicados em PDFs oficiais do IFCE.

Formatos por edição:
- 2021: participante, medalha, escola e cidade; a lista não informa nível.
- 2022: nome, premiação e situação documental, separados por nível; não informa escola nem município. A lista
  mantém também quem estava aguardando documentos, cuja entrega era condição para receber o prêmio.
- 2023: nome, município e classificação, separados nos níveis I e II; não informa escola.
- 2024: nome, escola, município e premiação, nos níveis II e III.
- 2025 e 2026: mesmas colunas, com uma coluna adicional sobre declaração escolar.

O leitor identifica as colunas pela posição dos cabeçalhos, acompanha células quebradas em várias linhas e só
emite registros quando encontra uma premiação reconhecida. As URLs das listas ficam no índice oficial de editais
do IFCE; anos futuros são descobertos na página correspondente, aceitando apenas resultados finais.
"""
import re
import time

from ...dominio.premiacao import BRONZE, MENCAO, OURO, PRATA, Premiacao
from ...dominio.texto import normalizar
from .html import registrar_periodo
from .http import baixar, baixar_bytes
from .pdf import linhas, paginas

SITE = "https://portal.ifce.edu.br"
PAGINA = f"{SITE}/institucional/pesquisa-pos-graduacao-e-inovacao/editais/omifce-{{ano}}/"
PRIMEIRO_ANO = 2021
RESULTADOS = {
    2021: f"{SITE}/documents/11440/Resultado_Final_OMIFCE_2021.pdf",
    2022: f"{SITE}/documents/11204/OMIFCE_2022_-_Resultado_Final.pdf",
    2023: f"{SITE}/documents/9559/OMIFCE_2023_-_Resultado_Final_2a_Fase.pdf",
    2024: f"{SITE}/documents/7864/OMIFCE_2024_-_RESULTADO_FINAL.pdf",
    2025: f"{SITE}/documents/14222/OMIFCE_2025_-_RESULTADO_FINAL.pdf",
    2026: f"{SITE}/documents/28040/OMIFCE_2026_-_Resultado_Definitivo.pdf",
}
_PREMIOS = {
    "OURO": OURO, "MEDALHA DE OURO": OURO,
    "PRATA": PRATA, "MEDALHA DE PRATA": PRATA,
    "BRONZE": BRONZE, "MEDALHA DE BRONZE": BRONZE,
    "MENCAO": MENCAO, "MENCAO HONROSA": MENCAO,
}
_ROMANOS = {"I": "1", "II": "2", "III": "3"}


def _premio(texto: str) -> str | None:
    """Reconhece a categoria mesmo quando o PDF concatena a coluna seguinte."""
    t = normalizar(texto).strip()
    if t in _PREMIOS:
        return _PREMIOS[t]
    for rotulo, premio in sorted(_PREMIOS.items(), key=lambda item: -len(item[0])):
        if re.search(rf"\b{re.escape(rotulo)}\b", t):
            return premio
    return None


def _nivel(texto: str) -> str | None:
    """Converte Nível I/II/III para o padrão numérico do Medalhas."""
    achado = re.search(r"\bNIVEL\s+(III|II|I|[123])\b", normalizar(texto))
    if not achado:
        return None
    valor = achado.group(1)
    return _ROMANOS.get(valor, valor)


def _colunas_cabecalho(trechos: list[tuple[float, str]]) -> dict[str, float]:
    """Mapeia os nomes das colunas para a coordenada x do cabeçalho."""
    resultado = {}
    for x, texto in trechos:
        t = normalizar(texto).strip(" :.")
        if t in {"NOME", "PARTICIPANTE"}:
            resultado["nome"] = x
        elif t in {"ESCOLA", "INSTITUICAO"}:
            resultado["escola"] = x
        elif t in {"MUNICIPIO", "MUNICIPIO DA ESCOLA", "CIDADE"}:
            resultado["municipio"] = x
        elif t in {"PREMIACAO", "CLASSIFICACAO", "MEDALHA"}:
            resultado["premio"] = x
    return resultado


def _separar_colunas(trechos: list[tuple[float, str]], cabecalho: dict[str, float]) -> dict[str, str]:
    """Distribui trechos de uma linha pela coluna cujo cabeçalho está mais próximo."""
    eixos = sorted((x, nome) for nome, x in cabecalho.items())
    celulas = {nome: [] for nome in cabecalho}
    for x, texto in trechos:
        indice = min(range(len(eixos)), key=lambda i: abs(eixos[i][0] - x))
        celulas[eixos[indice][1]].append(texto)
    return {nome: " ".join(partes).strip() for nome, partes in celulas.items()}


def ler_pdf(paginas_do_pdf, ano: int) -> list[dict]:
    """Extrai (nome, escola, município, nível, prêmio) dos formatos oficiais de 2021–2026."""
    registros = []
    cabecalho = {}
    nivel = None
    pendente = {"nome": [], "escola": [], "municipio": []}
    premio_pendente = None

    def emitir() -> None:
        nonlocal premio_pendente
        nome = re.sub(r"\s+", " ", " ".join(pendente["nome"])).strip(" .")
        if nome and premio_pendente:
            registros.append({
                "nome": nome,
                "escola": re.sub(r"\s+", " ", " ".join(pendente["escola"])).strip(" .") or None,
                "municipio": re.sub(r"\s+", " ", " ".join(pendente["municipio"])).strip(" .") or None,
                "nivel": nivel,
                "premio": premio_pendente,
            })
        for chave in pendente:
            pendente[chave].clear()
        premio_pendente = None

    for pagina in paginas_do_pdf:
        for _, trechos_linha in linhas(pagina):
            textos = [texto for _, texto in trechos_linha]
            linha = " ".join(textos)
            normalizada = normalizar(linha)
            nivel_encontrado = _nivel(linha)
            if nivel_encontrado:
                if premio_pendente:
                    emitir()
                nivel = nivel_encontrado
            if nivel_encontrado and "NOME" not in normalizada and "PARTICIPANTE" not in normalizada:
                continue
            # A assinatura eletrônica da autoridade aparece após a última linha de premiados.
            # O nome da signatária pode ser extraído na coluna PARTICIPANTE; descarte-o ao
            # reconhecer o cargo, sem afetar registros que já tenham uma premiação associada.
            if re.search(r"\bPRO[- ]?REITORA\b", normalizada):
                if not premio_pendente:
                    for chave in pendente:
                        pendente[chave].clear()
                continue
            if any(marcador in normalizada for marcador in (
                "INSTITUTO FEDERAL", "PROCESSO:", "INTERESSADO:", "RESULTADO", "ESTUDANTES PREMIADOS",
                "SEI IFCE", "HTTPS", "WWW IFCE", "PAGINA ", "DOCUMENTO ASSINADO",
                "AUTENTICIDADE", "CODIGO VERIFICADOR",
            )):
                continue

            novas_colunas = _colunas_cabecalho(trechos_linha)
            if "nome" in novas_colunas and "premio" in novas_colunas:
                cabecalho = novas_colunas
                continue
            if not cabecalho:
                continue

            celulas = _separar_colunas(trechos_linha, cabecalho)
            nome_linha = celulas.get("nome", "").strip()
            if nome_linha and premio_pendente:
                emitir()
            if nome_linha:
                pendente["nome"].append(nome_linha)
            for chave in ("escola", "municipio"):
                valor = celulas.get(chave, "").strip()
                if valor:
                    pendente[chave].append(valor)

            premio_linha = _premio(celulas.get("premio", ""))
            if premio_linha:
                premio_pendente = premio_linha

    if premio_pendente:
        emitir()
    # Na edição de 2021, o PDF termina com o nome da autoridade signatária e, em seguida,
    # o bloco "Documento assinado eletronicamente". Dependendo de como o pypdf agrupa
    # os trechos posicionados, o cargo pode não ficar na mesma linha do nome e a rotina
    # acima não consegue descartá-lo. Só aceitamos descartar esse nome residual quando
    # o próprio documento contém a identificação inequívoca da assinatura oficial.
    texto_documento = normalizar(" ".join(
        texto
        for pagina in paginas_do_pdf
        for _, trechos_linha in linhas(pagina)
        for _, texto in trechos_linha
    ))
    nomes_signatarios = (
        "JOELIA MARQUES DE CARVALHO",  # Resultado final de 2021
        "RENIVALDO SODRE DE SENA",     # Resultado final de 2022
    )
    assinatura_oficial = (
        "DOCUMENTO ASSINADO ELETRONICAMENTE" in texto_documento
        and any(nome in texto_documento for nome in nomes_signatarios)
    )
    if pendente["nome"] and assinatura_oficial:
        for chave in pendente:
            pendente[chave].clear()
    # PDFs oficiais podem terminar com fragmentos de rodapé/cabeçalho posicionados nas
    # colunas de escola ou município. Eles não representam um novo participante.
    # Qualquer outro nome pendente continua sendo erro para não perder um premiado real.
    if pendente["nome"]:
        raise LookupError(f"OMIFCE {ano}: registro incompleto no fim do PDF")
    if not registros:
        raise LookupError(f"OMIFCE {ano}: nenhum premiado foi reconhecido no PDF")
    return registros


def _resultado_futuro(ano: int) -> str | None:
    """Procura a lista final em páginas de edições futuras, sem aceitar listas da primeira fase."""
    pagina = baixar(PAGINA.format(ano=ano), esperado="OMIFCE")
    if not pagina:
        return None
    for href, rotulo in re.findall(r'<a[^>]+href=["\']([^"\']+\.pdf[^"\']*)["\'][^>]*>(.*?)</a>',
                                   pagina, re.I | re.S):
        titulo = normalizar(re.sub(r"<[^>]+>", " ", rotulo))
        if "RESULTADO" not in titulo or not re.search(r"DEFINITIVO|FINAL", titulo):
            continue
        if re.search(r"\b1A?\s+FASE\b", titulo):
            continue
        if href.startswith("http"):
            return href
        return SITE + (href if href.startswith("/") else "/" + href)
    return None


def edicoes() -> dict[int, str]:
    """URLs das listas finais publicadas; anos futuros são descobertos na página oficial do IFCE."""
    resultado = dict(RESULTADOS)
    for ano in range(max(RESULTADOS) + 1, time.localtime().tm_year + 1):
        url = _resultado_futuro(ano)
        if url:
            resultado[ano] = url
    return resultado


def coletar(log=print) -> list[Premiacao]:
    """Premiações estaduais do Ceará. A OMIFCE é distinta da OMIF nacional já cadastrada."""
    premiacoes: list[Premiacao] = []
    for ano, url in sorted(edicoes().items()):
        conteudo = baixar_bytes(url)
        if not conteudo:
            raise LookupError(f"OMIFCE {ano}: PDF oficial indisponível ({url})")
        for r in ler_pdf(paginas(conteudo), ano):
            municipio = r["municipio"]
            if municipio:
                municipio = re.sub(r"\s*-\s*CE$", "", municipio, flags=re.I).strip()
            premiacoes.append({
                "competicao": "OMIFCE", "ano": ano, "nivel": r["nivel"], "nome": r["nome"],
                "escola": r["escola"], "rede": "Pública", "esfera": "Estadual",
                "municipio": municipio, "uf": "CE", "premio": r["premio"], "medalha": r["premio"],
                "pontos": None, "fonte": url,
            })
    registrar_periodo(log, "OMIFCE", premiacoes)
    return premiacoes
