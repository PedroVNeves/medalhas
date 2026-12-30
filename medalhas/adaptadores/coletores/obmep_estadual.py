"""Coleta as medalhas estaduais/regionais da OBMEP, separadas da premiação nacional.

Fontes oficiais: relatórios por UF, nível e categoria em premiacao.obmep.org.br.
A 18ª e a 19ª edições (2023 e 2024) usam o caminho Regional; da 20ª (2025) em diante, Estadual.
A edição de 2026 é preparada para coleta assim que os relatórios estaduais forem publicados em 2027.
As listas estaduais não dão direito ao PIC nem integram a premiação nacional/edital IMPA Tech.
"""
from ...dominio.premiacao import BRONZE, OURO, PRATA, UFS, Premiacao
from . import obmep
from .http import baixar

PREFIXO_POR_ANO = {2023: "Regional", 2024: "Regional", 2025: "Estadual", 2026: "Estadual"}
MEDALHAS = {OURO.lower(): OURO, PRATA.lower(): PRATA, BRONZE.lower(): BRONZE}


def coletar(log=print) -> list[Premiacao]:
    """Lê relatórios estaduais publicados (UF × nível × categoria), incluindo 2026 quando disponíveis."""
    premiacoes: list[Premiacao] = []
    for pasta in obmep.pastas_das_edicoes():
        ano_edicao = obmep.ano_da_pasta(pasta)
        prefixo = PREFIXO_POR_ANO.get(ano_edicao)
        if not prefixo:
            continue
        # A premiação estadual de 2026 só será publicada em 2027. Não falha o build
        # enquanto a primeira lista ainda não estiver no ar; depois disso, exige a série completa.
        if ano_edicao == 2026:
            primeira_url = (f"{obmep.BASE}/{pasta}/verRelatorioPremiados{prefixo}PorNivel-"
                            f"{UFS[0]}.{obmep.NIVEIS[0]}{obmep.REDES[0][0]}")
            if not baixar(primeira_url, esperado="<table"):
                log("OBMEP estadual 2026: relatórios ainda não publicados; edição aguardando 2027")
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
                        medalha = MEDALHAS.get((linha.get("medalha") or "").strip().lower())
                        if not medalha:
                            raise ValueError(f"{url}: medalha estadual desconhecida: {linha.get('medalha')!r}")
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
