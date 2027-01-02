"""Regressão: novas edições estaduais devem ser reconhecidas sem editar uma lista de anos."""
import unittest

from medalhas.adaptadores.coletores.obmep_estadual import prefixo_da_edicao


class TestEdicoesFuturasObmepEstadual(unittest.TestCase):
    def test_edicoes_antigas_nao_sao_coletadas(self):
        self.assertIsNone(prefixo_da_edicao(2022))

    def test_edicoes_2023_e_2024_usam_relatorio_regional(self):
        self.assertEqual(prefixo_da_edicao(2023), "Regional")
        self.assertEqual(prefixo_da_edicao(2024), "Regional")

    def test_edicao_2025_e_proximas_usam_relatorio_estadual(self):
        for ano in (2025, 2026, 2027, 2030):
            with self.subTest(ano=ano):
                self.assertEqual(prefixo_da_edicao(ano), "Estadual")


if __name__ == "__main__":
    unittest.main()
