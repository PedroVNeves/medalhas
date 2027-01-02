"""Adaptadores isolados: leitura das páginas oficiais, registro de coletores, limites por IP e validação da API."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from medalhas.adaptadores import coletores
from medalhas.adaptadores.coletores import aobm, egoi, ioai, itabirana, letras, obi, obm, obmep, obq, omif, omm, onee
from medalhas.adaptadores.http import limites, robos
from medalhas.adaptadores.http.api_v1 import ParametroInvalido, parametros
from medalhas.adaptadores.sqlite import conexao
from medalhas.dominio.olimpiadas import CATALOGO


class TestColetores(unittest.TestCase):
    def test_toda_olimpiada_do_catalogo_tem_coletor(self):
        self.assertEqual([c.sigla for c in coletores.todos()], list(CATALOGO))

    def test_ano_da_pasta_da_obmep(self):
        self.assertEqual(obmep.ano_da_pasta("2014"), 2014)
        self.assertEqual(obmep.ano_da_pasta("15aobmep"), 2019)
        self.assertEqual(obmep.ano_da_pasta("16aobmep"), 2021)   # não houve OBMEP em 2020

    def test_edicao_da_obmep_no_ar_antes_de_entrar_no_indice(self):
        def pastas(no_indice, no_ar):
            pedidos = []

            def baixar(url, esperado=None, renovar=False):
                pedidos.append(url)
                if url == obmep.INDICE:
                    self.assertTrue(renovar)   # a cópia guardada esconderia as edições novas
                    return "".join(f'<a href="http://premiacao.obmep.org.br/{x}/mapa.htm">' for x in no_indice)
                return "<h1>Premiados</h1>" if url.split("/")[3] in no_ar else None
            with mock.patch.object(obmep, "baixar", baixar):
                return obmep.pastas_das_edicoes(), pedidos
        antigas = ["2018", "16aobmep", "20obmep"]
        self.assertEqual(pastas(antigas, {"21obmep"})[0], [*antigas, "21obmep"])
        self.assertEqual(pastas(antigas, set())[0], antigas)                # ainda não saiu
        achadas, pedidos = pastas([*antigas, "21obmep"], {"21obmep"})       # já no índice: não entra em dobro
        self.assertEqual(achadas, [*antigas, "21obmep"])
        self.assertEqual(pedidos[1:], ["http://premiacao.obmep.org.br/22obmep/mapa.htm"])
        self.assertEqual(obmep.ano_da_pasta("21obmep"), 2026)

    def test_indice_da_obm_e_sempre_renovado(self):
        with mock.patch.object(obm, "baixar", return_value="https://www.obm.org.br/premiados-obm-2026/") as baixar:
            self.assertEqual(obm.paginas_dos_anos(), ["https://www.obm.org.br/premiados-obm-2026/"])
        self.assertTrue(baixar.call_args.kwargs["renovar"])

    def test_obm_com_o_estado_numa_coluna_propria(self):
        # até 2025 "Fortaleza – CE" vinha numa coluna só; em 2026 são duas
        def premiacoes(cabecalho, cidade):
            pagina = (f'<title>Premiados – OBM – 2026</title><div class="post-body"><p>Nível 1</p><table><tr><th>Nome'
                      f'</th>{cabecalho}<th>Pontos</th><th>Prêmio</th></tr><tr><td>Ana Lima</td>{cidade}'
                      '<td>90</td><td>Ouro</td></tr></table></main>')
            with mock.patch.object(obm, "paginas_dos_anos", return_value=["https://x/premiados-obm-2026/"]), \
                    mock.patch.object(obm, "baixar", return_value=pagina):
                return [(x["nome"], x["municipio"], x["uf"], x["medalha"]) for x in obm.coletar(log=lambda _: None)]
        esperado = [("Ana Lima", "Fortaleza", "CE", "Ouro")]
        self.assertEqual(premiacoes("<th>Cidade</th><th>Estado</th>", "<td>Fortaleza</td><td>CE</td>"), esperado)
        self.assertEqual(premiacoes("<th>Cidade – Estado</th>", "<td>Fortaleza – CE</td>"), esperado)

    def test_relatorio_da_obmep(self):
        pagina = """<h1>OBMEP 2019</h1><table>
            <tr><th>Nível 1</th></tr>
            <tr><th>Nome</th><th>Escola</th><th>Município</th><th>UF</th></tr>
            <tr><td>ANA&nbsp;LIMA</td><td>EE X</td><td>Natal</td><td>RN</td></tr></table>"""
        esperado = {"nome": "ANA LIMA", "escola": "EE X", "municipio": "Natal", "uf": "RN", "nivel": "1"}
        self.assertEqual(obmep.ler_relatorio(pagina), (2019, [esperado]))

    def test_relatorio_da_obmep_no_formato_de_2026(self):
        # o nível é um título antes da tabela e o nome é uma célula <th>, sem </td> nas outras
        def bloco(nivel, nome, uf):
            titulos = "".join(f'<th scope="col">{c}</th>' for c in ("Posição", "Nome", "Escola", "Tipo", "Município",
                                                                    "UF", "Medalha"))
            return f"""<section><h2 id="t{nivel}">Nível {nivel}</h2><div class="tabela"><table class="m023c0c">
                <thead><tr>{titulos}</tr></thead><tbody>
                <tr><td>1<th scope="row">{nome}<td>EE X<td>E<td>NATAL<td>{uf}<td><i class="med Ouro">Ouro</i></td>
                </tbody></table></div></section>"""
        pagina = ('<h1>Alunos Premiados <span>21ª OBMEP 2026</span></h1><nav><a href="#n1">Nível 1</a>'
                  '<a href="#n2">Nível 2</a></nav>' + bloco(1, "ANA LIMA", "RN") + bloco(2, "BIA COSTA", "PB"))
        ano, linhas = obmep.ler_relatorio(pagina)
        self.assertEqual(ano, 2026)
        self.assertEqual([(x["nome"], x["escola"], x["tipo"], x["municipio"], x["uf"], x["medalha"], x["nivel"])
                          for x in linhas], [("ANA LIMA", "EE X", "E", "NATAL", "RN", "Ouro", "1"),
                                             ("BIA COSTA", "EE X", "E", "NATAL", "PB", "Ouro", "2")])

    def test_lista_da_obmep_com_colunas_trocadas_e_recusada(self):
        from medalhas.adaptadores.coletores.http import RespostaInesperada
        trocada = self.lista_da_obmep(("1", "ANA LIMA")).replace("<td>PB</td>", "").replace("<td>1</td>", "<td>")
        with self.assertRaises(RespostaInesperada):
            self.coletar_obmep({"verRelatorioPremiadosOuro.do.htm": trocada})

    def coletar_obmep(self, paginas: dict[str, str], **kw) -> tuple[list[dict], list[str]]:
        """(premiações, endereços pedidos) de uma edição falsa, a '20obmep': `paginas` são as listas que existem
        (o resto responde como 404)."""
        pedidos = []

        def baixar(url, esperado=None):
            pedidos.append(url.rsplit("/", 1)[1])
            return paginas.get(pedidos[-1])
        with mock.patch.object(obmep, "baixar", baixar), \
                mock.patch.object(obmep, "pastas_das_edicoes", return_value=["20obmep"]):
            return obmep.coletar(log=lambda _: None, **kw), pedidos

    @staticmethod
    def lista_da_obmep(*niveis_e_nomes: tuple[str, str]) -> str:
        """Lista de premiados no formato das edições recentes: coluna de posição sem título e um bloco por nível."""
        blocos = "".join(
            f"<tr><th colspan=7>Nível {nivel}</th></tr>"
            "<tr><th></th><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th><th>Menção</th></tr>"
            f"<tr><td>1</td><td>{nome}</td><td>EM UM</td><td>M</td><td>UMBUZEIRO</td><td>PB</td><td>Sim</td></tr>"
            for nivel, nome in niveis_e_nomes)
        return f"<h1>Alunos Premiados de Escolas Públicas - 20ª OBMEP 2025</h1><table>{blocos}</table>"

    def test_mencoes_da_obmep_publicadas_so_por_nivel(self):
        # a 20ª OBMEP (2025) não tem a lista única do estado: as menções saem numa lista por nível
        premiacoes, _ = self.coletar_obmep({
            "verRelatorioPremiadosOuro.do.htm": self.lista_da_obmep(("3", "ANA LIMA")),
            "verRelatorioPremiadosMencao-PB.1.do.htm": self.lista_da_obmep(("1", "BIA COSTA")),
            "verRelatorioPremiadosMencao-PB.2.do.htm": self.lista_da_obmep(("2", "NICOLAS SILVA")),
        }, mencoes=True)
        mencoes = [p for p in premiacoes if p["medalha"] == "Menção Honrosa"]
        self.assertEqual([(p["nome"], p["nivel"], p["ano"], p["rede"], p["esfera"], p["uf"]) for p in mencoes],
                         [("BIA COSTA", "1", 2025, "Pública", "Municipal", "PB"),
                          ("NICOLAS SILVA", "2", 2025, "Pública", "Municipal", "PB")])
        self.assertEqual(mencoes[1]["fonte"],   # o link é o da lista em que a pessoa está
                         "http://premiacao.obmep.org.br/20obmep/verRelatorioPremiadosMencao-PB.2.do.htm")
        self.assertEqual(len(premiacoes), 3)    # o ouro e as duas menções

    def test_mencoes_da_obmep_com_lista_unica_nao_entram_duas_vezes(self):
        # a 19ª (2024) tem a lista única e as por nível, com o mesmo conteúdo: vale a única, e só ela é pedida
        premiacoes, pedidos = self.coletar_obmep({
            "verRelatorioPremiadosOuro.do.htm": self.lista_da_obmep(("3", "ANA LIMA")),
            "verRelatorioPremiadosMencao-PB.do.htm": self.lista_da_obmep(("1", "BIA COSTA"), ("2", "NICOLAS SILVA")),
            "verRelatorioPremiadosMencao-PB.1.do.htm": self.lista_da_obmep(("1", "BIA COSTA")),
            "verRelatorioPremiadosMencao-PB.2.do.htm": self.lista_da_obmep(("2", "NICOLAS SILVA")),
        }, mencoes=True)
        mencoes = [p for p in premiacoes if p["medalha"] == "Menção Honrosa"]
        self.assertEqual([(p["nome"], p["nivel"]) for p in mencoes], [("BIA COSTA", "1"), ("NICOLAS SILVA", "2")])
        self.assertTrue(all(p["fonte"].endswith("Mencao-PB.do.htm") for p in mencoes))
        self.assertNotIn("verRelatorioPremiadosMencao-PB.1.do.htm", pedidos)
        # rede que a edição não premiou: nenhuma lista de menção é pedida, nem a única nem as por nível
        self.assertFalse([p for p in pedidos if "Mencao" in p and ".privada." in p])

    def test_obmep_sem_mencoes_nao_pede_as_listas_de_mencao(self):
        premiacoes, pedidos = self.coletar_obmep({
            "verRelatorioPremiadosOuro.do.htm": self.lista_da_obmep(("3", "ANA LIMA")),
            "verRelatorioPremiadosMencao-PB.2.do.htm": self.lista_da_obmep(("2", "NICOLAS SILVA")),
        })
        self.assertEqual([p["nome"] for p in premiacoes], ["ANA LIMA"])
        self.assertFalse([p for p in pedidos if "Mencao" in p])

    def test_tabelas_da_obm_e_das_internacionais(self):
        tabela = ('<table><tr><th>Nome</th><th>Prêmio</th><th>Cidade – Estado</th></tr>'
                  '<tr><td>Ana <b>Lima</b></td><td>Ouro</td><td>Fortaleza – CE</td></tr><tr><td> </td></tr>'
                  '<TR><TD>Bia Souza</TD><TD>Prata</TD><TD>Recife – PE</TD></TR></table>')
        pagina = f'<title>Premiados – OBM – 2023</title><div class="post-body"><p>Nível 1</p>{tabela}</main>'
        ano, linhas = obm.ler_pagina(pagina)
        self.assertEqual(ano, 2023)
        self.assertEqual(linhas, [
            {"nome": "Ana Lima", "premio": "Ouro", "cidade": "Fortaleza – CE", "nivel": "1"},
            {"nome": "Bia Souza", "premio": "Prata", "cidade": "Recife – PE", "nivel": "1"}])
        from medalhas.adaptadores.coletores import obm_internacional
        pagina = f'<div class="post-body"><p>41ª OIM, Buenos Aires (2026)</p>{tabela}</main>'
        linhas = obm_internacional.ler_pagina(pagina, None)
        self.assertEqual([(r["nome"], r["ano"], r["premio"]) for r in linhas],
                         [("Ana Lima", 2026, "Ouro"), ("Bia Souza", 2026, "Prata")])

    def test_cidade_e_premio_da_obm(self):
        self.assertEqual(obm.separar_cidade("Fortaleza – CE"), ("Fortaleza", "CE"))
        self.assertEqual(obm.separar_cidade("Rio de Janeiro (RJ)"), ("Rio de Janeiro", "RJ"))
        self.assertEqual(obm.categoria_do_premio("Medalha de Ouro"), "Ouro")
        self.assertEqual(obm.categoria_do_premio("Menção Honrosa"), "Menção Honrosa")
        self.assertEqual(obm.categoria_do_premio("1º Prêmio"), "1º Prêmio")

    def test_resultados_da_egoi_pela_cor_da_linha(self):
        pagina = """<table><tr><th>Year</th><th>Name</th><th>Score</th><th>Rank</th></tr>
            <tr><td rowspan="2">2025</td><td style="background: #fee101"><a>Ana Lima</a></td>
                <td style="background: #fee101">596</td><td>3</td></tr>
            <tr><td><a>Bia Souza</a></td><td>120</td><td>140</td></tr>
            <tr><td>2024</td><td style="background: #D28140">Ana Lima</td><td>300</td><td>80</td></tr></table>"""
        self.assertEqual(egoi.ler_resultados(pagina), [   # Bia não tem cor: sem medalha
            {"ano": 2025, "nome": "Ana Lima", "medalha": "Ouro", "pontos": "596"},
            {"ano": 2024, "nome": "Ana Lima", "medalha": "Bronze", "pontos": "300"}])

    def test_linha_da_obq_em_colunas_e_num_trecho_so(self):
        colunas = [(60, "MATO GROSSO DO SUL"), (143, "ANA LIMA(1)"), (354, "2º ANO EM"), (395, "COLÉGIO X"),
                   (701, "64,60"), (749, "77,83")]
        self.assertEqual(obq._registro(colunas), {"uf": "MS", "nome": "ANA LIMA(1)", "serie": "2º ANO EM",
                                                  "x_serie": 354, "escola": "COLÉGIO X", "nota": "64,60"})
        junto = [(60, "MATO GROSSO DO SUL BIA REIS (PCD) 3º ANO EM INSTITUTO FEDERAL CAMPUS"), (701, "61,40 72,28")]
        r = obq._registro(junto)
        self.assertEqual((r["uf"], obq._limpar_nome(r["nome"]), r["escola"], r["nota"]),
                         ("MS", "BIA REIS", "INSTITUTO FEDERAL CAMPUS", "61,40"))
        self.assertIsNone(obq._registro([(395, "NILOPOLIS")]))   # resto do nome da escola, linha de baixo

    def test_estado_da_instituicao_federal(self):
        self.assertEqual(omif.uf_da_instituicao("IFES - CAMPUS VITORIA"), "ES")
        self.assertEqual(omif.uf_da_instituicao("IF Sudeste MG - Campus Muriaé"), "MG")
        self.assertEqual(omif.uf_da_instituicao("IFSUL - CAMPUS PASSO FUNDO"), "RS")      # não confunde com IFS (SE)
        self.assertEqual(omif.uf_da_instituicao("IFPE CAMPUS RECIFE"), "PE")
        self.assertEqual(omif.uf_da_instituicao("INSTITUTO FEDERAL DE SERGIPE - ITABAIANA"), "SE")
        self.assertIsNone(omif.uf_da_instituicao("ESCOLA X"))

    def test_faixas_da_itabirana(self):
        self.assertEqual(itabirana._faixa("MEDALHAS DE OURO"), "Ouro")
        self.assertEqual(itabirana._faixa("Medalha de Prata"), "Prata")
        self.assertEqual(itabirana._faixa("Medalha Elas em Destaque"), "Elas em Destaque")
        self.assertIsNone(itabirana._faixa("Nível 1"))
        # 2026: a premiação quebra em duas linhas no PDF, e a primeira metade vale como título
        self.assertEqual(itabirana._faixa("Medalha Elas em"), "Elas em Destaque")
        self.assertEqual(itabirana._faixa("Menção Honrosa Elas em"), "Menção Honrosa")

    def test_pdfs_da_itabirana_em_qualquer_pasta_do_site(self):
        pagina = """<a href="/static/pdfs/resultado/Resultado-Final-OIM-2024.pdf">a</a>
            <a href="/noticias/premiados2026/geral.pdf">b</a> <a href="/noticias/premiados2026/geral.pdf">b</a>
            <a href="https://www.olimpiadaitabirana.com.br/noticias/premiados2026/elas.pdf">c</a>
            <a href="https://outro.site/x.pdf">d</a>"""
        self.assertEqual(itabirana.pdfs_da_pagina(pagina), [
            "/static/pdfs/resultado/Resultado-Final-OIM-2024.pdf", "/noticias/premiados2026/geral.pdf",
            "/noticias/premiados2026/elas.pdf"])

    def test_quadro_da_obi_corrente(self):
        pagina = """<h2>Quadro de Medalhas - OBI2026 - Modalidade Programação Nível Mirim</h2><table>
            <tr><td colspan="2">Classif.</td><td>Nota<sup>1</sup}</td><td>Nome</td><td>Escola</td>
                <td>Cidade</td><td>Estado</td></tr>
            <tr><td><img src="/static/img/medalhinha_ouro.gif"></td><td>1</td><td>454</td><td>Ana Lima</td>
                <td>EE X</td><td>Natal</td><td>RN</td></tr></table>"""
        self.assertEqual(obi.ano_do_quadro(pagina), 2026)
        self.assertEqual(obi.nivel_da_pagina(pagina, "pm"), "Programação Nível Mirim")
        self.assertEqual(obi.ler_quadro(pagina), [{"pontos": "454", "nome": "Ana Lima", "escola": "EE X",
                                                   "municipio": "Natal", "uf": "RN", "medalha": "Ouro"}])
        indice = '<a href="/resultados/qmerito/p1/">P1</a><a href="/resultados/qmerito/pm/">PM</a>'
        self.assertEqual(obi.quadros_correntes(indice), [
            ("p1", f"{obi.BASE}/resultados/qmerito/p1/"), ("pm", f"{obi.BASE}/resultados/qmerito/pm/")])

    def test_edicoes_da_ioai_pelo_menu_do_site(self):
        menu = """<a href='https://ioai-official.org/bulgaria-2024/results/'>2024 Results &amp; awards</a>
                  <a href='https://ioai-official.org/china-2025/results-2025/'>2025 Results</a>
                  <a href='https://ioai-official.org/about/'>About</a>"""
        with mock.patch.object(ioai, "baixar", return_value=menu):
            self.assertEqual(ioai.edicoes(), {2024: "https://ioai-official.org/bulgaria-2024/results/",
                                              2025: "https://ioai-official.org/china-2025/results-2025/"})

    def test_rede_da_itabirana(self):
        self.assertEqual(itabirana._rede("Pública Não Seletiva"), "Pública")
        self.assertEqual(itabirana._rede("Privada"), "Privada")
        self.assertIsNone(itabirana._rede(None))

    def test_resultados_da_ioai_so_do_brasil(self):
        pagina = """<table><tr><th>rank</th><th>name</th><th>team</th><th>total</th><th>award</th></tr>
            <tr><td>1</td><td>Artem G</td><td>Russia 1</td><td>428</td><td>Gold + 1st Place</td></tr>
            <tr><td>56</td><td>Miguel Vale</td><td>Brazil 1 🇧🇷</td><td>171,1</td><td>Silver</td></tr>
            <tr><td>90</td><td>Rafa Lima</td><td>Brazil</td><td>18</td><td>Honourable Mention</td></tr>
            <tr><td>99</td><td>Caio Reis</td><td>Brazil</td><td>10</td><td></td></tr></table>"""
        self.assertEqual(ioai.ler_resultados(pagina), [
            {"nome": "Miguel Vale", "medalha": "Prata", "pontos": "171,1"},
            {"nome": "Rafa Lima", "medalha": "Menção Honrosa", "pontos": "18"}])


def desenhar(*celulas, altura=800.0):
    """Operações de um PDF em que cada (x, y do topo, texto) está desenhado com os contornos de letras.json."""
    modelos = {}
    for comandos, lista in letras._tabela().items():
        for texto, forma in lista:
            modelos.setdefault(texto, (comandos, forma))
    operacoes = []
    for x, y, texto in celulas:
        for letra in texto:
            if letra == " ":
                x += 2.4
                continue
            comandos, forma = modelos[letra if letra not in "Il" else letras._BARRA]
            pontos = [(a / 10, b / 10) for a, b in zip(forma[::2], forma[1::2])]
            operacoes += [([], b"q"), ([1, 0, 0, 1, x, altura - y], b"cm")]
            operacoes += [([0, 0, 0, 0, a, -b] if c == "c" else [a, -b], c.encode())
                          for c, (a, b) in zip(comandos, pontos)]
            operacoes += [([], b"h"), ([], b"f"), ([], b"Q")]
            x += max(a for a, _ in pontos) + 0.6
    return operacoes


class TestLetrasDesenhadas(unittest.TestCase):
    """O leitor de PDFs em que cada letra é um desenho (coletores.letras)."""

    def linhas(self, *celulas):
        return [[t for _, t in itens] for _, itens in letras.montar_linhas(letras.trechos(desenhar(*celulas), 800.0))]

    def test_le_linhas_palavras_e_colunas(self):
        self.assertEqual(self.linhas((50, 100, "Zena Quaresma"), (250, 100, "Rua Nova"), (50, 130, "Beto Prado")),
                         [["Zena Quaresma", "Rua Nova"], ["Beto Prado"]])

    def test_i_maiusculo_e_l_minusculo_tem_o_mesmo_desenho(self):
        for texto in ("Iara Leal", "XIX", "III", "SESI/SENAI", "Coluni", "Bela Ilha", "Wellen"):
            with self.subTest(texto=texto):
                self.assertEqual(self.linhas((50, 100, texto)), [[texto]])

    def test_letra_fora_da_tabela_levanta_erro_em_vez_de_adivinhar(self):
        rabisco = [([0, 0], b"m"), ([5, 1], b"l"), ([1, 4], b"l"), ([6, 6], b"l"), ([0, 7], b"l"), ([], b"f")]
        with self.assertRaises(letras.LetraDesconhecida):
            letras.trechos(rabisco, 800.0)
        esticada = [([1.5, 0, 0, 1, *a[4:]], o) if o == b"cm" else (a, o) for a, o in desenhar((50, 100, "N"))]
        with self.assertRaises(letras.LetraDesconhecida):
            letras.trechos(esticada, 800.0)

    def test_borda_de_tabela_e_fundo_de_celula_nao_sao_letras(self):
        def caixa(x, y, largura, altura):
            return [([x, y], b"m"), ([x + largura, y], b"l"), ([x + largura, y - altura], b"l"),
                    ([x, y - altura], b"l"), ([], b"h"), ([], b"f")]
        self.assertEqual(letras.trechos(caixa(40, 700, 0.8, 14.3) + caixa(40, 700, 500, 0.8) + caixa(40, 700, 90, 14),
                                        800.0), [])

    def test_tabela_nao_tem_duas_letras_com_contornos_parecidos(self):
        for comandos, lista in letras._tabela().items():
            for i, (a, forma_a) in enumerate(lista):
                for b, forma_b in lista[:i]:
                    if a != b:
                        distancia = max(abs(p - q) for p, q in zip(forma_a, forma_b))
                        self.assertGreater(distancia, 2 * letras.TOLERANCIA, (comandos, a, b))


def link_do_drive(arquivo, rotulo):
    return f'<a class="x" href="https://drive.google.com/file/d/{arquivo}/view?usp=sharing">{rotulo}</a>'


class TestOMM(unittest.TestCase):
    """Olimpíada Mineira de Matemática: índice, um caso por formato de lista e a coleta. Nomes fictícios."""

    ACERVO = ('<a href="/view/omm-rmm/omm/omm-2026">OMM 2026</a><p><b>2</b><b> 02</b><b>5</b></p>Regulamento: Provas : '
              + link_do_drive("prova25", "N1") + "Premiados: " + link_do_drive("n1_25", "N1")
              + link_do_drive("n2-25", "N2") + "<p>2 019</p> 1ª fase: " + link_do_drive("gab19", "Gabarito")
              + "Premiados: " + link_do_drive("med19", "medalhas") + " e " + link_do_drive("men19", "menções")
              + "<p>2 0 07</p>1ª fase: " + link_do_drive("p07", "N1") + "Premiados: medalhas e menções"
              + "<p>2 0 04</p>F ase única: " + link_do_drive("p04", "N1") + "Premiados: medalhas e menções")

    def ler(self, *linhas):
        return [(r["nome"], r["escola"], r["cidade"], r["nivel"], r["faixa"], r["exclusiva"])
                for r in omm.ler_pdf(list(linhas))]

    def test_acervo_so_com_as_listas_de_premiados(self):
        self.assertEqual(omm.edicoes_do_acervo(self.ACERVO), {2025: ["n1_25", "n2-25"], 2019: ["med19", "men19"]})

    def test_edicao_corrente_vem_da_pagina_dela_ate_entrar_no_acervo(self):
        corrente = ("P rovas " + link_do_drive("prova26", "N1") + "P remiados Premiados e indicados: "
                    + link_do_drive("n1_26", "N1"))
        for pagina, esperado in ((corrente, ["n1_26"]), ("Provas " + link_do_drive("prova26", "N1"), None)):
            with mock.patch.object(omm, "baixar", lambda url, **_: self.ACERVO if url == omm.ACERVO else pagina):
                self.assertEqual(omm.edicoes().get(2026), esperado)
        no_acervo = self.ACERVO.replace("omm-2026", "omm-2025")
        with mock.patch.object(omm, "baixar", lambda url, **_: no_acervo if url == omm.ACERVO else corrente):
            self.assertEqual(omm.edicoes()[2025], ["n1_25", "n2-25"])

    def test_acervo_sem_nenhuma_lista_falha(self):
        with mock.patch.object(omm, "baixar", lambda url, **_: "Premiados"), self.assertRaises(LookupError):
            omm.edicoes()

    def test_niveis_em_romanos_e_faixa_em_titulo(self):
        self.assertEqual(self.ler(
            [(36, "25/07/2024, 16:59"), (300, "Lista.html")], [(36, "Nível III")], [(36, "Medalha de Ouro")],
            [(36, "Zena Quaresma"), (232, "Colégio Um"), (433.4, "Betim")],
            [(36, "Menção Honrosa")], [(36.4, "Beto Prado"), (232, "Colégio Dois"), (433, "Araxá")],
            [(36, "Caio Lume"), (232, "Colégio Três")], [(36, "Nível I")], [(36, "Medalha de Prata")],
            [(36, "Davi Sol"), (232, "Colégio Um"), (433, "Betim")],
            [(36, "file:///C:/x/Lista.html"), (560, "1/4")]), [
                ("Zena Quaresma", "Colégio Um", "Betim", "3", "Ouro", False),
                ("Beto Prado", "Colégio Dois", "Araxá", "3", "Menção Honrosa", False),
                ("Caio Lume", "Colégio Três", None, "3", "Menção Honrosa", False),
                ("Davi Sol", "Colégio Um", "Betim", "1", "Prata", False)])

    def test_palavras_partidas_nos_acentos(self):
        self.assertEqual(self.ler(
            [(257, "N"), (267, "í"), (272, "vel\xa0II")], [(49, "Ouro")],
            [(49, "C"), (56, "é"), (62, "sar\xa0Lume\xa0Magalha s"), (150, "ẽ"), (200, "E.\xa0E.\xa0Jos"), (278, "é"),
             (284, "Eug"), (305, "ê"), (310, "nio"), (371, "Vi"), (380, "ç"), (385, "osa")],
            [(49, "Prata")], [(49, "Zena\xa0\xa0Quaresma"), (200, "CAP"), (371, "Betim")],
            [(405, "Page"), (431, "1")]), [
                ("César Lume Magalhães", "E. E. José Eugênio", "Viçosa", "2", "Ouro", False),
                ("Zena Quaresma", "CAP", "Betim", "2", "Prata", False)])

    def test_mencoes_em_pdf_proprio_com_escola_em_duas_linhas(self):
        titulo = [(132, "Menções Honrosas OMM 2016")]
        self.assertEqual(self.ler(
            titulo, [(261, "Nível 1")], [(60, "Zena Quaresma"), (232, "Colégio Um"), (433, "Betim")],
            [(60, "Beto Prado"), (433, "Timóteo")], titulo, [(261, "Nível 2")],
            [(231, "Escola Estadual Prof. Fulano")], [(60, "Caio Lume"), (231, "de Tal"), (433, "Araxá")],
            [(60, "Davi Sol"), (232, "Colégio Um"), (433, "Betim")]), [
                ("Zena Quaresma", "Colégio Um", "Betim", "1", "Menção Honrosa", False),
                ("Beto Prado", None, "Timóteo", "1", "Menção Honrosa", False),
                ("Caio Lume", "Escola Estadual Prof. Fulano de Tal", "Araxá", "2", "Menção Honrosa", False),
                ("Davi Sol", "Colégio Um", "Betim", "2", "Menção Honrosa", False)])

    def test_premiacao_exclusiva_e_classificados_de_fora(self):
        cabecalho = [(52, "Nome"), (197, "Escola/Colégio"), (388, "Cidade"), (472, "Premiação")]
        self.assertEqual(self.ler(
            [(69, "Premiados da OMM 2026 - Nível 3")], [(246, "Premiação geral")], cabecalho,
            [(52, "Zena Quaresma"), (197, "Colégio Um"), (388, "Betim"), (472, "Ouro")],
            [(52, "Beto Prado"), (197, "Colégio Um"), (388, "Betim"), (472, "Menção Honrosa")], [(567, "1")],
            [(116, "Premiação exclusiva para escolas municipais e estaduais")], cabecalho,
            [(52, "Caio Lume"), (197, "EE Dois"), (388, "Araxá"), (472, "Prata")],
            [(192, "Classificadas para o TM² 2026")], cabecalho,
            [(52, "Zena Quaresma"), (197, "Colégio Um"), (388, "Betim"), (472, "OMM 2026")]), [
                ("Zena Quaresma", "Colégio Um", "Betim", "3", "Ouro", False),
                ("Beto Prado", "Colégio Um", "Betim", "3", "Menção Honrosa", False),
                ("Caio Lume", "EE Dois", "Araxá", "3", "Prata", True)])

    def coletar(self, linhas):
        with mock.patch.object(omm, "edicoes", lambda: {2026: ["abc"]}), \
                mock.patch.object(omm, "baixar_bytes", lambda url: b"%PDF-"), \
                mock.patch.object(omm, "_linhas", linhas):
            return omm.coletar(log=lambda m: None)

    def test_coleta_diz_quando_a_premiacao_e_a_exclusiva(self):
        def tabela(titulo, nome):
            return [[(1, titulo)], [(52, nome), (197, "EE Dois"), (388, "Araxá"), (472, "Prata")]]
        ps = self.coletar(lambda _: [[(1, "Nível 1")], *tabela("Premiação geral", "Zena Quaresma"),
                                     *tabela("Premiação exclusiva para escolas", "Caio Lume")])
        self.assertEqual([(p["nome"], p["premio"], p["medalha"], p["uf"], p["fonte"]) for p in ps], [
            ("Zena Quaresma", "Prata", "Prata", "MG", "https://drive.google.com/file/d/abc/view"),
            ("Caio Lume", "Prata (escolas municipais e estaduais)", "Prata", "MG",
             "https://drive.google.com/file/d/abc/view")])

    def test_lista_sem_premiados_ou_com_letra_desconhecida_interrompe(self):
        with self.assertRaisesRegex(LookupError, "2026"):
            self.coletar(lambda _: [[(1, "Nível 1")]])

        def rabisco(_):
            raise letras.LetraDesconhecida("desenho")
        with self.assertRaisesRegex(letras.LetraDesconhecida, "OMM 2026"):
            self.coletar(rabisco)


class TestCompeticoesDaAOBM(unittest.TestCase):
    """TM², Jacob Palis e Elon Lages Lima: um índice com o link de cada edição, e uma lista por edição."""

    def coletar(self, sigla, paginas):
        """Premiações de `sigla`, com `paginas` (endereço -> página) no lugar da internet."""
        with mock.patch.object(aobm, "baixar", side_effect=lambda url, **_: paginas.get(url)):
            return aobm.coletar(sigla, log=lambda _: None)

    @staticmethod
    def tabela(*linhas):
        return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in linha) + "</tr>" for linha in linhas) \
            + "</table>"

    def test_edicoes_vem_do_texto_do_link(self):
        indice = ('<a href="https://x/regulamento/">Regulamento 2026</a>'
                  '<a class="b" href="https://x/lista-2022/"><b>2ª Copa Um</b> 2023</a>'   # o endereço traz outro ano
                  '<a href="https://x/1/">1ª Copa Um 2022</a><a href="https://x/1/">1ª Copa Um 2022</a>'
                  '<a href="https://x/copa/">Copa Um</a>')
        self.assertEqual(aobm.edicoes(indice, "Copa Um"), [(2022, "https://x/1/"), (2023, "https://x/lista-2022/")])

    def test_tm2_le_as_colunas_e_os_niveis_de_cada_ano(self):
        titulo = "Torneio Meninas na Matemática"
        ps = self.coletar("TM2", {
            aobm.COMPETICOES["TM2"].indice: f'<a href="u21">2º {titulo} - 2021</a><a href="u25">6º {titulo} - 2025</a>',
            "u21": "<p>Nível A (8º e 9º anos)</p>" + self.tabela(
                ("NOME", "CIDADE", "Total", "Premiação"), ("Ana Lima", "RECIFE ( PE)", "32", "OURO")) +
                "<p>Nível B Ensino Médio</p>" + self.tabela(
                ("Nome", "NASCIMENTO", "Total", "Premiação"), ("Bia Reis", "NATAL (RN )", "22", "Menção Honrosa")),
            "u25": "<p>Nível 1 (6º e 7º anos)</p>" + self.tabela(
                ("Nome", "Cidade/Estado", "Pontos", "Prêmios"), ("Clara Dias", "Belém - PA", "18", "Prata"),
                ("", "", "", "")),
        })
        self.assertEqual(
            [(p["ano"], p["nivel"], p["nome"], p["municipio"], p["uf"], p["medalha"], p["premio"], p["pontos"],
              p["fonte"]) for p in ps],
            [(2021, "A", "Ana Lima", "RECIFE", "PE", "Ouro", "Ouro", "32", "u21"),
             (2021, "B", "Bia Reis", "NATAL", "RN", "Menção Honrosa", "Menção Honrosa", "22", "u21"),
             (2025, "1", "Clara Dias", "Belém", "PA", "Prata", "Prata", "18", "u25")])

    def test_elon_lages_lima_tem_duas_edicoes_em_2021_sem_cidade(self):
        ps = self.coletar("CEL", {
            aobm.COMPETICOES["CEL"].indice: '<a href="a">Premiados 1ª Competição Elon Lages Lima de Matemática 2021</a>'
                                            '<a href="b">Premiados 2ª Competição Elon Lages Lima de Matemática 2021</a>'
                                            '<a href="c">5ª Competição Elon lages Lima de Matemática 2024</a>',
            "a": self.tabela(("Nome", "Pontuação", "Premiação"), ("Ana Lima", "11", "Menção Honrosa")),
            "b": self.tabela(("Nome", "Pontuação", "Prêmio"), ("Ana Lima", "25", "Ouro especial")),
            "c": self.tabela(("Nome Completo", "Cidade", "Estado", "Pontuação", "Prêmio"),
                             ("Bia Reis", "Natal", "RN", "24", "Bronze")),
        })
        self.assertEqual([(p["ano"], p["nome"], p["municipio"], p["uf"], p["medalha"], p["premio"], p["pontos"],
                           p["fonte"]) for p in ps],
                         [(2021, "Ana Lima", None, None, "Menção Honrosa", "Menção Honrosa", "11", "a"),
                          (2021, "Ana Lima", None, None, "Ouro", "Ouro especial", "25", "b"),
                          (2024, "Bia Reis", "Natal", "RN", "Bronze", "Bronze", "24", "c")])
        self.assertEqual({p["nivel"] for p in ps}, {"Universitário"})

    def test_jacob_palis_de_2022_em_pdf(self):
        folha = [[(180, "1ª Competição Jacob Palis Júnior de Matemática")],
                 [(160, "PREMIADOS - NÍVEL 2 (8º e 9º anos)")],
                 [(161, "Nome"), (317, "Cidade - Estado"), (438, "Total"), (482, "Prêmio")],
                 [(106, "Ana Lima"), (321, "Fortaleza  - CE"), (444, "7"), (488, "Menção")]]
        seguinte = [[(106, "Bia Reis"), (321, "Barra dos Coqueiros - SE"), (444, "12"), (488, "Ouro")]]
        indice = {aobm.COMPETICOES["CJP"].indice: '<a href="r.pdf">Premiados 1ª Competição Jacob Palis Júnior 2022</a>'}
        with mock.patch.object(aobm, "baixar_bytes", return_value=b"%PDF-"), \
                mock.patch.object(aobm, "paginas", return_value=[folha, seguinte]), \
                mock.patch.object(aobm, "linhas_do_pdf", side_effect=enumerate):
            ps = self.coletar("CJP", indice)
            self.assertEqual([(p["ano"], p["nivel"], p["nome"], p["municipio"], p["uf"], p["premio"], p["pontos"])
                              for p in ps],
                             [(2022, "2", "Ana Lima", "Fortaleza", "CE", "Menção Honrosa", "7"),
                              (2022, "2", "Bia Reis", "Barra dos Coqueiros", "SE", "Ouro", "12")])
            seguinte[0].pop(1)   # uma coluna a menos: o formato mudou, e adivinhar trocaria a cidade pela nota
            with self.assertRaises(ValueError):
                self.coletar("CJP", indice)

    def test_edicao_que_nao_abre_ou_vem_vazia_e_falha(self):
        indice = {aobm.COMPETICOES["TM2"].indice: '<a href="u">1º Torneio Meninas na Matemática - 2019</a>'}
        for pagina in ({}, {"u": self.tabela(("Nome", "Prêmio"))}):
            with self.assertRaises(LookupError):
                self.coletar("TM2", {**indice, **pagina})


class TestLimites(unittest.TestCase):
    def setUp(self):
        grupos = {"teste": {"quantidade": 3, "janela": 60, "por_dia": 5}}
        self.patch = mock.patch.dict(limites.GRUPOS, grupos)
        self.patch.start()
        self.limitador = limites.Limitador()

    def tearDown(self):
        self.patch.stop()

    def test_cota_por_minuto(self):
        resultados = [self.limitador.consumir("teste", "1.1.1.1")[0] for _ in range(4)]
        self.assertEqual(resultados, [True, True, True, False])
        ok, cab = self.limitador.consumir("teste", "1.1.1.1")
        self.assertEqual((ok, cab["X-RateLimit-Scope"]), (False, "min"))
        self.assertTrue(self.limitador.consumir("teste", "2.2.2.2")[0])   # outro IP tem a própria cota

    def test_cota_do_site_por_minuto_e_por_dia(self):
        relogio = mock.patch.object(limites.time, "monotonic", return_value=0.0)
        with relogio as agora:
            minuto = [self.limitador.consumir("site", "1.1.1.1")[0] for _ in range(121)]
            self.assertEqual((minuto.count(True), minuto[-1]), (120, False))
            self.assertTrue(self.limitador.consumir("site", "2.2.2.2")[0])

            aceitas = 0
            for passo in range(4000):   # um pedido por segundo: nunca passa do limite por minuto
                agora.return_value = 1000.0 + passo
                permitido, cab = self.limitador.consumir("site", "3.3.3.3")
                aceitas += permitido
            self.assertEqual((aceitas, cab["X-RateLimit-Scope"]), (3000, "dia"))
            self.assertGreater(int(cab["Retry-After"]), 0)
            self.assertTrue(self.limitador.consumir("site", "2.2.2.2")[0])

    def test_teto_diario_vira_a_meia_noite_de_brasilia(self):
        import time
        from datetime import datetime
        falta = limites._meia_noite() - time.time()
        self.assertTrue(0 < falta <= 24 * 3600)
        self.assertEqual(datetime.fromtimestamp(limites._meia_noite(), limites.BRASILIA).strftime("%H:%M"), "00:00")

    def test_insistir_bloqueia_o_ip(self):
        with mock.patch.object(limites, "ABUSO_REJEICOES", 3):
            for _ in range(6):
                self.limitador.consumir("teste", "3.3.3.3")
        self.assertGreater(self.limitador.bloqueio_restante("3.3.3.3"), 0)
        self.assertEqual(self.limitador.bloqueio_restante("4.4.4.4"), 0)

    def test_teto_de_conexoes_por_ip(self):
        conexoes = limites.Conexoes()
        with mock.patch.object(limites, "MAX_CONEXOES_IP", 2):
            self.assertEqual([conexoes.entrar("5.5.5.5") for _ in range(3)], [True, True, False])
            conexoes.sair("5.5.5.5")
            self.assertTrue(conexoes.entrar("5.5.5.5"))


class TestRecusas(unittest.TestCase):
    def test_resumo_conta_ips_diferentes_por_motivo_e_recomeca(self):
        recusas = limites.Recusas()
        with mock.patch.object(limites.time, "monotonic", return_value=5000.0) as agora:
            self.assertIsNone(recusas.resumo())   # nada a dizer
            for ip in ("192.0.2.1", "192.0.2.1", "192.0.2.2"):
                recusas.registrar("conjunta", ip)
            recusas.registrar("dia", "192.0.2.1")
            agora.return_value += limites.REGISTRO_A_CADA - 1
            self.assertIsNone(recusas.resumo())   # ainda cedo
            agora.return_value += 1
            self.assertEqual(recusas.resumo(), {"evento": "recusas", "minutos": 10, "motivos": {
                "conjunta": {"recusas": 3, "ips": 2}, "dia": {"recusas": 1, "ips": 1}}})
            self.assertIsNone(recusas.resumo())
        self.assertNotIn("192.0.2", repr(vars(recusas)))


class TestBuscadores(unittest.TestCase):
    """Google e Bing confirmados pelo DNS (simulado)."""
    GOOGLE = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
    BING = "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"

    def conferir(self, agente, reverso, volta="192.0.2.1", ip="192.0.2.1"):
        def nome_reverso(_ip):
            if isinstance(reverso, Exception):
                raise reverso
            return reverso, [], [_ip]
        with mock.patch.dict(robos._conferidos, clear=True), \
                mock.patch.object(robos.socket, "gethostbyaddr", side_effect=nome_reverso) as dns, \
                mock.patch.object(robos.socket, "getaddrinfo", return_value=[(0, 0, 0, "", (volta, 0))]):
            respostas = {robos.buscador_confirmado(ip, agente) for _ in range(3)}
            self.assertEqual(len(respostas), 1)
            return respostas.pop(), dns.call_count

    def test_verdadeiros_sao_confirmados_com_uma_consulta_so(self):
        self.assertEqual(self.conferir(self.GOOGLE, "crawl-192-0-2-1.googlebot.com"), (True, 1))
        self.assertEqual(self.conferir(self.BING, "msnbot-192-0-2-1.search.msn.com"), (True, 1))
        self.assertEqual(self.conferir(self.GOOGLE, "crawl.googlebot.com", "2001:db8::1", "2001:DB8:0::1"), (True, 1))

    def test_falsos_e_falhas_nao_passam(self):
        for nome, args in {
            "outro domínio": (self.GOOGLE, "vps.exemplo.com"),
            "domínio parecido": (self.GOOGLE, "crawl.falsogooglebot.com"),
            "domínio no meio": (self.GOOGLE, "googlebot.com.exemplo.com"),
            "nome não volta ao IP": (self.GOOGLE, "crawl.googlebot.com", "198.51.100.7"),
            "Google dizendo ser Bing": (self.BING, "crawl.googlebot.com"),
            "DNS falhou": (self.GOOGLE, OSError("sem resposta")),
        }.items():
            with self.subTest(nome):
                self.assertEqual(self.conferir(*args), (False, 1))

    def test_navegador_comum_e_ip_invalido_nem_consultam_o_dns(self):
        self.assertEqual(self.conferir("Mozilla/5.0 Chrome/159.0.0.0", "crawl.googlebot.com"), (False, 0))
        self.assertEqual(self.conferir(self.GOOGLE, "crawl.googlebot.com", ip="exemplo.com"), (False, 0))

    def test_dns_lento_nao_segura_a_resposta(self):
        import threading
        solta = threading.Event()
        try:
            with mock.patch.dict(robos._conferidos, clear=True), mock.patch.object(robos, "ESPERA_DNS", 0.05), \
                    mock.patch.object(robos.socket, "gethostbyaddr", side_effect=lambda _ip: solta.wait(5)):
                self.assertFalse(robos.buscador_confirmado("192.0.2.1", self.GOOGLE))
        finally:
            solta.set()


class TestSuspeito(unittest.TestCase):
    def test_so_o_chrome_145_no_windows(self):
        windows = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/{} Safari/537.36"
        self.assertTrue(robos.suspeito(windows.format("145.0.0.0")))
        for agente in (windows.format("159.0.0.0"), windows.format("145.0.0.0") + " Edg/145.0.0.0",
                       windows.format("145.0.0.0") + " OPR/129.0.0.0", "curl/8.0", "",
                       "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/145.0.0.0 Mobile Safari/537.36"):
            with self.subTest(agente):
                self.assertFalse(robos.suspeito(agente))


class SessaoFalsa:
    def niveis(self):
        return {"1", "2", "3"}


class TestParametros(unittest.TestCase):
    def test_filtros_validos(self):
        f = parametros.filtros({"uf": "sp", "medalha": "ouro", "competicao": "OBMEP,OBM", "rede": "Pública",
                                "ano": "2019"}, SessaoFalsa())
        self.assertEqual(f, {"uf": "SP", "medalha": "Ouro", "competicao": "OBMEP,OBM", "rede": "Pública", "ano": 2019})

    def test_valores_invalidos(self):
        for params in ({"uf": "XX"}, {"medalha": "lata"}, {"competicao": "FOO"}, {"nivel": "9"}, {"ano": "abc"},
                       {"rede": "mista"}):
            with self.subTest(params=params), self.assertRaises(ParametroInvalido):
                parametros.filtros(params, SessaoFalsa())

    def test_limites_de_texto_e_pagina(self):
        with self.assertRaises(ParametroInvalido):
            parametros.texto({"nome": "x" * 101}, "nome")
        with self.assertRaises(ParametroInvalido):
            parametros.texto({"nome": "ana bia caio davi eva fabio gil hugo ivo"}, "nome")
        self.assertEqual(parametros.paginacao({"limite": "9999", "offset": "-3"}, "alunos"), (100, 0))


class TestRevisao(unittest.TestCase):
    """Comportamentos que entraram com a revisão do back-end."""

    def test_pedido_recusado_devolve_a_ficha(self):
        with mock.patch.dict(limites.GRUPOS, {"teste": {"quantidade": 2, "janela": 3600, "por_dia": 2}}):
            limitador = limites.Limitador()
            for _ in range(5):   # cada pedido inválido gasta e devolve: a cota não acaba
                self.assertTrue(limitador.consumir("teste", "1.1.1.1")[0])
                limitador.devolver("teste", "1.1.1.1")
            self.assertTrue(limitador.consumir("teste", "1.1.1.1")[0])
            self.assertTrue(limitador.consumir("teste", "1.1.1.1")[0])
            self.assertFalse(limitador.consumir("teste", "1.1.1.1")[0])

    def test_inteiros_fora_da_faixa_sao_ajustados(self):
        self.assertEqual(parametros.paginacao({"offset": "9" * 18}, "premiacoes")[1], parametros.OFFSET_MAXIMO)
        with self.assertRaises(ParametroInvalido):
            parametros.inteiro({"ano": "9" * 30}, "ano")
        self.assertEqual(parametros.inteiro({"ano": "99999"}, "ano", None, *parametros.ANOS), parametros.ANOS[1])

    def test_cache_limita_pelo_tamanho_e_descarta_o_menos_usado(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta) / "base.db"
            base.write_text("v1")
            cache = conexao.Cache(base)
            with mock.patch.object(conexao, "_MAX_LINHAS_CACHE", 10):
                cache.obter("a", lambda: [0] * 4)
                cache.obter("b", lambda: [0] * 4)
                cache.obter("a", lambda: self.fail("a estava no cache"))   # usar "a" o deixa por último na fila
                cache.obter("c", lambda: [0] * 4)                          # 12 linhas: sai "b", o menos usado
                cache.obter("a", lambda: self.fail("a deveria ter ficado"))
                self.assertEqual(cache.obter("b", lambda: "recalculado"), "recalculado")
                cache.obter("d", lambda: [0] * 80, leve=True)              # lista leve: 80 linhas pesam 10

    def test_cache_usa_a_versao_da_base_que_a_conexao_abriu(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta) / "base.db"
            base.write_text("v1")
            cache = conexao.Cache(base)
            versao_antiga = cache.versao()
            depois = time.time() + 5
            base.write_text("v2")
            os.utime(base, (depois, depois))   # a base foi trocada no meio da requisição
            self.assertEqual(cache.obter("k", lambda: "dado antigo", versao_antiga), "dado antigo")
            self.assertEqual(cache.obter("k", lambda: "dado novo"), "dado novo")   # não herdou o antigo

    def test_ioai_ignora_tabela_sem_as_colunas_esperadas(self):
        pagina = ("<table><tr><th>Name</th><th>Score</th></tr><tr><td>Team A</td><td>9</td></tr></table>"
                  "<table><tr><th>Name</th><th>Team</th><th>Award</th></tr>"
                  "<tr><td>Ana Lima</td><td>Brazil</td><td>Gold</td></tr></table>")
        self.assertEqual([r["nome"] for r in ioai.ler_resultados(pagina)], ["Ana Lima"])


class TestONEE(unittest.TestCase):
    """Leitura da relação oficial de medalhistas da ONEE e descoberta de novas edições."""

    @staticmethod
    def linhas_pdf_2025():
        """Formato de três categorias da lista oficial de 2025, com nomes pessoais anonimizados."""
        cabecalho = [
            (20, "ICONE"), (95, "CATEGORIA"), (230, "NOME DO ESTUDANTE"),
            (410, "ESCOLA DO ESTUDANTE"), (630, "PROFESSOR ASSOCIADO"),
            (860, "CIDADE"), (1020, "UF"),
        ]
        linhas = [
            [(20, "🥇"), (95, "OURO"), (230, "ALUNO EXEMPLO OURO"),
             (410, "ESCOLA EXEMPLO OURO"),
             (630, "PROFESSOR EXEMPLO OURO"), (860, "SANTANA"), (1020, "AMAPA")],
            [(20, "🥈"), (95, "PRATA"), (230, "ALUNO EXEMPLO PRATA"),
             (410, "ESCOLA EXEMPLO PRATA"), (630, "PROFESSOR EXEMPLO PRATA"),
             (860, "TERESINA"), (1020, "PIAUI")],
            [(20, "🥉"), (95, "BRONZE"), (230, "ALUNO EXEMPLO BRONZE"),
             (410, "ESCOLA EXEMPLO BRONZE"),
             (630, "PROFESSOR EXEMPLO BRONZE"), (860, "ITABAIANA"), (1020, "SERGIPE")],
        ]
        return [(0, cabecalho), *[(i * 10 + 10, linha) for i, linha in enumerate(linhas)]]

    def test_catalogo_usa_nome_completo_e_escala_nacional(self):
        olimp = CATALOGO["ONEE"]
        self.assertEqual(olimp.nome, "Olimpíada Nacional de Eficiência Energética")
        self.assertEqual(olimp.area, "Energia")
        self.assertEqual(olimp.escala, "REGIONAL")
        self.assertIsNone(olimp.tabela_impa)

    def test_le_trecho_real_do_pdf_oficial_com_as_tres_medalhas(self):
        posicionadas = self.linhas_pdf_2025()
        with mock.patch.object(onee, "linhas", return_value=posicionadas):
            resultado = onee.ler_pdf([object()], 2025)

        self.assertEqual(
            [(r["nome"], r["medalha"], r["municipio"], r["uf"]) for r in resultado],
            [
                ("ALUNO EXEMPLO OURO", "Ouro", "SANTANA", "AP"),
                ("ALUNO EXEMPLO PRATA", "Prata", "TERESINA", "PI"),
                ("ALUNO EXEMPLO BRONZE", "Bronze", "ITABAIANA", "SE"),
            ],
        )
        self.assertEqual(resultado[0]["escola"], "ESCOLA EXEMPLO OURO")
        self.assertEqual(onee._premio("MENÇÃO HONROSA"), "Menção Honrosa")

    def test_cabecalho_geometrico_aceita_rotulos_divididos_em_trechos(self):
        posicionadas = self.linhas_pdf_2025()
        posicionadas[0] = (0, [
            (20, "ICONE"), (95, "CATEGORIA"), (230, "NOME"), (260, "DO"),
            (285, "ESTUDANTE"), (410, "ESCOLA"), (450, "DO"), (480, "ESTUDANTE"),
            (630, "PROFESSOR"), (700, "ASSOCIADO"), (860, "CIDADE"), (1020, "UF"),
        ])
        with mock.patch.object(onee, "linhas", return_value=posicionadas):
            resultado = onee.ler_pdf([object()], 2025)
        self.assertEqual(
            [(r["nome"], r["medalha"], r["uf"]) for r in resultado],
            [
                ("ALUNO EXEMPLO OURO", "Ouro", "AP"),
                ("ALUNO EXEMPLO PRATA", "Prata", "PI"),
                ("ALUNO EXEMPLO BRONZE", "Bronze", "SE"),
            ],
        )

    def test_fallback_layout_le_pdf_quando_visitor_nao_separa_os_trechos(self):
        class PaginaLayout:
            def extract_text(self, extraction_mode=None):
                self.assertion_mode = extraction_mode
                colunas = [0, 6, 16, 37, 59, 82, 93]
                def linha(valores):
                    partes = [" "] * 125
                    for inicio, valor in zip(colunas, valores):
                        partes[inicio:inicio + len(valor)] = valor
                    return "".join(partes).rstrip()
                return "\n".join([
                    linha(["ICONE", "CATEGORIA", "NOME DO ESTUDANTE", "ESCOLA DO ESTUDANTE",
                           "PROFESSOR ASSOCIADO", "CIDADE", "UF"]),
                    linha(["", "OURO", "ALUNO OURO", "ESCOLA OURO", "PROF OURO", "FORTALEZA", "CE"]),
                    linha(["", "PRATA", "ALUNO PRATA", "ESCOLA PRATA", "PROF PRATA", "SOBRAL", "CE"]),
                    linha(["", "BRONZE", "ALUNO BRONZE", "ESCOLA BRONZE", "PROF BRONZE", "TIANGUA", "CE"]),
                ])

        pagina = PaginaLayout()
        with mock.patch.object(onee, "linhas", return_value=[]):
            resultado = onee.ler_pdf([pagina], 2025)
        self.assertEqual([r["medalha"] for r in resultado], ["Ouro", "Prata", "Bronze"])
        self.assertEqual(resultado[0]["nome"], "ALUNO OURO")
        self.assertEqual(resultado[0]["uf"], "CE")
        self.assertEqual(pagina.assertion_mode, "layout")

    def test_layout_alinha_colunas_quando_categoria_perde_o_espaco_da_coluna_icone(self):
        class PaginaSemRecuo:
            def extract_text(self, extraction_mode=None):
                if extraction_mode != "layout":
                    return ""
                def linha(posicoes, valores):
                    partes = [" "] * 110
                    for inicio, valor in zip(posicoes, valores):
                        partes[inicio:inicio + len(valor)] = valor
                    return "".join(partes).rstrip()

                return "\n".join([
                    linha(
                        [0, 6, 16, 37, 59, 82, 93],
                        ["ICONE", "CATEGORIA", "NOME DO ESTUDANTE", "ESCOLA DO ESTUDANTE",
                         "PROFESSOR ASSOCIADO", "CIDADE", "UF"],
                    ),
                    linha([0, 10, 31, 53, 76, 87],
                          ["OURO", "ALUNO OURO", "ESCOLA OURO", "PROF OURO", "FORTALEZA", "CE"]),
                    linha([0, 10, 31, 53, 76, 87],
                          ["PRATA", "ALUNO PRATA", "ESCOLA PRATA", "PROF PRATA", "SOBRAL", "CE"]),
                    linha([0, 10, 31, 53, 76, 87],
                          ["BRONZE", "ALUNO BRONZE", "ESCOLA BRONZE", "PROF BRONZE", "TIANGUA", "CE"]),
                ])

        with mock.patch.object(onee, "linhas", return_value=[]):
            resultado = onee.ler_pdf([PaginaSemRecuo()], 2025)

        self.assertEqual(
            [(r["nome"], r["escola"], r["municipio"], r["uf"], r["medalha"]) for r in resultado],
            [
                ("ALUNO OURO", "ESCOLA OURO", "FORTALEZA", "CE", "Ouro"),
                ("ALUNO PRATA", "ESCOLA PRATA", "SOBRAL", "CE", "Prata"),
                ("ALUNO BRONZE", "ESCOLA BRONZE", "TIANGUA", "CE", "Bronze"),
            ],
        )

    def test_recusa_pdf_sem_uma_das_categorias_principais(self):
        posicionadas = self.linhas_pdf_2025()[:-1]
        with mock.patch.object(onee, "linhas", return_value=posicionadas):
            with self.assertRaisesRegex(LookupError, "não contém todas as categorias"):
                onee.ler_pdf([object()], 2025)

    def test_fallback_tenta_texto_simples_quando_layout_falha_e_le_mencao(self):
        class PaginaTexto:
            def __init__(self):
                self.modos = []

            def extract_text(self, extraction_mode=None):
                self.modos.append(extraction_mode)
                if extraction_mode == "layout":
                    raise ValueError("modo layout indisponível nesta página")
                colunas = [0, 8, 24, 52, 83, 124, 148]

                def linha(valores):
                    partes = [" "] * 180
                    for inicio, valor in zip(colunas, valores):
                        partes[inicio:inicio + len(valor)] = valor
                    return "".join(partes).rstrip()

                return "\n".join([
                    linha(["ICONE", "CATEGORIA", "NOME DO ESTUDANTE", "ESCOLA DO ESTUDANTE",
                           "PROFESSOR ASSOCIADO", "CIDADE", "UF"]),
                    linha(["", "OURO", "ALUNO OURO", "ESCOLA OURO", "PROF OURO", "FORTALEZA", "CE"]),
                    linha(["", "PRATA", "ALUNO PRATA", "ESCOLA PRATA", "PROF PRATA", "SOBRAL", "CE"]),
                    linha(["", "BRONZE", "ALUNO BRONZE", "ESCOLA BRONZE", "PROF BRONZE", "TIANGUA", "CE"]),
                    linha(["⭐", "MENCAO HONROSA", "ALUNO MENCAO", "ESCOLA MENCAO",
                           "PROF MENCAO", "TIANGUA", "CE"]),
                ])

        pagina = PaginaTexto()
        with mock.patch.object(onee, "linhas", return_value=[]):
            resultado = onee.ler_pdf([pagina], 2025)

        self.assertEqual(pagina.modos, ["layout", None])
        self.assertEqual(
            [(r["nome"], r["medalha"], r["uf"]) for r in resultado],
            [
                ("ALUNO OURO", "Ouro", "CE"),
                ("ALUNO PRATA", "Prata", "CE"),
                ("ALUNO BRONZE", "Bronze", "CE"),
                ("ALUNO MENCAO", "Menção Honrosa", "CE"),
            ],
        )

    def test_descobre_nova_edicao_em_pdf_oficial_do_indice_de_midias(self):
        indice = [
            {
                "title": {"rendered": "ONEE 2027 - Medalhistas"},
                "slug": "onee-2027-medalhistas",
                "source_url": "https://onee.org.br/wp-content/uploads/2027/10/2027_ONEE_MEDALHISTAS.pdf",
            },
            {
                "title": {"rendered": "Professores premiados ONEE 2027"},
                "slug": "onee-2027-professores-premiados",
                "source_url": "https://onee.org.br/wp-content/uploads/2027/10/2027_ONEE_PROFESSORES.pdf",
            },
            {
                "title": {"rendered": "ONEE 2027 - Medalhistas"},
                "slug": "onee-2027-medalhistas",
                "source_url": "https://exemplo.org/2027_ONEE_MEDALHISTAS.pdf",
            },
        ]
        with mock.patch.object(onee, "baixar", return_value=__import__("json").dumps(indice)):
            resultado = onee.edicoes(log=lambda _: None)

        self.assertEqual(resultado[2025], onee.RESULTADOS[2025])
        self.assertEqual(
            resultado[2027],
            "https://onee.org.br/wp-content/uploads/2027/10/2027_ONEE_MEDALHISTAS.pdf",
        )
        self.assertNotIn(2026, resultado)

    def test_coletor_preserva_fonte_e_nao_inventa_nivel_ou_nota(self):
        registro = {
            "nome": "ALUNO DE TESTE",
            "escola": "ESCOLA DE TESTE",
            "municipio": "FORTALEZA",
            "uf": "CE",
            "premio": "OURO",
            "medalha": "Ouro",
        }
        with (
            mock.patch.object(onee, "edicoes", return_value={2025: onee.RESULTADOS[2025]}),
            mock.patch.object(onee, "baixar_bytes", return_value=b"%PDF-falso"),
            mock.patch.object(onee, "paginas", return_value=[object()]),
            mock.patch.object(onee, "ler_pdf", return_value=[registro]),
            mock.patch.object(onee, "registrar_periodo"),
        ):
            resultado = onee.coletar(log=lambda _: None)

        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["competicao"], "ONEE")
        self.assertEqual(resultado[0]["ano"], 2025)
        self.assertEqual(resultado[0]["uf"], "CE")
        self.assertIsNone(resultado[0]["nivel"])
        self.assertIsNone(resultado[0]["pontos"])
        self.assertEqual(resultado[0]["fonte"], onee.RESULTADOS[2025])


class TestDownload(unittest.TestCase):
    """Uma resposta 200 sem o conteúdo esperado (manutenção, erro) não pode ficar no cache."""

    def baixar_com(self, respostas, pasta, **kw):
        from medalhas.adaptadores.coletores import http

        class Resposta:
            def __init__(self, corpo):
                self.corpo = corpo

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return self.corpo
        fila = iter(respostas)
        with (mock.patch.object(http, "PASTA_CACHE", Path(pasta)),
              mock.patch.object(http, "PAUSA_ENTRE_DOWNLOADS", 0),
              mock.patch.object(http.urllib.request, "urlopen", lambda *a, **k: Resposta(next(fila)))):
            return http.baixar("https://exemplo.org/indice", **kw)

    def test_pagina_sem_o_conteudo_esperado_nao_entra_no_cache(self):
        from medalhas.adaptadores.coletores.http import RespostaInesperada
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaises(RespostaInesperada):
                self.baixar_com([b"<h1>Em manutencao</h1>"], pasta, esperado="premiados-")
            self.assertEqual(list(Path(pasta).iterdir()), [])
            boa = b'<a href="premiados-2024">2024</a>'
            self.assertIn("premiados-2024", self.baixar_com([boa], pasta, esperado="premiados-"))
            self.assertIn("premiados-2024", self.baixar_com([], pasta, esperado="premiados-"))   # veio do cache

    def test_renovar_troca_a_copia_guardada_so_por_uma_boa(self):
        from medalhas.adaptadores.coletores.http import RespostaInesperada
        with tempfile.TemporaryDirectory() as pasta:
            self.baixar_com([b"premiados-2025"], pasta, esperado="premiados-")
            with self.assertRaises(RespostaInesperada):
                self.baixar_com([b"Em manutencao"], pasta, esperado="premiados-", renovar=True)
            self.assertEqual(self.baixar_com([], pasta, esperado="premiados-"), "premiados-2025")   # a boa ficou
            nova = self.baixar_com([b"premiados-2026"], pasta, esperado="premiados-", renovar=True)
            self.assertEqual(nova, "premiados-2026")
            self.assertEqual(self.baixar_com([], pasta, esperado="premiados-"), "premiados-2026")

    def test_cache_antigo_de_pagina_ruim_e_baixado_de_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.baixar_com([b"<h1>Em manutencao</h1>"], pasta)   # sem conferência: fica guardada (como antes)
            boa = b'<a href="premiados-2024">2024</a>'
            self.assertIn("premiados-2024", self.baixar_com([boa], pasta, esperado="premiados-"))


if __name__ == "__main__":
    unittest.main()
