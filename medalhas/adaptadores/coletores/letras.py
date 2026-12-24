"""Leitura de PDFs sem texto em que cada letra é um desenho (OMM 2008 e 2025, salvos por "Microsoft: Print To PDF").

A página não guarda caracteres, só os contornos preenchidos. Como a mesma letra, no mesmo tamanho, tem sempre o mesmo
contorno (a menos do arredondamento), cada um é comparado com a tabela letras.json e vira texto com posição, no formato
de coletores.pdf. É leitura exata, não reconhecimento de imagem: o contorno que não está na tabela levanta
LetraDesconhecida, e nada é adivinhado.

A tabela tem {comandos do contorno: [[texto, pontos], ...]}, com o fim de cada comando em décimos de ponto, a partir do
canto do desenho. Serve para as fontes e os tamanhos desses arquivos; outro PDF pode precisar de letras novas.
"""
import json
from functools import lru_cache
from pathlib import Path

from .pdf import montar_linhas

_TABELA = Path(__file__).with_name("letras.json")
TOLERANCIA = 6            # décimos de ponto: contornos da mesma letra variam até 5; de letras diferentes, 13 ou mais
MAIOR_LETRA = 30.0        # em pontos: acima disto é fundo de célula ou figura
MAIOR_BARRA = 12.0        # retângulo com lado maior que isto é borda de tabela, não I, l nem hífen
ALTURA_DO_TEXTO = 6.0     # do texto comum; acima de ALTURA_DE_TITULO, os vãos crescem na proporção da letra
ALTURA_DE_TITULO = 8.5
VAO_ENTRE_PALAVRAS = 1.5
VAO_ENTRE_COLUNAS = 4.8
_BARRA = "I/l"            # nestas fontes o I maiúsculo e o l minúsculo são o mesmo retângulo (_desfazer_barras)


class LetraDesconhecida(ValueError):
    """Um desenho do tamanho de uma letra não está na tabela."""


@lru_cache(maxsize=1)
def _tabela() -> dict[str, list]:
    return json.loads(_TABELA.read_text(encoding="utf-8"))


def _multiplicar(a: tuple, b: tuple) -> tuple:
    """Matrizes de transformação do PDF (a, b, c, d, e, f): aplica a e depois b."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def desenhos(operacoes, altura: float) -> list[tuple[str, list[tuple[float, float]]]]:
    """(comandos, fim de cada comando na página, com y de cima para baixo) de cada contorno preenchido.

    operacoes: (operandos, operador) do conteúdo da página, como pypdf.generic.ContentStream entrega."""
    matriz, pilha = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), []
    comandos, pontos, achados = "", [], []
    for operandos, operador in operacoes:
        op = operador.decode() if isinstance(operador, bytes) else operador
        if op == "q":
            pilha.append(matriz)
        elif op == "Q":
            matriz = pilha.pop()
        elif op == "cm":
            matriz = _multiplicar(tuple(float(v) for v in operandos), matriz)
        elif op in ("m", "l", "c"):
            x, y = (float(v) for v in operandos[-2:])
            comandos += op
            pontos.append((x * matriz[0] + y * matriz[2] + matriz[4],
                           altura - (x * matriz[1] + y * matriz[3] + matriz[5])))
        elif op == "re":
            comandos += "r"
        elif op in ("f", "f*", "F", "n", "S", "s", "B", "b"):
            if op in ("f", "f*", "F") and pontos and "r" not in comandos:
                achados.append((comandos, pontos))
            comandos, pontos = "", []
    return achados


def _letra(comandos: str, pontos: list[tuple[float, float]]) -> tuple[float, float, float, float, str] | None:
    """(x, topo, direita, base, texto) de um desenho; None se ele é borda ou figura."""
    xs, ys = [x for x, _ in pontos], [y for _, y in pontos]
    x, topo, direita, base = min(xs), min(ys), max(xs), max(ys)
    lado = max(direita - x, base - topo)
    if lado > MAIOR_LETRA or (len(pontos) == 4 and lado > MAIOR_BARRA):
        return None
    forma = [v for px, py in pontos for v in ((px - x) * 10, (py - topo) * 10)]
    melhor, texto = min(((max(abs(a - b) for a, b in zip(forma, modelo)), t)
                         for t, modelo in _tabela().get(comandos, ())), default=(TOLERANCIA + 1, ""))
    if melhor > TOLERANCIA:
        raise LetraDesconhecida(f"desenho sem letra na tabela, em x={x:.0f} y={topo:.0f} ({comandos})")
    return x, topo, direita, base, texto


def _em_linhas(letras: list[tuple]) -> list[list[tuple]]:
    """As letras de cada linha, da esquerda para a direita. Uma linha junta as letras cuja altura cruza o meio dela."""
    linhas: list[list] = []   # [topo, base, letras]
    for letra in sorted(letras, key=lambda t: t[1] + t[3]):
        meio = (letra[1] + letra[3]) / 2
        for linha in reversed(linhas[-4:]):
            if linha[0] - 1 <= meio <= linha[1] + 1 or letra[1] <= (linha[0] + linha[1]) / 2 <= letra[3]:
                linha[0], linha[1] = min(linha[0], letra[1]), max(linha[1], letra[3])
                linha[2].append(letra)
                break
        else:
            linhas.append([letra[1], letra[3], [letra]])
    return [sorted(linha[2]) for linha in linhas]


def _desfazer_barras(palavra: list[str]) -> str:
    """Escreve a palavra decidindo, pela vizinhança, se cada barra é I ou l: I no começo da palavra ou ao lado só de
    maiúsculas (II, XIX, SESI/SENAI); l no resto. Nenhum nome próprio começa com l minúsculo."""
    texto = ""
    for i, letra in enumerate(palavra):
        if letra == _BARRA:
            vizinhas = [v for v in palavra[max(0, i - 1):i + 2] if v.isalpha()]
            letra = "I" if not texto or texto[-1] in "-.(" or (
                texto[-1].isupper() and all(v.isupper() for v in vizinhas)) else "l"
        texto += letra
    return texto


def trechos(operacoes, altura: float) -> list[tuple[float, float, str]]:
    """(y, x, texto) de cada célula da página, como coletores.pdf.trechos."""
    letras = [letra for comandos, pontos in desenhos(operacoes, altura) if (letra := _letra(comandos, pontos))]
    achados = []
    for linha in _em_linhas(letras):
        alta = max(base - topo for _, topo, _, base, _ in linha)
        escala = alta / ALTURA_DO_TEXTO if alta > ALTURA_DE_TITULO else 1.0
        y = round(max(base for *_, base, _ in linha), 1)
        celulas: list[tuple[float, list[list[str]]]] = []
        fim = None
        for x, _, direita, _, texto in linha:
            if fim is None or x - fim > VAO_ENTRE_COLUNAS * escala:
                celulas.append((x, [[]]))
            elif x - fim > VAO_ENTRE_PALAVRAS * escala:
                celulas[-1][1].append([])
            celulas[-1][1][-1].append(texto)
            fim = direita if fim is None else max(fim, direita)
        achados += [(y, round(x, 1), " ".join(map(_desfazer_barras, palavras))) for x, palavras in celulas]
    return sorted(achados)


def linhas(pagina) -> list[tuple[float, list[tuple[float, str]]]]:
    """As linhas de uma página sem texto, no formato de coletores.pdf.linhas."""
    # importado só aqui, como em coletores.pdf.paginas: só quem gera a base precisa do pypdf
    from pypdf.generic import ContentStream

    operacoes = ContentStream(pagina.get_contents(), pagina.pdf).operations
    return montar_linhas(trechos(operacoes, float(pagina.mediabox.height)))
