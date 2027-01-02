"""Coletor da ONEE: listas oficiais de estudantes medalhistas em PDF.

A edição de 2025 publicou a relação nacional completa em um PDF no site da organização. O arquivo traz
categoria, nome, escola, cidade e UF, mas não informa nível escolar, nota ou professor como dado do aluno.
As próximas edições são descobertas no índice público de mídias do WordPress, desde que a organização publique
uma lista completa de medalhistas em PDF. O painel dinâmico da edição de 2026 não é interpretado como se fosse
uma lista estática: sem um arquivo oficial de dados estável, não se inventam registros.
"""
import json
import re
import urllib.error
from urllib.parse import urlsplit

from ...dominio.premiacao import BRONZE, MENCAO, NOMES_UF, OURO, PRATA, Premiacao
from ...dominio.texto import normalizar
from .html import registrar_periodo
from .http import baixar, baixar_bytes
from .pdf import linhas, paginas

SITE = "https://onee.org.br"
INDICE_MIDIA = f"{SITE}/wp-json/wp/v2/media?search=ONEE&per_page=100&orderby=date&order=desc"
RESULTADOS = {
    2025: f"{SITE}/wp-content/uploads/2025/10/2025_IC_ONEE_MEDALHISTASEMENCAOHONROSA.pdf",
}
UF_POR_NOME = {normalizar(nome): uf for uf, nome in NOMES_UF.items()}
UF_POR_NOME.update({uf: uf for uf in NOMES_UF})

_ROTULOS = {
    "OURO": OURO,
    "MEDALHA DE OURO": OURO,
    "PRATA": PRATA,
    "MEDALHA DE PRATA": PRATA,
    "BRONZE": BRONZE,
    "MEDALHA DE BRONZE": BRONZE,
    "MENCAO": MENCAO,
    "MENCAO HONROSA": MENCAO,
}


def _premio(valor: str) -> str | None:
    """Converte a categoria publicada para a constante do domínio."""
    texto = normalizar(valor)
    for rotulo, premio in sorted(_ROTULOS.items(), key=lambda item: -len(item[0])):
        if re.search(rf"\b{re.escape(rotulo)}\b", texto):
            return premio
    return None


def _colunas_cabecalho(trechos_linha: list[tuple[float, str]]) -> dict[str, float]:
    """Mapeia cabeçalhos mesmo quando o PDF separa um rótulo em vários trechos de texto."""
    tokens = []
    for x, texto in sorted(trechos_linha):
        tokens.extend((x, palavra) for palavra in re.findall(r"[A-Z0-9]+", normalizar(texto)))

    rotulos = {
        "premio": (("CATEGORIA",), ("PREMIACAO",)),
        "nome": (("NOME", "DO", "ESTUDANTE"), ("NOME", "ESTUDANTE")),
        "escola": (("ESCOLA", "DO", "ESTUDANTE"), ("ESCOLA", "ESTUDANTE")),
        "professor": (("PROFESSOR", "ASSOCIADO"), ("PROFESSOR",)),
        "municipio": (("CIDADE",), ("MUNICIPIO",)),
        "uf": (("UF",), ("ESTADO",)),
    }

    resultado = {}
    palavras = [palavra for _, palavra in tokens]
    for campo, alternativas in rotulos.items():
        for rotulo in alternativas:
            tamanho = len(rotulo)
            inicio = next(
                (i for i in range(len(palavras) - tamanho + 1)
                 if tuple(palavras[i:i + tamanho]) == rotulo),
                None,
            )
            if inicio is not None:
                resultado[campo] = tokens[inicio][0]
                break

    obrigatorias = {"premio", "nome", "escola", "municipio", "uf"}
    if not obrigatorias <= resultado.keys():
        return {}

    # Se todos os rótulos vieram dentro de um único trecho, não há coordenadas suficientes
    # para separar as colunas. Nesse caso, a extração textual em layout é mais segura.
    posicoes = sorted((x, campo) for campo, x in resultado.items())
    if len({x for x, _ in posicoes}) != len(posicoes):
        return {}
    if any(atual[0] <= anterior[0] for anterior, atual in zip(posicoes, posicoes[1:])):
        return {}
    return resultado


def _separar_colunas(
    trechos_linha: list[tuple[float, str]], cabecalho: dict[str, float]
) -> dict[str, str]:
    """Distribui cada trecho de texto pela coluna cujo cabeçalho está mais próximo no eixo horizontal."""
    eixos = sorted((x, nome) for nome, x in cabecalho.items())
    celulas = {nome: [] for nome in cabecalho}
    for x, texto in trechos_linha:
        indice = min(range(len(eixos)), key=lambda i: abs(eixos[i][0] - x))
        celulas[eixos[indice][1]].append(texto)
    return {
        nome: re.sub(r"\s+", " ", " ".join(partes)).strip()
        for nome, partes in celulas.items()
    }


def _uf(valor: str | None) -> str | None:
    """Converte o nome completo do estado (ou sua sigla) para a UF; não tenta deduzir estado ausente."""
    if not valor:
        return None
    return UF_POR_NOME.get(normalizar(valor))


def _registros_layout(pagina, ano: int) -> list[dict]:
    """Extrai a tabela preservando as colunas; tenta layout e, se necessário, texto simples.

    Alguns PDFs fragmentam os rótulos ou fazem o modo layout do pypdf falhar. A segunda
    tentativa usa a extração textual padrão, que também preserva o espaçamento em vários
    documentos exportados como tabelas.
    """
    melhor = []
    for modo in ("layout", "texto"):
        try:
            texto = pagina.extract_text(extraction_mode="layout") if modo == "layout" else pagina.extract_text()
        except (AttributeError, TypeError, ValueError, NotImplementedError):
            continue
        if not texto:
            continue

        registros = []
        cabecalho = None
        for linha in texto.splitlines():
            normalizada = normalizar(linha)
            tem_categoria = re.search(r"\bCATEGORIA\b", normalizada)
            tem_nome = re.search(r"\bNOME\s+DO\s+ESTUDANTE\b", normalizada)
            if tem_categoria and tem_nome:
                rotulos = (
                    ("premio", "CATEGORIA"),
                    ("nome", "NOME DO ESTUDANTE"),
                    ("escola", "ESCOLA DO ESTUDANTE"),
                    ("professor", "PROFESSOR ASSOCIADO"),
                    ("municipio", "CIDADE"),
                    ("uf", "UF"),
                )
                posicoes = []
                for campo, rotulo in rotulos:
                    # Medir na linha original preserva os índices usados para recortar as colunas.
                    padrao = r"\s+".join(re.escape(palavra) for palavra in rotulo.split())
                    achado = re.search(padrao, linha, re.IGNORECASE)
                    if achado:
                        posicoes.append((achado.start(), campo))
                if len(posicoes) >= 5:
                    cabecalho = sorted(posicoes)
                continue
            if not cabecalho:
                continue

            # Em várias páginas, a primeira coluna (ícone) fica vazia nas linhas de dados.
            # O pypdf então remove o espaço inicial que existe no cabeçalho, deslocando
            # todas as colunas para a esquerda. Alinha a linha pelo início da categoria.
            inicio_categoria = re.match(
                r"\s*(?:[^\w\s]+\s*)?(OURO|PRATA|BRONZE|MEN[CÇ][AÃ]O(?:\s+HONROSA)?)\b",
                linha,
                re.IGNORECASE,
            )
            if not inicio_categoria:
                continue
            deslocamento = cabecalho[0][0] - inicio_categoria.start(1)
            celulas = {}
            for indice, (inicio, campo) in enumerate(cabecalho):
                fim = cabecalho[indice + 1][0] if indice + 1 < len(cabecalho) else None
                inicio_ajustado = max(0, inicio - deslocamento)
                fim_ajustado = max(0, fim - deslocamento) if fim is not None else None
                celulas[campo] = (
                    linha[inicio_ajustado:fim_ajustado].strip()
                    if inicio_ajustado < len(linha) else ""
                )
            celulas["premio"] = inicio_categoria.group(1)
            medalha = _premio(celulas.get("premio", ""))
            nome = re.sub(r"\s+", " ", celulas.get("nome", "")).strip(" .")
            if not medalha or not nome:
                continue
            registros.append({
                "nome": nome,
                "escola": celulas.get("escola") or None,
                "municipio": celulas.get("municipio") or None,
                "uf": _uf(celulas.get("uf")),
                "premio": celulas.get("premio") or medalha,
                "medalha": medalha,
            })

        if len(registros) > len(melhor):
            melhor = registros
        if modo == "layout" and registros:
            # Só recorre ao modo textual quando o layout não conseguiu extrair nenhuma linha.
            return registros
    return melhor

def _validar_registros(registros: list[dict], ano: int) -> list[dict]:
    if not registros:
        raise LookupError(f"ONEE {ano}: nenhum medalhista foi reconhecido no PDF")
    categorias = {registro["medalha"] for registro in registros}
    faltantes = {OURO, PRATA, BRONZE} - categorias
    if faltantes:
        raise LookupError(
            f"ONEE {ano}: o PDF não contém todas as categorias de medalhas; ausentes: {sorted(faltantes)}"
        )
    return registros


def ler_pdf(paginas_do_pdf, ano: int) -> list[dict]:
    """Extrai estudantes do PDF, comparando leitura geométrica e extração em layout.

    O arquivo pode ser exportado com os campos de cada linha em um único bloco de texto. A leitura
    geométrica continua sendo preferida quando recupera mais registros; o fallback em layout cobre
    páginas nas quais o pypdf não separa os campos em trechos posicionados.
    """
    registros_geometricos = []
    registros_layout = []
    for pagina in paginas_do_pdf:
        cabecalho = {}
        for _, trechos_linha in linhas(pagina):
            novo_cabecalho = _colunas_cabecalho(trechos_linha)
            if novo_cabecalho:
                cabecalho = novo_cabecalho
                continue
            if not cabecalho:
                continue
            celulas = _separar_colunas(trechos_linha, cabecalho)
            medalha = _premio(celulas.get("premio", ""))
            nome = re.sub(r"\s+", " ", celulas.get("nome", "")).strip(" .")
            if not medalha or not nome:
                continue
            registros_geometricos.append({
                "nome": nome,
                "escola": celulas.get("escola") or None,
                "municipio": celulas.get("municipio") or None,
                "uf": _uf(celulas.get("uf")),
                "premio": celulas.get("premio") or medalha,
                "medalha": medalha,
            })
        registros_layout.extend(_registros_layout(pagina, ano))

    # A extração em layout pode ser mais completa quando o PDF agrupa a linha inteira num único trecho.
    registros = registros_layout if len(registros_layout) > len(registros_geometricos) else registros_geometricos
    return _validar_registros(registros, ano)

def _pdfs_no_indice(pagina: str) -> dict[int, str]:
    """Lê anexos PDF de medalhistas no índice público de mídias oficial do WordPress."""
    dados = json.loads(pagina)
    if not isinstance(dados, list):
        raise ValueError("o índice de mídias da ONEE não retornou uma lista")

    encontrados = {}
    for item in dados:
        if not isinstance(item, dict):
            continue
        url = item.get("source_url")
        if not isinstance(url, str):
            continue
        partes = urlsplit(url)
        if partes.scheme != "https" or partes.hostname not in {"onee.org.br", "www.onee.org.br"}:
            continue
        if not partes.path.lower().endswith(".pdf"):
            continue
        titulo = item.get("title")
        if isinstance(titulo, dict):
            titulo = titulo.get("rendered", "")
        identificadores = " ".join((partes.path, str(titulo or ""), str(item.get("slug") or "")))
        chave = normalizar(identificadores)
        if "ONEE" not in chave or "MEDALHISTA" not in chave:
            continue
        achado = re.search(r"20\d{2}", identificadores)
        if not achado:
            continue
        ano = int(achado.group())
        if ano > max(RESULTADOS):
            encontrados[ano] = url
    return encontrados


def edicoes(log=print) -> dict[int, str]:
    """PDFs completos conhecidos, somados aos novos anexos encontrados no índice oficial de mídias."""
    resultado = dict(RESULTADOS)
    try:
        indice = baixar(INDICE_MIDIA, renovar=True)
        if indice:
            resultado.update(_pdfs_no_indice(indice))
        else:
            log("ONEE: índice de mídias indisponível; mantendo as listas oficiais já conhecidas.")
    except (OSError, TimeoutError, ConnectionError, ValueError, urllib.error.URLError) as erro:
        log(f"ONEE: não foi possível consultar o índice de mídias ({erro}); mantendo as listas conhecidas.")
    return dict(sorted(resultado.items()))


def coletar(log=print) -> list[Premiacao]:
    """Premiações nacionais de estudantes das edições cuja lista completa está publicada em PDF oficial."""
    premiacoes: list[Premiacao] = []
    for ano, url in edicoes(log).items():
        conteudo = baixar_bytes(url)
        if not conteudo:
            raise LookupError(f"ONEE {ano}: PDF oficial indisponível ({url})")
        for registro in ler_pdf(paginas(conteudo), ano):
            premiacoes.append({
                "competicao": "ONEE",
                "ano": ano,
                "nivel": None,               # a lista oficial não informa o nível escolar
                "nome": registro["nome"],
                "escola": registro["escola"],
                "rede": None,
                "esfera": None,
                "municipio": registro["municipio"],
                "uf": registro["uf"],
                "premio": registro["premio"],
                "medalha": registro["medalha"],
                "pontos": None,              # a relação de medalhistas não publica as notas
                "fonte": url,
            })
    registrar_periodo(log, "ONEE", premiacoes)
    return premiacoes
