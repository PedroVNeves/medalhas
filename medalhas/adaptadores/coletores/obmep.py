"""Coletor da OBMEP: relatórios de premiados em premiacao.obmep.org.br, por edição, medalha e rede.

As menções honrosas ficam em listas por estado (verRelatorioPremiadosMencao-UF), fora da página nacional de
premiados; são cerca de 50 mil por edição. Entram com mencoes=True, o padrão do build_db.py. A rede pública
de 2018 e a edição de 2025 não têm a lista única do estado, só uma por nível
(verRelatorioPremiadosMencao-UF.1, .2 e .3); a edição de 2024 tem as duas, com o mesmo conteúdo."""
import re

from ...dominio.premiacao import BRONZE, MENCAO, OURO, PRATA, UFS, Premiacao
from .html import texto
from .http import RespostaInesperada, baixar

INDICE = "https://www.obmep.org.br/premiados.htm"
BASE = "http://premiacao.obmep.org.br"
MEDALHAS = (OURO, PRATA, BRONZE)
REDES = ((".do.htm", "Pública"), (".privada.do.htm", "Privada"))
NIVEIS = ("1", "2", "3")
ESFERAS = {"E": "Estadual", "M": "Municipal", "F": "Federal", "P": "Privada"}
COLUNAS = {"nome": "nome", "escola": "escola", "tipo": "tipo", "municipio": "municipio", "município": "municipio",
           "uf": "uf", "medalha": "medalha", "medalha estadual": "medalha", "medalha regional": "medalha"}


def pastas_das_edicoes() -> list[str]:
    """Pasta de cada edição, na ordem em que aparecem na página de premiados ('2014', '16aobmep'…), mais as que já
    estão no ar sem link: a 21ª (2026) saiu dias antes de entrar nessa página, então as edições seguintes à última
    são procuradas pelo endereço, até a primeira que não existe."""
    pagina = baixar(INDICE, esperado="premiacao.obmep.org.br", renovar=True) or ""
    pastas = list(dict.fromkeys(re.findall(r"premiacao\.obmep\.org\.br/([^/\"]+)/mapa", pagina)))
    numeros = [int(m.group(1)) for pasta in pastas if (m := re.fullmatch(r"(\d+)a?obmep", pasta))]
    proxima = max(numeros, default=None)
    while proxima is not None:
        proxima += 1
        if not baixar(f"{BASE}/{proxima}obmep/mapa.htm"):
            break
        pastas.append(f"{proxima}obmep")
    return pastas


def ano_da_pasta(pasta: str) -> int | None:
    """'2014' -> 2014; '16aobmep' -> 2021 (a 1ª edição foi em 2005 e não houve OBMEP em 2020)."""
    if re.fullmatch(r"\d{4}", pasta):
        return int(pasta)
    m = re.match(r"(\d+)", pasta)
    if not m:
        return None
    n = int(m.group(1))
    return 2004 + n if n <= 15 else 2005 + n


def ler_relatorio(pagina: str) -> tuple[int | None, list[dict]]:
    """(ano, linhas) de uma página verRelatorioPremiados*.htm.

    Até a 20ª edição o nível é um cabeçalho dentro da tabela de cada bloco e toda célula é <td>. Na 21ª (2026) ele
    é um título (<h2>) antes da tabela, e o nome é a única célula <th> da linha."""
    pagina = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", " ", pagina, flags=re.S | re.I)
    titulo = texto(" ".join(re.findall(r"<h1[^>]*>(.*?)</h1>", pagina, re.S | re.I)))
    m = re.search(r"OBMEP\s+(\d{4})", titulo)
    ano = int(m.group(1)) if m else None

    linhas, nivel, colunas = [], None, None
    partes = re.split(r"<tr\b", pagina, flags=re.I)
    for antes, trecho in zip(partes, partes[1:]):
        titulos = re.findall(r"<h2\b[^>]*>\s*N[íi]vel\s+(\w+)\s*</h2>", antes, re.I)
        nivel = titulos[-1] if titulos else nivel
        trecho = re.split(r"</tr>|</table>|</tbody>", trecho, flags=re.I)[0]
        if "<td" not in trecho.lower():   # linha de cabeçalho: "Nível 1" ou os nomes das colunas
            cabecalhos = [texto(c) for c in re.split(r"<th\b[^>]*>", trecho, flags=re.I)[1:]]
            achou_nivel = re.search(r"N[íi]vel\s+(\w+)", " ".join(cabecalhos))
            if achou_nivel and len([c for c in cabecalhos if c]) <= 1:
                nivel = achou_nivel.group(1)
            elif any(c.lower() == "nome" for c in cabecalhos):
                colunas = [COLUNAS.get(c.lower()) for c in cabecalhos]
            continue
        if not colunas:
            continue
        celulas = [texto(re.split(r"</t[dh]>", c, flags=re.I)[0])
                   for c in re.split(r"<t[dh]\b[^>]*>", trecho, flags=re.I)[1:]]
        registro = {col: celulas[i] for i, col in enumerate(colunas) if col and i < len(celulas)}
        if registro.get("nome"):
            registro["nivel"] = nivel
            linhas.append(registro)
    return ano, linhas


def _premiacoes(url: str, pasta: str, rede: str, medalha: str) -> tuple[int | None, list[Premiacao]]:
    """(ano, premiações) de um relatório; (None, []) se ele não existe ou vem sem tabela."""
    pagina = baixar(url)
    if not pagina or "<table" not in pagina.lower():
        return None, []
    ano, linhas = ler_relatorio(pagina)
    ano = ano or ano_da_pasta(pasta)
    estranhas = sum((r.get("uf") or "").upper() not in UFS or not r["nivel"] for r in linhas)
    if estranhas > len(linhas) / 2:   # colunas trocadas gravariam a escola como se fosse o nome do aluno
        raise RespostaInesperada(f"{url}: {estranhas} de {len(linhas)} linhas sem estado ou nível: o formato mudou?")
    premiacoes: list[Premiacao] = []
    for r in linhas:
        tipo = (r.get("tipo") or "").strip().upper()
        premiacoes.append({
            "competicao": "OBMEP", "ano": ano, "nivel": r.get("nivel"), "nome": r["nome"],
            "escola": r.get("escola") or None, "rede": rede, "esfera": ESFERAS.get(tipo, tipo or None),
            "municipio": r.get("municipio") or None, "uf": (r.get("uf") or "").upper() or None,
            "premio": medalha if medalha == MENCAO else (r.get("medalha") or medalha), "medalha": medalha,
            "pontos": None, "fonte": url,
        })
    return ano, premiacoes


def _mencoes_do_estado(pasta: str, uf: str, sufixo: str, rede: str) -> tuple[int | None, list[Premiacao]]:
    """(ano, menções honrosas) de um estado e rede numa edição; (None, []) se a edição não publicou nenhuma lista.

    Vale a lista única do estado. Só quando ela não existe são pedidas as listas por nível: assim as edições que
    têm as duas (2024) não entram em dobro, e as que já eram lidas continuam com os mesmos endereços de fonte."""
    relatorio = f"{BASE}/{pasta}/verRelatorioPremiadosMencao-{uf}"
    ano, mencoes = _premiacoes(f"{relatorio}{sufixo}", pasta, rede, MENCAO)
    if ano is not None:
        return ano, mencoes
    for nivel in NIVEIS:
        ano_do_nivel, achadas = _premiacoes(f"{relatorio}.{nivel}{sufixo}", pasta, rede, MENCAO)
        ano = ano or ano_do_nivel
        mencoes += achadas
    return ano, mencoes


def coletar(log=print, mencoes: bool = False) -> list[Premiacao]:
    """Premiações de todas as edições: um relatório por medalha (ouro, prata, bronze) e rede (pública, privada).
    Com mencoes=True, também as menções honrosas, por estado e rede (numa lista única ou numa por nível).

    Relatórios que não existem ou vêm sem tabela são pulados. O ano vem do título do relatório ou, sem ele,
    do nome da pasta; a esfera (E, M, F, P) vira o nome por extenso."""
    premiacoes: list[Premiacao] = []
    for pasta in pastas_das_edicoes():
        redes_da_edicao = set()
        for medalha in MEDALHAS:
            for sufixo, rede in REDES:
                url = f"{BASE}/{pasta}/verRelatorioPremiados{medalha}{sufixo}"
                ano, achadas = _premiacoes(url, pasta, rede, medalha)
                if ano is None:
                    continue
                redes_da_edicao.add(sufixo)
                premiacoes += achadas
                log(f"OBMEP {ano} {medalha:6} {rede:7} {len(achadas):5} linhas  ({pasta})")
        if not mencoes:
            continue
        # só nas redes que a edição premiou (escolas privadas entraram em 2017): sem pedir 27 listas inexistentes
        for sufixo, rede in REDES:
            if sufixo not in redes_da_edicao:
                continue
            n, ano = 0, None
            for uf in UFS:
                ano_uf, achadas = _mencoes_do_estado(pasta, uf, sufixo, rede)
                ano, n = ano or ano_uf, n + len(achadas)
                premiacoes.extend(achadas)
            log(f"OBMEP {ano or ano_da_pasta(pasta)} Menção {rede:7} {n:5} linhas  ({pasta})")
    return premiacoes
