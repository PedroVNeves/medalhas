"""Testes do coletor OMIFCE com pequenos trechos das listas oficiais."""
import unittest
from unittest import mock

from medalhas.adaptadores.coletores import omifce


class TestLeituraOMIFCE(unittest.TestCase):
    def test_nivel_e_colunas_da_lista_de_2021(self):
        linhas = [
            [(10, "PARTICIPANTE"), (180, "PREMIAÇÃO"), (290, "ESCOLA"), (470, "CIDADE")],
            [(10, "ANTONIO MARCELO DE MENEZES SILVA"), (180, "MEDALHA DE PRATA"),
             (290, "EEEP PROFESSOR SEBASTIAO VASCONCELOS SOBRINHO"), (470, "TIANGUÁ")],
        ]
        pagina = [(i * 10, linha) for i, linha in enumerate(linhas)]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: pagina):
            resultado = omifce.ler_pdf([object()], 2021)
        self.assertEqual(resultado, [{
            "nome": "ANTONIO MARCELO DE MENEZES SILVA",
            "escola": "EEEP PROFESSOR SEBASTIAO VASCONCELOS SOBRINHO",
            "municipio": "TIANGUÁ", "nivel": None, "premio": "Prata",
        }])

    def test_lista_de_2021_acumula_escola_quebrada_em_varias_linhas(self):
        linhas = [
            [(10, "PARTICIPANTE"), (180, "PREMIAÇÃO"), (290, "ESCOLA"), (470, "CIDADE")],
            [(10, "PEDRO LUCAS TEIXEIRA MEDEIROS"), (180, "MEDALHA DE OURO"),
             (290, "COLÉGIO DA POLÍCIA MILITAR DO")],
            [(290, "CEARÁ CORONEL HERVANO MACEDO")],
            [(290, "JUNIOR"), (470, "JUAZEIRO DO NORTE")],
            [(10, "LEONARDO BARBOSA DE SOUZA"), (180, "MEDALHA DE OURO"),
             (290, "IFCE - CAMPUS QUIXADÁ"), (470, "QUIXADÁ")],
        ]
        posicionadas = [(i * 10, linha) for i, linha in enumerate(linhas)]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: posicionadas):
            resultado = omifce.ler_pdf([object()], 2021)
        self.assertEqual(len(resultado), 2)
        self.assertEqual(resultado[0]["escola"],
                         "COLÉGIO DA POLÍCIA MILITAR DO CEARÁ CORONEL HERVANO MACEDO JUNIOR")
        self.assertEqual(resultado[0]["municipio"], "JUAZEIRO DO NORTE")
        self.assertEqual(resultado[1]["nome"], "LEONARDO BARBOSA DE SOUZA")

    def test_lista_de_2022_sem_escola_ou_municipio_e_nivel_romano(self):
        linhas = [
            [(10, "ESTUDANTES DO NÍVEL I")],
            [(10, "NOME"), (180, "PREMIAÇÃO"), (300, "SITUAÇÃO")],
            [(10, "ANA GABRIELE DA SILVA BRITO"), (180, "Ouro"), (300, "Aguardando documentação")],
        ]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: [(i * 10, linha) for i, linha in enumerate(linhas)]):
            resultado = omifce.ler_pdf([object()], 2022)
        self.assertEqual(resultado[0]["nome"], "ANA GABRIELE DA SILVA BRITO")
        self.assertEqual(resultado[0]["nivel"], "1")
        self.assertEqual(resultado[0]["premio"], "Ouro")
        self.assertIsNone(resultado[0]["escola"])
        self.assertIsNone(resultado[0]["municipio"])

    def test_lista_de_2023_com_municipio_e_mencao_honrosa(self):
        linhas = [
            [(10, "NÍVEL II")],
            [(10, "Nome"), (200, "Município da Escola"), (400, "Classificação")],
            [(10, "ANA GABRIELY ARAÚJO SILVA"), (200, "Reriutaba"), (400, "Menção Honrosa")],
        ]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: [(i * 10, linha) for i, linha in enumerate(linhas)]):
            resultado = omifce.ler_pdf([object()], 2023)
        self.assertEqual(resultado[0]["nivel"], "2")
        self.assertEqual(resultado[0]["municipio"], "Reriutaba")
        self.assertEqual(resultado[0]["premio"], "Menção Honrosa")

    def test_lista_recente_com_coluna_extra_nao_confunde_declaracao_com_premio(self):
        linhas = [
            [(10, "ESTUDANTES PREMIADOS NA OMIFCE 2026 - NÍVEL II")],
            [(10, "Nome"), (180, "Escola"), (340, "Município"), (470, "Premiação"),
             (580, "Precisa apresentar a declaração?")],
            [(10, "FRANCISCO MADSON MOREIRA PORTELA"), (180, "DEPUTADO JOSE PARENTE PRADO E E F"),
             (340, "Forquilha - CE"), (470, "Ouro"), (580, "Sim")],
        ]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: [(i * 10, linha) for i, linha in enumerate(linhas)]):
            resultado = omifce.ler_pdf([object()], 2026)
        self.assertEqual(resultado[0]["nivel"], "2")
        self.assertEqual(resultado[0]["escola"], "DEPUTADO JOSE PARENTE PRADO E E F")
        self.assertEqual(resultado[0]["municipio"], "Forquilha - CE")
        self.assertEqual(resultado[0]["premio"], "Ouro")

    def test_descobre_apenas_resultado_definitivo_de_edicao_futura(self):
        pagina = (
            '<a href="/documents/primeira-fase.pdf">Resultado Final - 1ª Fase</a>'
            '<a href="/documents/final.pdf">OMIFCE 2027 - Resultado Definitivo - 2ª Fase</a>'
        )
        with mock.patch.object(omifce, "baixar", return_value=pagina):
            self.assertEqual(omifce._resultado_futuro(2027), "https://portal.ifce.edu.br/documents/final.pdf")

    def test_nao_descobre_edicao_futura_sem_lista_final(self):
        pagina = '<a href="/documents/classificados.pdf">Resultado Final - 1ª Fase</a>'
        with mock.patch.object(omifce, "baixar", return_value=pagina):
            self.assertIsNone(omifce._resultado_futuro(2027))

    def test_ignora_nome_da_signataria_no_fim_do_pdf_2021(self):
        linhas = [
            [(10, "PARTICIPANTE"), (180, "PREMIAÇÃO"), (290, "ESCOLA"), (470, "CIDADE")],
            [(10, "NATHAN NUNES RIBEIRO"), (180, "MEDALHA DE BRONZE"),
             (290, "EEPTI DR JOSE ALVES DA SILVEIRA"), (470, "QUIXERAMOBIM")],
            [(10, "JOÉLIA MARQUES DE CARVALHO")],
            [(10, "DOCUMENTO ASSINADO ELETRONICAMENTE")],
        ]
        posicionadas = [(i * 10, linha) for i, linha in enumerate(linhas)]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: posicionadas):
            resultado = omifce.ler_pdf([object()], 2021)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["nome"], "NATHAN NUNES RIBEIRO")
        self.assertEqual(resultado[0]["premio"], "Bronze")

    def test_ignora_nome_do_signatario_no_fim_do_pdf_2022(self):
        linhas = [
            [(10, "ESTUDANTES DO NÍVEL II")],
            [(10, "NOME"), (180, "PREMIAÇÃO"), (300, "SITUAÇÃO")],
            [(10, "ANA GABRIELE DA SILVA BRITO"), (180, "Ouro"), (300, "Documentação entregue")],
            [(10, "RENIVALDO SODRE DE SENA")],
            [(10, "DOCUMENTO ASSINADO ELETRONICAMENTE")],
        ]
        posicionadas = [(i * 10, linha) for i, linha in enumerate(linhas)]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: posicionadas):
            resultado = omifce.ler_pdf([object()], 2022)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["nome"], "ANA GABRIELE DA SILVA BRITO")
        self.assertEqual(resultado[0]["premio"], "Ouro")

    def test_ignora_nome_do_signatario_no_fim_do_pdf_2023(self):
        linhas = [
            [(10, "NÍVEL II")],
            [(10, "Nome"), (200, "Município da Escola"), (400, "Classificação")],
            [(10, "ANA GABRIELY ARAÚJO SILVA"), (200, "Reriutaba"), (400, "Menção Honrosa")],
            [(10, "FERNANDO DO CARMO BATISTA")],
            [(10, "DOCUMENTO ASSINADO ELETRONICAMENTE")],
        ]
        posicionadas = [(i * 10, linha) for i, linha in enumerate(linhas)]
        with mock.patch.object(omifce, "linhas", side_effect=lambda _: posicionadas):
            resultado = omifce.ler_pdf([object()], 2023)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["nome"], "ANA GABRIELY ARAÚJO SILVA")
        self.assertEqual(resultado[0]["premio"], "Menção Honrosa")

    def test_falha_em_pdf_sem_resultados_reconheciveis(self):
        with mock.patch.object(omifce, "linhas", return_value=[(0, [(10, "Documento sem tabela")])]):
            with self.assertRaisesRegex(LookupError, "nenhum premiado"):
                omifce.ler_pdf([object()], 2026)


    def test_coletor_nao_inventa_rede_ou_esfera_ausentes_na_fonte(self):
        registro = {
            "nome": "ALUNO DE TESTE",
            "escola": "ESCOLA DE TESTE",
            "municipio": "Forquilha - CE",
            "nivel": "2",
            "premio": "Ouro",
        }
        with (
            mock.patch.object(omifce, "edicoes", return_value={2026: "https://ifce.example/resultado.pdf"}),
            mock.patch.object(omifce, "baixar_bytes", return_value=b"pdf"),
            mock.patch.object(omifce, "paginas", return_value=[object()]),
            mock.patch.object(omifce, "ler_pdf", return_value=[registro]),
            mock.patch.object(omifce, "registrar_periodo"),
        ):
            resultado = omifce.coletar(log=lambda _: None)

        self.assertEqual(len(resultado), 1)
        self.assertIsNone(resultado[0]["rede"])
        self.assertIsNone(resultado[0]["esfera"])
        self.assertEqual(resultado[0]["municipio"], "Forquilha")
        self.assertEqual(resultado[0]["uf"], "CE")
        self.assertEqual(resultado[0]["fonte"], "https://ifce.example/resultado.pdf")


if __name__ == "__main__":
    unittest.main()
