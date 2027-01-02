"""Testes offline do coletor de medalhas estaduais da OBMEP."""
import unittest
from unittest import mock

from medalhas.adaptadores.coletores import obmep_estadual
from medalhas.dominio import pontuacao


class TestObmepEstadual(unittest.TestCase):
    def test_coleta_relatorio_estadual_e_aplica_escala_regional(self):
        url = ("http://premiacao.obmep.org.br/20obmep/"
               "verRelatorioPremiadosEstadualPorNivel-CE.3.do.htm")
        pagina = """<h1>Premiação Estadual - 20ª OBMEP 2025</h1><table>
        <tr><th>Nível 3</th></tr>
        <tr><th>Posição</th><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th>
        <th>Medalha Estadual</th></tr>
        <tr><td>1</td><td>ANA LIMA</td><td>EE X</td><td>E</td><td>TIANGUÁ</td><td>CE</td><td>Ouro</td></tr>
        <tr><td>2</td><td>JOÃO SILVA</td><td>EE Y</td><td>M</td><td>SOBRAL</td><td>CE</td><td>Bronze</td></tr>
        </table>"""

        def baixar(endereco, esperado=None):
            return pagina if endereco == url else None

        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["20obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("CE",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("3",)),
            mock.patch.object(obmep_estadual, "baixar", side_effect=baixar),
        ):
            ps = obmep_estadual.coletar(log=lambda _: None)

        self.assertEqual([(p["nome"], p["medalha"], p["uf"], p["nivel"], p["competicao"]) for p in ps],
                         [("ANA LIMA", "Ouro", "CE", "3", "OBMEP-E"),
                          ("JOÃO SILVA", "Bronze", "CE", "3", "OBMEP-E")])
        self.assertEqual([pontuacao.pontuar(p["competicao"], p["medalha"], p["nivel"])["p_site"] for p in ps],
                         [80, 24])
        self.assertEqual([pontuacao.pontuar(p["competicao"], p["medalha"], p["nivel"])["p_impa"] for p in ps],
                         [0, 0])
        self.assertEqual([pontuacao.pontuar(p["competicao"], p["medalha"], p["nivel"])["p_impa3"] for p in ps],
                         [0, 0])

    def test_categoria_seletiva_e_privada_classifica_rede_pelo_tipo_da_escola(self):
        url = ("http://premiacao.obmep.org.br/20obmep/"
               "verRelatorioPremiadosEstadualPorNivel-CE.1.privada.do.htm")
        pagina = """<h1>Premiação Estadual - 20ª OBMEP 2025</h1><table>
        <tr><th>Nível 1</th></tr>
        <tr><th>Posição</th><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th>
        <th>Medalha Estadual</th></tr>
        <tr><td>1</td><td>ALUNO FEDERAL</td><td>COLÉGIO MILITAR</td><td>F</td><td>FORTALEZA</td><td>CE</td><td>Ouro</td></tr>
        <tr><td>2</td><td>ALUNO PRIVADO</td><td>COLÉGIO PARTICULAR</td><td>P</td><td>FORTALEZA</td><td>CE</td><td>Prata</td></tr>
        </table>"""

        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["20obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("CE",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".privada.do.htm", "Privada"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("1",)),
            mock.patch.object(obmep_estadual, "baixar", return_value=pagina),
        ):
            ps = obmep_estadual.coletar(log=lambda _: None)

        self.assertEqual([(p["nome"], p["rede"], p["esfera"]) for p in ps],
                         [("ALUNO FEDERAL", "Pública", "Federal"),
                          ("ALUNO PRIVADO", "Privada", "Privada")])

    def test_caminho_historico_regional_nas_edicoes_2023_e_2024(self):
        pagina = """<h1>Premiação Regional - OBMEP 2024</h1><table>
        <tr><th>Nível 2</th></tr>
        <tr><th>Posição</th><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th>
        <th>Medalha Estadual</th></tr>
        <tr><td>1</td><td>BEATRIZ LIMA</td><td>EE Z</td><td>M</td><td>FORTALEZA</td><td>CE</td><td>Prata</td></tr>
        </table>"""
        casos = (("18obmep", 2023, "SP", "SÃO PAULO", "Medalha Regional"),
                 ("19obmep", 2024, "CE", "FORTALEZA", "Medalha Estadual"))
        for pasta, ano, uf, municipio, coluna in casos:
            pagina_do_ano = (pagina.replace("2024", str(ano)).replace("FORTALEZA", municipio)
                             .replace(">CE<", f">{uf}<").replace("Medalha Estadual", coluna))
            url = (f"http://premiacao.obmep.org.br/{pasta}/"
                   f"verRelatorioPremiadosRegionalPorNivel-{uf}.2.do.htm")

            def baixar(endereco, esperado=None, alvo=url, conteudo=pagina_do_ano):
                return conteudo if endereco == alvo else None

            with (
                self.subTest(pasta=pasta),
                mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=[pasta]),
                mock.patch.object(obmep_estadual, "UFS", (uf,)),
                mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
                mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("2",)),
                mock.patch.object(obmep_estadual, "baixar", side_effect=baixar),
            ):
                ps = obmep_estadual.coletar(log=lambda _: None)

            self.assertEqual([(p["ano"], p["nivel"], p["medalha"], p["uf"]) for p in ps],
                             [(ano, "2", "Prata", uf)])

    def test_placeholder_sem_medalha_e_ignorado_sem_aceitar_outros_valores_invalidos(self):
        url = ("http://premiacao.obmep.org.br/19obmep/"
               "verRelatorioPremiadosRegionalPorNivel-PI.2.do.htm")
        pagina = """<h1>Premiação Regional - 19ª OBMEP 2024</h1><table>
        <tr><th>Nível 2</th></tr>
        <tr><th>Posição</th><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th>
        <th>Medalha Regional</th></tr>
        <tr><td>1</td><td>ALUNO SEM MEDALHA</td><td>EE A</td><td>E</td><td>TERESINA</td><td>PI</td><td>---</td></tr>
        <tr><td>2</td><td>ALUNA PREMIADA</td><td>EE B</td><td>E</td><td>TERESINA</td><td>PI</td><td>Prata</td></tr>
        </table>"""
        mensagens = []
        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["19obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("PI",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("2",)),
            mock.patch.object(obmep_estadual, "baixar", return_value=pagina),
        ):
            ps = obmep_estadual.coletar(log=mensagens.append)

        self.assertEqual([(p["nome"], p["medalha"]) for p in ps], [("ALUNA PREMIADA", "Prata")])
        self.assertTrue(any("linha sem medalha ignorada" in mensagem for mensagem in mensagens))

        pagina_invalida = pagina.replace(">---</td>", ">Diamante</td>")
        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["19obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("PI",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("2",)),
            mock.patch.object(obmep_estadual, "baixar", return_value=pagina_invalida),
        ):
            with self.assertRaisesRegex(ValueError, "medalha estadual desconhecida: 'Diamante'"):
                obmep_estadual.coletar(log=lambda _: None)

    def test_relatorio_ausente_interrompe_a_coleta_para_evitar_base_parcial(self):
        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["20obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("CE",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("1",)),
            mock.patch.object(obmep_estadual, "baixar", return_value=None),
        ):
            with self.assertRaisesRegex(LookupError, "relatório estadual ausente"):
                obmep_estadual.coletar(log=lambda _: None)

    def test_coleta_relatorio_estadual_2026_com_nivel_em_titulo_e_nome_em_th(self):
        url = ("http://premiacao.obmep.org.br/21obmep/"
               "verRelatorioPremiadosEstadualPorNivel-CE.1.do.htm")
        pagina = """<h1>Premiação Estadual - 21ª OBMEP 2026</h1>
        <h2>Nível 1</h2><table>
        <tr><th>Nome</th><th>Escola</th><th>Tipo</th><th>Município</th><th>UF</th><th>Medalha Estadual</th></tr>
        <tr><th>ALUNO TESTE</th><td>ESCOLA X</td><td>E</td><td>FORTALEZA</td><td>CE</td><td>Ouro</td></tr>
        </table>"""
        with (
            mock.patch.object(obmep_estadual.obmep, "pastas_das_edicoes", return_value=["21obmep"]),
            mock.patch.object(obmep_estadual, "UFS", ("CE",)),
            mock.patch.object(obmep_estadual.obmep, "REDES", ((".do.htm", "Pública"),)),
            mock.patch.object(obmep_estadual.obmep, "NIVEIS", ("1",)),
            mock.patch.object(obmep_estadual, "baixar", return_value=pagina),
        ):
            ps = obmep_estadual.coletar(log=lambda _: None)
        self.assertEqual([(p["ano"], p["nome"], p["nivel"], p["medalha"]) for p in ps],
                         [(2026, "ALUNO TESTE", "1", "Ouro")])


if __name__ == "__main__":
    unittest.main()
