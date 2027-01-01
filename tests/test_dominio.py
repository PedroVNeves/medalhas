"""Regras de negócio: pontuação, escolas, identidade de alunos, ranking e gamificação."""
import unittest
from unittest import mock

from medalhas.dominio import (
    enderecos,
    escolas,
    gamificacao,
    identidade,
    municipios,
    pontuacao,
    ranking,
    sexo,
)
from medalhas.dominio.premiacao import MENCAO
from medalhas.dominio.texto import (
    capitalizar_nome,
    consertar_codificacao,
    limpar_escola,
    limpar_nome,
    normalizar,
)


def premiacao(nome, uf, competicao="OBMEP", ano=2020, medalha="Ouro", nivel="3") -> dict:
    return {"competicao": competicao, "ano": ano, "nivel": nivel, "nome": nome, "escola": None, "rede": None,
            "esfera": None, "municipio": None, "uf": uf, "premio": medalha, "medalha": medalha, "pontos": None,
            "fonte": "https://exemplo"}


class TestTexto(unittest.TestCase):
    def test_normalizar(self):
        self.assertEqual(normalizar("  São  Paulo-SP "), "SAO PAULO SP")
        self.assertEqual(normalizar(None), "")

    def test_consertar_codificacao(self):
        self.assertEqual(consertar_codificacao("UBERLÃ‚NDIA"), "UBERLÂNDIA")
        self.assertEqual(consertar_codificacao("VIÃ‡OSA"), "VIÇOSA")
        self.assertEqual(consertar_codificacao("CARLOS DE OLIVEIRA JÃšNIOR"), "CARLOS DE OLIVEIRA JÚNIOR")
        self.assertEqual(consertar_codificacao("SÃO JOÃO"), "SÃO JOÃO")   # Ã de verdade fica
        self.assertEqual(consertar_codificacao("Conceição"), "Conceição")
        self.assertIsNone(consertar_codificacao(None))

    def test_municipio_atual(self):
        self.assertEqual(municipios.municipio_atual("EMBU", "SP"), "Embu das Artes")
        self.assertEqual(municipios.municipio_atual("S. J. dos Campos", "SP"), "São José dos Campos")
        self.assertEqual(municipios.municipio_atual("Jundia í", "SP"), "Jundiaí")
        self.assertEqual(municipios.municipio_atual("Taguatinga", "DF"), "Brasília")
        self.assertEqual(municipios.municipio_atual("Embu", "PR"), "Embu")      # a troca vale só no estado dela
        self.assertEqual(municipios.municipio_atual("Natal", "RN"), "Natal")
        self.assertEqual(municipios.municipio_atual("Santa Rita de Sapucaí", "MG"), "Santa Rita do Sapucaí")
        self.assertIsNone(municipios.municipio_atual(None, "SP"))
        self.assertEqual(municipios.municipio_atual("Embu", None), "Embu")

    def test_tabela_de_municipios_sem_troca_que_nao_muda_nada(self):
        for (antigo, uf), atual in municipios.NOMES_ATUAIS.items():
            self.assertEqual(antigo, normalizar(antigo), antigo)   # a chave é o nome normalizado
            self.assertNotEqual(normalizar(atual), antigo, antigo)
            self.assertNotEqual(uf, "DF")

    def test_capitalizar_nome(self):
        self.assertEqual(capitalizar_nome("JOÃO DA SILVA"), "João da Silva")


class TestPontuacao(unittest.TestCase):
    def test_impa_todos_os_niveis(self):
        self.assertEqual(pontuacao.pontos_impa("OBMEP", "Ouro"), 18)
        self.assertEqual(pontuacao.pontos_impa("OBI", "Prata"), 3)
        self.assertEqual(pontuacao.pontos_impa("OBM", "Menção Honrosa"), 0)
        self.assertEqual(pontuacao.pontos_impa("IMO", "Ouro"), 0)   # fora do edital

    def test_impa_oficial_so_niveis_do_edital(self):
        self.assertEqual(pontuacao.pontos_impa_oficial("OBMEP", "Ouro", "3"), 18)
        self.assertEqual(pontuacao.pontos_impa_oficial("OBMEP", "Ouro", "2"), 0)
        self.assertEqual(pontuacao.pontos_impa_oficial("OBI", "Bronze", "Programação Nível 2"), 1)
        self.assertEqual(pontuacao.pontos_impa_oficial("OBI", "Bronze", "Iniciação Nível 1"), 0)

    def test_nossa_versao(self):
        self.assertEqual(pontuacao.pontos_site("OBM", "Ouro"), 2 * pontuacao.pontos_site("OBMEP", "Ouro"))
        self.assertEqual(pontuacao.pontos_site("OBM", "1º Prêmio"), pontuacao.pontos_site("OBM", "Bronze"))
        self.assertEqual(pontuacao.pontos_site("OIM", "Participação"), 0)
        self.assertEqual(pontuacao.pontos_site("DESCONHECIDA", "Ouro"), 0)

    def test_metodo_desconhecido_usa_o_padrao(self):
        self.assertEqual(pontuacao.resolver_metodo("xyz"), ("impa", "p_impa"))
        self.assertEqual(pontuacao.resolver_metodo("site"), ("site", "p_site"))

    def test_impa3_restringe_niveis(self):
        aceitos = pontuacao.niveis_impa()
        self.assertEqual(pontuacao.restringir_niveis("impa3", None), aceitos)
        self.assertEqual(pontuacao.restringir_niveis("impa3", "1,2"), aceitos)
        self.assertEqual(pontuacao.restringir_niveis("impa3", "3"), "3")
        self.assertEqual(pontuacao.restringir_niveis("impa", "1"), "1")


class TestEscolas(unittest.TestCase):
    def test_sigla_e_nome_completo_tem_a_mesma_chave(self):
        _, curta = escolas.indexar_escola("IFAL Campus Maceió", "Maceió", "AL")
        nome_completo = "Instituto Federal de Educação, Ciência e Tecnologia de Alagoas - Campus Maceió"
        _, longa = escolas.indexar_escola(nome_completo, "MACEIO", "AL")
        self.assertEqual(curta, longa)

    def test_mesma_escola_em_cidades_diferentes_tem_chaves_diferentes(self):
        self.assertNotEqual(escolas.indexar_escola("EE Joao", "Santos", "SP")[1],
                            escolas.indexar_escola("EE Joao", "Campinas", "SP")[1])

    def test_letras_soltas_viram_sigla(self):
        termos, _ = escolas.indexar_escola("E E E F Abel", "X", "PB")
        self.assertIn(" EEEF ", termos)
        self.assertIn(" ESCOLA ", termos)

    def test_escola_renomeada_usa_a_chave_do_nome_atual(self):
        termos, antiga = escolas.indexar_escola("CEFET DO ESPIRITO SANTO", "VITORIA", "ES")
        _, atual = escolas.indexar_escola("Ifes - Campus Vitória", "Vitória", "ES")
        self.assertEqual(antiga, atual)
        self.assertIn(" INSTITUTO ", termos)   # quem busca "instituto federal" também acha o tempo de CEFET
        # o CEFET de outra cidade continua separado
        self.assertNotEqual(escolas.indexar_escola("CEFETES CARIACICA", "CARIACICA", "ES")[1], atual)

    def test_escola_sem_cidade_adota_a_unica_cidade_do_mesmo_nome_no_estado(self):
        ps = [{"escola": "LICEU JARDIM", "municipio": "Santo André", "uf": "SP"},
              {"escola": "COLEGIO ETAPA", "municipio": "São Paulo", "uf": "SP"},
              {"escola": "COLEGIO ETAPA", "municipio": "Valinhos", "uf": "SP"},
              {"escola": "Liceu Jardim", "municipio": None, "uf": "SP"},     # OBQ: só nome e estado
              {"escola": "ETAPA COLÉGIO", "municipio": None, "uf": "SP"},    # duas cidades possíveis
              {"escola": "LICEU JARDIM", "municipio": None, "uf": "RJ"}]     # outro estado
        self.assertEqual(escolas.completar_municipios(ps), 1)
        self.assertEqual([p["municipio"] for p in ps[3:]], ["Santo André", None, None])

    def test_escola_sem_uf_nao_tem_chave(self):
        termos, chave = escolas.indexar_escola("Colégio Kennedy", None, None)
        self.assertEqual(chave, "")
        self.assertIn(" KENNEDY ", termos)   # o nome continua pesquisável

    def test_busca_expande_sigla(self):
        self.assertEqual(escolas.palavras_da_busca("etec de sp"),
                         [("ETEC", ["ESCOLA", "TECNICA", "ESTADUAL"]), ("SP", ["SP"])])


class TestIdentidade(unittest.TestCase):
    def test_mencao_da_obmep_nao_muda_quem_e_quem(self):
        def mencao(nome, uf, ano, nivel="1", municipio=None):
            p = premiacao(nome, uf, ano=ano, medalha="Menção Honrosa", nivel=nivel)
            p["municipio"] = municipio
            return p
        ouro = premiacao("Ana Clara Raro Nome", "AL", ano=2015, nivel="2")
        imo = {**premiacao("Ana Clara Raro Nome", None, "IMO", 2018), "uf": None}
        cabe = mencao("Ana Clara Raro Nome", "AL", 2014)                 # antes do ouro, nível menor: a mesma
        outro_estado = mencao("Ana Clara Raro Nome", "SP", 2016)         # nome raro em outro estado: não une
        regride = [mencao("Ana Clara Raro Nome", "AL", ano, "1", "Arapiraca") for ano in (2016, 2017, 2018)]
        ps = [ouro, imo, cabe, outro_estado, *regride]
        identidade.completar_identidades(ps)
        self.assertEqual(identidade.atribuir_alunos(ps), 0)              # nenhuma união entre estados
        self.assertEqual(imo["uf"], "AL")                                # a menção de SP não atrapalhou
        self.assertEqual({ouro["aluno_id"], imo["aluno_id"], cabe["aluno_id"]}, {"ANA CLARA RARO NOME|AL"})
        self.assertEqual(outro_estado["aluno_id"], "ANA CLARA RARO NOME|SP")
        # três menções de nível 1 depois do ouro de nível 2 são de outra pessoa, e o medalhista fica com o endereço
        self.assertEqual({r["aluno_id"] for r in regride}, {"ANA CLARA RARO NOME|AL|ARAPIRACA"})

    def test_mencao_entre_dois_homonimos_so_entra_pela_escola(self):
        a = {**premiacao("Joao Silva", "PE", ano=2015, nivel="1"), "municipio": "Recife", "escola": "EE Alfa"}
        b = {**premiacao("Joao Silva", "PE", ano=2015, nivel="1"), "municipio": "Caruaru", "escola": "EE Beta"}
        mencao = {**premiacao("Joao Silva", "PE", ano=2016, medalha="Menção Honrosa", nivel="2"),
                  "municipio": "Caruaru", "escola": "EE Beta"}
        duvida = {**premiacao("Joao Silva", "PE", ano=2017, medalha="Menção Honrosa", nivel="3"), "escola": "EE Gama"}
        ps = [a, b, mencao, duvida]
        identidade.atribuir_alunos(ps)
        self.assertNotEqual(a["aluno_id"], b["aluno_id"])
        self.assertEqual(mencao["aluno_id"], b["aluno_id"])
        self.assertNotIn(duvida["aluno_id"], {a["aluno_id"], b["aluno_id"]})   # na dúvida, não entra em ninguém

    def test_nome_raro_em_duas_ufs_e_a_mesma_pessoa(self):
        ps = [premiacao("Zebedeu Quintanilha", "PI", ano=2015), premiacao("Zebedeu Quintanilha", "CE", ano=2017)]
        ps += [premiacao(f"Pessoa {i} Silva", "SP") for i in range(50)]   # base para estimar a raridade
        self.assertEqual(identidade.atribuir_alunos(ps), 1)
        self.assertEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])
        self.assertEqual(ps[0]["aluno_id"], "ZEBEDEU QUINTANILHA|CE")   # UF do registro mais recente

    def test_mesma_edicao_em_duas_ufs_sao_homonimos(self):
        ps = [premiacao("Zebedeu Quintanilha", "PI"), premiacao("Zebedeu Quintanilha", "CE")]
        identidade.atribuir_alunos(ps)
        self.assertNotEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])

    def test_sem_uf_herda_a_uf_conhecida(self):
        ps = [premiacao("Zebedeu Quintanilha", "PI"), premiacao("Zebedeu Quintanilha", None, competicao="IMO")]
        self.assertEqual(identidade.completar_identidades(ps), (1, 0))
        self.assertEqual(ps[1]["uf"], "PI")

    def test_nome_abreviado_e_completado(self):
        ps = [premiacao("Enzo Holanda Sampaio", "CE", competicao="OBM"), premiacao("Enzo Holanda", None, "IMO")]
        self.assertEqual(identidade.completar_identidades(ps), (0, 1))
        self.assertEqual(ps[1]["nome"], "Enzo Holanda Sampaio")
        self.assertEqual(ps[1]["nome_abreviado"], "Enzo Holanda")   # para o endereço antigo
        self.assertNotIn("nome_abreviado", ps[0])

    def test_nome_abreviado_na_informatica_internacional_busca_na_obi(self):
        ps = [premiacao("Talita Ribeiro de Rezende", "SP", competicao="OBI"), premiacao("Talita Rezende", None, "EGOI"),
              premiacao("Talita Ribeiro de Rezende", "SP"), premiacao("Ana Rezende", None, "IMO")]
        self.assertEqual(identidade.completar_identidades(ps), (0, 1))
        self.assertEqual(ps[1]["nome"], "Talita Ribeiro de Rezende")
        self.assertEqual(ps[3]["nome"], "Ana Rezende")   # matemática não procura na OBI

    def test_sem_uf_em_regional_so_vai_para_nome_raro(self):
        comuns = ([premiacao(f"Maria Silva {i}", "SP") for i in range(40)]
                  + [premiacao(f"Ana Silva {i}", "RJ") for i in range(40)])
        ps = comuns + [premiacao("Maria Silva", "MG"), premiacao("Maria Silva", None, "OITM"),
                       premiacao("Zebedeu Quintanilha", "PI"), premiacao("Zebedeu Quintanilha", None, "OITM")]
        identidade.completar_identidades(ps)
        self.assertIsNone(ps[-3]["uf"])     # nome comum: pode ser outra Maria Silva
        self.assertEqual(ps[-1]["uf"], "PI")   # nome raro: é a mesma pessoa

    def test_sem_uf_vai_para_quem_foi_premiado_na_mesma_escola(self):
        comuns = [premiacao(f"Lucas Oliveira {i}", "SP") for i in range(60)]
        mg = premiacao("Lucas Gabriel de Oliveira", "MG")
        mg["escola"] = "EE MAJ LAGE"
        sem_uf = premiacao("Lucas Gabriel de Oliveira", None, "OITM", 2020)
        sem_uf["escola"] = "Escola Estadual Major Lage"
        outra = premiacao("Lucas Gabriel de Oliveira", None, "OITM", 2021)
        outra["escola"] = "Colégio Kennedy"
        identidade.completar_identidades(comuns + [mg, sem_uf, outra])
        self.assertEqual(sem_uf["uf"], "MG")   # nome comum, mas mesma escola
        self.assertIsNone(outra["uf"])         # nome comum e outra escola: pode ser outra pessoa

    def test_mesma_escola_aceita_abreviacao(self):
        self.assertTrue(identidade.mesma_escola("Escola Estadual Major Lage", "EE MAJ LAGE"))
        self.assertFalse(identidade.mesma_escola("Escola Estadual Major Lage", "EE Mestre Zeca Amancio"))
        self.assertFalse(identidade.mesma_escola("Escola Estadual", "EE Joao Pinto"))   # só palavras genéricas

    def test_grafia_corrigida_a_mao_une_os_perfis(self):
        ps = [premiacao("ISAIAS GOUVEIA GONCALVES", "DF", ano=2018),
              premiacao("Isaias Gouveia Gonçalves", "DF", "OBM", 2019),
              premiacao("Isaías Gouvêa Gonçalves", "PR", "OBM", 2020), premiacao("ISAIAS GOUVEIA GONCALVES", "SP")]
        self.assertEqual(identidade.corrigir_grafias(ps), 2)   # só a grafia errada de DF; a de SP é outra pessoa
        self.assertEqual(ps[0]["nome"], "Isaías Gouvêa Gonçalves")
        ps += [premiacao(f"Pessoa {i} Silva", "SP") for i in range(50)]
        identidade.atribuir_alunos(ps)
        self.assertEqual({p["aluno_id"] for p in ps[:3]}, {"ISAIAS GOUVEA GONCALVES|PR"})

    def test_grafia_corrigida_numa_edicao_so_muda_aquela_premiacao(self):
        # nome comum: a correção vale só para a olimpíada e o ano dela
        ps = [premiacao("João Ferreira", None, "IMC", 2026), premiacao("João Ferreira", None, "IMC", 2025),
              premiacao("João Ferreira", None, "IMO", 2026)]
        self.assertEqual(identidade.corrigir_grafias(ps), 1)
        self.assertEqual([p["nome"] for p in ps],
                         ["João Vitor Tomaz Alves Ferreira", "João Ferreira", "João Ferreira"])

    def test_perfis_reunidos_a_mao(self):
        # nomes fictícios: medalha num estado e só menções no outro, que as regras deixam separadas
        def base():
            return [premiacao("Zuleica Quirina Tupiara", "PA", ano=2021, nivel="2"),
                    premiacao("Zuleica Quirina Tupiara", "AM", ano=2023, medalha="Menção Honrosa", nivel="3"),
                    premiacao("Zuleica Quirina Tupiara", "SP", ano=2023, medalha="Menção Honrosa", nivel="1"),
                    premiacao("Outra Pessoa Qualquer", "PA", ano=2021)]
        pa, am = "ZULEICA QUIRINA TUPIARA|PA", "ZULEICA QUIRINA TUPIARA|AM"
        ps = base()
        identidade.atribuir_alunos(ps)
        separados = [p["aluno_id"] for p in ps]
        self.assertEqual(len(set(separados)), 4)
        with mock.patch.object(identidade, "PERFIS_REUNIDOS", {pa: am, "NAO EXISTE|PA": am, separados[3]: "SUMIU|AM"}):
            self.assertEqual(identidade.reunir_perfis(ps), {pa: am})
        self.assertEqual([p["aluno_id"] for p in ps], [am, am, *separados[2:]])   # a homônima de SP fica separada
        self.assertEqual(ps[0]["aluno_id_absorvido"], pa)   # para o endereço antigo
        self.assertEqual(ps[0]["uf"], "PA")                 # a premiação continua com o estado da lista

    def test_perfis_reunidos_nao_formam_corrente(self):
        # quem fica não pode sumir em outra junção: a premiação pararia num perfil que não existe
        self.assertFalse(set(identidade.PERFIS_REUNIDOS) & set(identidade.PERFIS_REUNIDOS.values()))


def em(nome, ano, escola, municipio, uf="AL", competicao="OBMEP", medalha="Bronze", nivel="3") -> dict:
    """Premiação com escola e cidade (a prova de contexto das grafias diferentes)."""
    return {**premiacao(nome, uf, competicao, ano, medalha, nivel), "escola": escola, "municipio": municipio}


# Nomes sem relação com os testes: dão à estimativa de raridade uma base de comparação, como a base real
POVO = [em(f"Fulano{i} Beltrano{i} Sicrano{i}", 2010, f"Escola {i}", f"Cidade {i}", "RR") for i in range(50)]


def juntar(ps: list[dict]) -> dict[str, str]:
    """Regras de nome exato e depois a junção de grafias diferentes, com a base de comparação."""
    todas = ps + [dict(p) for p in POVO]
    identidade.atribuir_alunos(todas)
    return identidade.juntar_grafias(todas)


class TestGrafiasDiferentes(unittest.TestCase):
    """identidade.juntar_grafias: perfis da mesma pessoa com o nome escrito de jeitos diferentes."""

    def test_almir_quatro_grafias_viram_um_perfil(self):
        jorge, ifal = "ESCOLA ESTADUAL DR. JORGE DE LIMA", "INSTITUTO FEDERAL DE ALAGOAS CAMPUS MURICI"
        ps = [em("ALMIR SERGIO RAMOS DOS SANTOS FILHO", 2022, jorge, "UNIAO DOS PALMARES", medalha=MENCAO, nivel="2"),
              em("ALMIR SERGIO R DO SANTOS FILHO", 2023, jorge, "UNIAO DOS PALMARES", medalha=MENCAO, nivel="2"),
              em("ALMIR SERGIO RAMOS DOS S FILHO", 2024, ifal, "MURICI", medalha=MENCAO),
              em("ALMIR SERGIO R DOS SANTOS FILHO", 2025, ifal, "MURICI"),
              em("Almir Sérgio Ramos Dos Santos Filho", 2026, "IFAL - CAMPUS MURICI", "MURICI", competicao="OMIF",
                 nivel=None)]
        absorvidos = juntar(ps)
        self.assertEqual({p["aluno_id"] for p in ps}, {"ALMIR SERGIO RAMOS DOS SANTOS FILHO|AL"})
        self.assertEqual(absorvidos, {"ALMIR SERGIO R DO SANTOS FILHO|AL": "ALMIR SERGIO RAMOS DOS SANTOS FILHO|AL",
                                      "ALMIR SERGIO RAMOS DOS S FILHO|AL": "ALMIR SERGIO RAMOS DOS SANTOS FILHO|AL",
                                      "ALMIR SERGIO R DOS SANTOS FILHO|AL": "ALMIR SERGIO RAMOS DOS SANTOS FILHO|AL"})
        self.assertEqual(ps[1]["aluno_id_absorvido"], "ALMIR SERGIO R DO SANTOS FILHO|AL")   # para o endereço antigo
        self.assertNotIn("aluno_id_absorvido", ps[0])

    def test_erro_de_letra_em_sobrenome_junta(self):
        ps = [em("JOAO VINICIUS PRIMAKI PRADO", 2013, "CE ANTONIO", "RONCADOR", "PR", nivel="2"),
              em("JOAO VINICIUS PIMAKI PRADO", 2014, "COLEGIO ESTADUAL ANTONIO", "RONCADOR", "PR"),
              em("JOAO VINICIUS PRIMAKI PRADO", 2015, "CE ANTONIO", "RONCADOR", "PR")]
        self.assertEqual(juntar(ps), {"JOAO VINICIUS PIMAKI PRADO|PR": "JOAO VINICIUS PRIMAKI PRADO|PR"})

    def test_perfil_fica_com_a_grafia_que_a_pessoa_mais_recebeu(self):
        # caso real: 3 listas com Trevisan e 24 com Trevizan, em Canoas; Trevisan ser mais comum na base
        # (outras pessoas) não pode decidir o nome dele
        ps = [em("BERNARDO PERUZZO TREVISAN", 2013, None, "Canoas", "RS", "OBM", MENCAO, "1"),
              em("BERNARDO PERUZZO TREVISAN", 2015, None, "Canoas", "RS", "OBM", "Ouro", "2"),
              *[em("BERNARDO PERUZZO TREVIZAN", ano, None, "Canoas", "RS", olimpiada, "Ouro", nivel)
                for olimpiada in ("OBM", "CONESUL") for ano, nivel in ((2014, "1"), (2016, "2"), (2017, "3"))],
              *[em(f"Outro{i} Trevisan", 2010, f"Escola {i}", f"Cidade {i}", "RS") for i in range(5)]]
        self.assertEqual(juntar(ps), {"BERNARDO PERUZZO TREVISAN|RS": "BERNARDO PERUZZO TREVIZAN|RS"})

    def test_tres_grafias_com_erros_nao_se_bloqueiam(self):
        # caso real: três grafias de uma aluna no IFES Guarapari; cada uma não pode virar "outra leitura" da outra
        ifes = "IFES - CAMPUS GUARAPARI"
        ps = [em("ALICE BARROS LOURENCINI PALAORO", 2021, "ESCOLA RUI BARBOSA", "GUARAPARI", "ES", nivel="2"),
              em("ALICE BARROS LOURENCINI PALAORO", 2022, "ESCOLA RUI BARBOSA", "GUARAPARI", "ES", nivel="2"),
              em("ALICE BARROS LOUREXINI PALAORO", 2023, ifes, "GUARAPARI", "ES", medalha=MENCAO),
              em("ALICE BARROS LOURENCINI PALAORO", 2024, ifes, "GUARAPARI", "ES", medalha="Prata"),
              em("ALICE BARROS LOURENCIN PALAOROI", 2025, ifes, "GUARAPARI", "ES", medalha="Ouro")]
        juntar(ps)
        self.assertEqual({p["aluno_id"] for p in ps}, {"ALICE BARROS LOURENCINI PALAORO|ES"})

    def test_grafias_ja_juntas_so_se_separam_com_prova(self):
        inteiro, curto = "MIGUEL TUPIARA HEMMEL SANTO SILVA", "MIGUEL TUPIARA HEMMEL S SILVA"
        laerte = ("EE LAERTE", "SAO PAULO", "SP")

        def geracao(*novas, juntas=None):
            ps = [em(inteiro, 2025, *laerte, nivel="2"), em(curto, 2023, *laerte, nivel="1"), *novas]
            todas = ps + [dict(p) for p in POVO]
            identidade.atribuir_alunos(todas)
            identidade.juntar_grafias(todas, juntas)
            return ps, ps[0]["aluno_id"] == ps[1]["aluno_id"]
        antes, juntos = geracao()
        self.assertTrue(juntos)
        juntas = {identidade.chave_da_premiacao(p): p["aluno_id"] for p in antes}
        # um nome novo na cidade encaixa no "S": sem a base anterior separa, com ela continua junto
        salomao = em("MIGUEL SALOMAO", 2026, "EE OUTRA", "SAO PAULO", "SP")
        self.assertFalse(geracao(salomao)[1])
        ps, juntos = geracao(salomao, juntas=juntas)
        self.assertTrue(juntos)
        self.assertNotEqual(ps[2]["aluno_id"], ps[0]["aluno_id"])   # e ninguém novo entra por causa disso
        # provas de que são duas pessoas: a mesma edição, os níveis e a correção à mão
        self.assertFalse(geracao(em(curto, 2025, *laerte, nivel="2"), juntas=juntas)[1])
        self.assertFalse(geracao(em(curto, 2022, *laerte, nivel="3"), em(curto, 2023, *laerte, nivel="3"),
                                 juntas=juntas)[1])
        par = frozenset({f"{inteiro}|SP", f"{curto}|SP"})
        with mock.patch.object(identidade, "PERFIS_SEPARADOS", frozenset({par})):
            self.assertFalse(geracao(juntas=juntas)[1])
        # a junção à mão não se perpetua por aqui: tirou de PERFIS_REUNIDOS, separa
        with mock.patch.object(identidade, "PERFIS_REUNIDOS", {"OUTRO|SP": f"{inteiro}|SP"}):
            self.assertFalse(geracao(salomao, juntas=juntas)[1])

    def test_sem_maioria_clara_fica_a_grafia_usual(self):
        # 2 listas com um erro (Pereria) contra 1 certa: pouco para decidir; fica a grafia usual na base
        ps = [em("ADRIANO BORGES PERERIA FERREIRA", 2016, "EE Um", "Maceió", nivel="2"),
              em("ADRIANO BORGES PERERIA FERREIRA", 2017, "EE Um", "Maceió"),
              em("ADRIANO BORGES PEREIRA FERREIRA", 2018, "EE Um", "Maceió"),
              *[em(f"Outro{i} Pereira", 2010, f"Escola {i}", f"Cidade {i}") for i in range(5)]]
        self.assertEqual(juntar(ps), {"ADRIANO BORGES PERERIA FERREIRA|AL": "ADRIANO BORGES PEREIRA FERREIRA|AL"})

    def test_mesma_edicao_sao_duas_pessoas(self):
        for escola in ("EE Beta", "EE Alfa"):   # em escolas diferentes da cidade, ou gêmeos na mesma escola
            with self.subTest(escola=escola):
                ps = [em("Joana Maria Prado Lins", 2018, "EE Alfa", "Maceió"),
                      em("Joana M Prado Lins", 2018, escola, "Maceió")]
                self.assertEqual(juntar(ps), {})
        ps = [em("Joana Maria Prado Lins", 2018, "EE Alfa", "Maceió"),
              em("Joana M Prado Lins", 2019, "EE Beta", "Maceió")]
        self.assertEqual(len(juntar(ps)), 1)   # um ano depois, na mesma cidade: a mesma pessoa

    def test_sem_prova_de_contexto_nao_junta(self):
        longe = [em("Joana Maria Prado Lins", 2018, "EE Alfa", "Maceió"),
                 em("Joana M Prado Lins", 2019, "EE Beta", "Penedo")]
        tarde = [em("Joana Maria Prado Lins", 2015, "EE Alfa", "Maceió", nivel="1"),
                 em("Joana M Prado Lins", 2019, "EE Beta", "Maceió")]   # mesma cidade, mas 4 anos depois
        self.assertEqual(juntar(longe), {})
        self.assertEqual(juntar(tarde), {})

    def test_inicial_com_outra_leitura_na_cidade_nao_junta(self):
        def ps(*extra):
            return [em("Ana Carolina B da Silva", 2015, "EE Mario Junqueira", "São Lourenço", "MG", nivel="1"),
                    em("Ana Carolina Batista da Silva", 2016, "EE Mario Junqueira", "São Lourenço", "MG", nivel="1"),
                    *extra]
        self.assertEqual(len(juntar(ps())), 1)
        barbosa = em("Ana Carolina Barbosa da Silva", 2013, "EE Outra", "São Lourenço", "MG", nivel="1")
        sozinhos = ps(barbosa)
        self.assertEqual(juntar(sozinhos), {})   # o "B" pode ser Batista ou Barbosa
        self.assertEqual(len({p["aluno_id"] for p in sozinhos}), 3)
        longe = em("Ana Carolina Barbosa da Silva", 2013, "EE Outra", "Varginha", "MG", nivel="1")
        self.assertEqual(len(juntar(ps(longe))), 1)   # a outra leitura só conta na mesma cidade

    def test_erro_de_letra_no_prenome_nao_junta(self):
        # irmãos na mesma escola: o erro de letra no prenome quase sempre é outra pessoa
        natan = [em("Natan Novassat Ribeiro", 2016, "EE Alfa", "Maceió", nivel="1"),
                 em("Natani Novassat Ribeiro", 2018, "EE Alfa", "Maceió", nivel="1")]
        ligia = [em("Maria Ligia Sousa Prado", 2016, "EE Alfa", "Maceió", nivel="1"),
                 em("Maria Livia Sousa Prado", 2018, "EE Alfa", "Maceió", nivel="2")]
        # Lígia e Lívia são nomes comuns na base: nenhuma das duas grafias é um erro de digitação raro
        comuns = [em(f"Ana {nome} Outra{i}", 2010, f"Escola {i}", f"Cidade {i}", "SP")
                  for nome in ("Ligia", "Livia") for i in range(identidade.MAX_PERFIS_GRAFIA_RARA + 1)]
        self.assertEqual(juntar(natan), {})
        self.assertEqual(juntar(ligia + comuns), {})

    def test_erro_de_uma_letra_com_grafia_rara_junta_sem_contexto(self):
        # caso real: OBMEP 2022 em Ribeirão das Neves (escrito "Feli") e CEFET-MG, em Belo Horizonte, de 2024 a 2025
        felix = [em(f"Joao Felix Outro{i}", 2010, f"Escola {i}", f"Cidade {i}", "SP") for i in range(10)]
        ps = [em("Sarah Feli Stocler", 2022, "EE Antonio Rigueira da Fonseca", "Ribeirão das Neves", "MG", nivel="2"),
              em("Sarah Felix Stocler", 2024, "CEFET de Belo Horizonte", "Belo Horizonte", "MG"),
              em("Sarah Felix Stocler", 2025, "CEFET de Belo Horizonte", "Belo Horizonte", "MG"),
              em("Sarah Felix Stocler", 2025, "CEFET-MG unidade BH", "Belo Horizonte", "MG", "OITM", "Prata")]
        self.assertEqual(juntar(ps + felix), {"SARAH FELI STOCLER|MG": "SARAH FELIX STOCLER|MG"})

    def test_erro_na_primeira_letra_do_sobrenome_junta(self):
        ps = [em("Luan Carlos Lein", 2014, "EB Mun Concordia", "Concórdia", "SC", nivel="2"),
              em("Luan Carlos Klein", 2016, "IF Catarinense", "Concórdia", "SC")]
        self.assertEqual(len(juntar(ps)), 1)

    def test_erro_de_uma_letra_sem_contexto_tem_travas(self):
        def par(nome_b, ano_b=2024, nivel_b="3", uf_b="MG"):
            return [em("Sarah Feli Stocler", 2022, "EE Alfa", "Ribeirão das Neves", "MG", nivel="2"),
                    em(nome_b, ano_b, "CEFET", "Belo Horizonte", uf_b, nivel=nivel_b)]
        felix = [em(f"Joao Felix Outro{i}", 2010, f"Escola {i}", f"Cidade {i}", "SP") for i in range(10)]
        feli = [em(f"Joao Feli Outro{i}", 2010, f"Escola {i}", f"Cidade {i}", "SP")
                for i in range(identidade.MAX_PERFIS_GRAFIA_RARA)]
        with self.subTest("outro estado"):
            self.assertEqual(juntar(par("Sarah Felix Stocler", uf_b="SP") + felix), {})
        with self.subTest("a mesma edição"):
            self.assertEqual(juntar(par("Sarah Felix Stocler", 2022, "2") + felix), {})
        with self.subTest("os níveis não acompanham os anos: nível 2 em 2022 e de novo em 2025"):
            self.assertEqual(juntar(par("Sarah Felix Stocler", 2025, "2") + felix), {})
        with self.subTest("as duas grafias são comuns na base"):
            self.assertEqual(juntar(par("Sarah Felix Stocler") + felix + feli), {})
        with self.subTest("a diferença está no prenome"):
            self.assertEqual(juntar(par("Sara Feli Stocler") + felix), {})
        with self.subTest("a grafia rara encaixa em dois nomes"):
            outra = em("Sarah Felis Stocler", 2023, "EE Beta", "Contagem", "MG", nivel="2")
            self.assertEqual(juntar(par("Sarah Felix Stocler") + [outra] + felix), {})

    def test_series_coerentes(self):
        def obmep(ano, nivel):
            return em("Isabela Lima Moura", ano, "EE Alfa", "Maceió", nivel=nivel)
        self.assertTrue(identidade._series_coerentes([obmep(2022, "2"), obmep(2024, "3")]))
        self.assertTrue(identidade._series_coerentes([obmep(2014, "1"), obmep(2019, "3")]))
        self.assertFalse(identidade._series_coerentes([obmep(2014, "1"), obmep(2024, "2")]))   # 10 anos do 1 ao 2
        self.assertFalse(identidade._series_coerentes([obmep(2014, "1"), obmep(2015, "3")]))   # 1 ano do 1 ao 3

    def test_particula_so_junta_nome_pouco_comum(self):
        comuns = [em(f"Gabriel Oliveira Santos X{i}", 2010, f"Escola {i}", f"Outra {i}", "SP") for i in range(20)]
        gabriel = [em("Gabriel de Oliveira Santos", 2015, "EE Alfa", "Campinas", "SP", nivel="1"),
                   em("Gabriel Oliveira dos Santos", 2016, "EE Beta", "Campinas", "SP", nivel="1")]
        self.assertEqual(juntar(gabriel + comuns), {})
        zebedeu = [em("Zebedeu de Quintanilha Prado", 2015, "EE Alfa", "Campinas", "SP", nivel="1"),
                   em("Zebedeu Quintanilha Prado", 2016, "EE Beta", "Campinas", "SP", nivel="1")]
        self.assertEqual(len(juntar(zebedeu + comuns)), 1)

    def test_mesmo_nivel_da_obmep_quatro_anos_depois_nao_junta(self):
        ps = [em("Isabela de L da Silva Moura", 2012, "EE Alfa", "Maceió", nivel="1"),
              em("Isabela de Lima da Silva Moura", 2016, "EE Alfa", "Maceió", nivel="1")]
        self.assertEqual(juntar(ps), {})
        ps = [em("Isabela de L da Silva Moura", 2012, "EE Alfa", "Maceió", nivel="1"),
              em("Isabela de Lima da Silva Moura", 2014, "EE Alfa", "Maceió", nivel="2")]
        self.assertEqual(len(juntar(ps)), 1)

    def test_mesmo_nivel_da_obmep_anos_demais_depois_e_outra_pessoa(self):
        def obmep(ano, nivel, municipio="Maceió"):
            return em("Isabela Lima Moura", ano, f"EE {municipio}", municipio, nivel=nivel)
        self.assertFalse(identidade._cabe_numa_pessoa([obmep(2012, "1"), obmep(2016, "1")]))
        self.assertTrue(identidade._cabe_numa_pessoa([obmep(2012, "1"), obmep(2015, "1")]))
        # o ensino médio técnico dura 4 anos, e há quem recomece o médio: o nível 3 tolera até 5
        self.assertTrue(identidade._cabe_numa_pessoa([obmep(2019, "3"), obmep(2024, "3")]))
        self.assertFalse(identidade._cabe_numa_pessoa([obmep(2012, "3"), obmep(2019, "3")]))
        ps = [obmep(2012, "1"), obmep(2022, "1", "Penedo")]
        identidade.atribuir_alunos(ps)
        self.assertNotEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])

    def test_travas_de_nivel_valem_para_a_omm_junto_com_a_obmep(self):
        def de(olimpiada, ano, nivel, municipio="Betim"):
            return em("Isabela Lima Moura", ano, f"EE {municipio}", municipio, "MG", olimpiada, nivel=nivel)
        for a, b in (((2012, "3"), (2015, "1")), ((2015, "2"), (2025, "2")), ((2012, "1"), (2022, "3"))):
            for x, y in (("OMM", "OBMEP"), ("OBMEP", "OMM"), ("OMM", "OMM")):
                with self.subTest(a=a, b=b, x=x, y=y):
                    ps = [de(x, *a), de(y, *b, "Passos")]
                    identidade.atribuir_alunos(ps)
                    self.assertNotEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])
        # a carreira normal, com troca de cidade, continua num perfil só
        ps = [de("OBMEP", 2014, "1"), de("OMM", 2014, "1"), de("OMM", 2016, "2"), de("OBMEP", 2018, "3", "Passos")]
        identidade.atribuir_alunos(ps)
        self.assertEqual(len({p["aluno_id"] for p in ps}), 1)
        # os níveis das outras olimpíadas não entram nas travas
        self.assertTrue(identidade._cabe_numa_pessoa([de("OITM", 2015, "2"), de("OBMEP", 2016, "1")]))

    def test_subida_de_nivel_da_obmep_lenta_demais_e_outra_pessoa(self):
        def obmep(ano, nivel, municipio="Maceió", uf="AL"):
            return em("Isabela Lima Moura", ano, f"EE {municipio}", municipio, uf, nivel=nivel)
        for de, para, anos in (("1", "2", 5), ("2", "3", 6), ("1", "3", 8)):   # o normal, mais 2 anos de folga
            self.assertTrue(identidade._cabe_numa_pessoa([obmep(2012, de), obmep(2012 + anos, para)]))
            self.assertFalse(identidade._cabe_numa_pessoa([obmep(2012, de), obmep(2013 + anos, para)]))
        # premiado quase todo ano, com o médio técnico: 7 anos do primeiro nível 2 ao último nível 3
        self.assertTrue(identidade._cabe_numa_pessoa(
            [obmep(ano, "2") for ano in (2014, 2015)] + [obmep(ano, "3") for ano in (2017, 2018, 2019, 2021)]))
        # dois homônimos na mesma UF, e a carreira normal de quem mudou de cidade, que continua inteira
        ps = [obmep(2014, "2"), obmep(2025, "3", "Penedo"), obmep(2026, "3", "Penedo")]
        identidade.atribuir_alunos(ps)
        self.assertNotEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])
        self.assertEqual(ps[1]["aluno_id"], ps[2]["aluno_id"])
        ps = [obmep(2014, "1"), obmep(2017, "2", "Penedo"), obmep(2020, "3", "Penedo")]
        identidade.atribuir_alunos(ps)
        self.assertEqual(len({p["aluno_id"] for p in ps}), 1)

    def donos_ate_a_universidade(self, *premios, nome="Zoraide Quintanilha Bragança", comuns=()):
        """Quantas pessoas saem de premiações (competição, ano, nível, UF, cidade) com o mesmo nome."""
        ps = [em(nome, ano, "", municipio, uf, competicao, nivel=nivel)
              for competicao, ano, nivel, uf, municipio in premios]
        identidade.atribuir_alunos(ps + [em(n, 2015, "EE", "Natal", "RN", nivel="1") for n in comuns] + [*POVO])
        return len({p["aluno_id"] for p in ps})

    def test_nome_raro_tem_prazo_maior_ate_a_premiacao_universitaria(self):
        donos = self.donos_ate_a_universidade
        escola = [("OBMEP", 2008, "2", "PB", "Cuité"), ("OBMEP", 2011, "3", "PB", "Cuité")]
        elon = ("CEL", 2021, "Universitário", "PB", None)
        self.assertEqual(donos(*escola, elon), 1)                                               # 13 anos
        self.assertEqual(donos(*escola, ("CEL", 2024, "Universitário", "PB", "Cuité")), 1)      # 16 anos
        self.assertEqual(donos(*escola, ("CEL", 2024, "Universitário", "SP", "Campinas")), 1)   # mudou de estado
        self.assertEqual(donos(*escola, ("CEL", 2021, "Universitário", None, None)), 1)         # lista sem estado
        # a menção da OBMEP, que entra depois das outras premiações, tem o mesmo prazo
        ps = [{**em("Zoraide Quintanilha Bragança", 2008, "EE Alfa", "Cuité", "PB", nivel="2"), "medalha": MENCAO},
              em("Zoraide Quintanilha Bragança", 2022, None, "Cuité", "PB", "CEL", nivel="Universitário")]
        identidade.atribuir_alunos(ps + [*POVO])
        self.assertEqual(ps[0]["aluno_id"], ps[1]["aluno_id"])

    def test_prazo_maior_ate_a_universidade_nao_junta_homonimos(self):
        donos = self.donos_ate_a_universidade
        escola = [("OBMEP", 2008, "2", "PB", "Cuité"), ("OBMEP", 2011, "3", "PB", "Cuité")]
        self.assertEqual(donos(*escola, ("CEL", 2025, "Universitário", "PB", "Cuité")), 2)     # 17 anos
        self.assertEqual(donos(*escola, ("OBQ", 2021, "Modalidade A", "PB", "Cuité")), 2)      # não é universitária
        # premiação de escola depois da universitária
        self.assertEqual(donos(("OBMEP", 2008, "3", "PB", "Cuité"), ("CEL", 2021, "Universitário", "PB", "Cuité"),
                               ("OBQ", 2022, "Modalidade A", "PB", "Cuité")), 2)
        # nível 2 da OBMEP em 2007 e Iniciação da OBI (até o 9º ano) em 2011: não é a mesma pessoa
        self.assertGreater(donos(("OBMEP", 2007, "2", "SP", "Americana"),
                                 ("OBI", 2011, "Iniciação Nível 2", "CE", "Fortaleza"),
                                 ("OBM", 2021, "Universitário", "CE", "Fortaleza")), 1)
        # nome comum, no mesmo estado: o prazo continua o de 12 anos
        nomes = [f"Rafael Silva {i}" for i in range(60)]
        comum = [("OBMEP", 2009, "3", "PE", "Petrolina"), ("CEL", 2024, "Universitário", "PE", "Camaragibe")]
        self.assertEqual(donos(*comum, nome="Rafael Silva", comuns=nomes), 2)
        self.assertEqual(donos(*comum), 1)

    def test_grafias_diferentes_no_prazo_maior_ate_a_universidade(self):
        def perfis(ultimo_ano):
            ps = [em("Zoraide Quintanilha Bragança", 2010, None, "Cuité", "PB", nivel="1"),
                  em("Zoraide Quintanilha Bragança", 2016, None, "Cuité", "PB", nivel="3"),
                  em("Zoraide Q Bragança", ultimo_ano, None, "Cuité", "PB", "CEL", nivel="Universitário"),
                  em("Zoraide Q Bragança", 2018, None, "Cuité", "PB", "CEL", nivel="Universitário")]
            todas = ps + [dict(p) for p in POVO]
            identidade.atribuir_alunos(todas)
            identidade.juntar_grafias(todas)
            return len({p["aluno_id"] for p in ps})
        self.assertEqual(perfis(2025), 1)
        self.assertEqual(perfis(2027), 2)

    def test_mencao_que_so_cabe_depois_das_dos_anos_do_meio(self):
        def obmep(ano, nivel, medalha):
            return {**em("Everaldo Reinaldo Prado", ano, "EE Alfa", "Natal", "RN", nivel=nivel), "medalha": medalha}
        ps = [obmep(2010, "1", "Menção Honrosa"), obmep(2011, "2", "Menção Honrosa"),
              obmep(2014, "3", "Menção Honrosa"), obmep(2016, "3", "Menção Honrosa"), obmep(2018, "3", "Bronze")]
        self.assertTrue(identidade.de_massa(ps[0]))
        identidade.atribuir_alunos(ps)
        self.assertEqual(len({p["aluno_id"] for p in ps}), 1)

    def test_uniao_entre_estados_confere_o_nivel_da_obmep(self):
        def donos(*premios):
            ps = [em("Zoraide Quintanilha Bragança", ano, f"EE {uf}", f"Cidade {uf}", uf, nivel=nivel)
                  for ano, nivel, uf in premios]
            comuns = [em(f"Pessoa{i} Comum{i}", 2015, "EE", "Natal", "RN", nivel="1") for i in range(50)]
            identidade.atribuir_alunos(ps + comuns)
            return len({p["aluno_id"] for p in ps})
        self.assertEqual(donos((2016, "1", "SP"), (2018, "2", "PR")), 1)   # mudou de estado
        self.assertEqual(donos((2016, "2", "SP"), (2026, "1", "PR")), 2)   # o nível regride
        self.assertEqual(donos((2014, "2", "SP"), (2026, "3", "PR")), 2)   # a subida demora 12 anos

    def test_agrupamento_recusa_cadeia_com_mesma_edicao(self):
        # Linz ~ Lins e Lins ~ Lina passam na regra, mas Linz e Lina são da mesma edição: não viram uma pessoa
        a = em("Joana Maria Prado Linz", 2018, "EE Alfa", "Maceió", nivel="1")
        b = em("Joana Maria Prado Lins", 2019, "EE Alfa", "Maceió", nivel="2")
        c = em("Joana Maria Prado Lina", 2018, "EE Beta", "Maceió", nivel="1")
        juntar([a, b, c])
        self.assertEqual(a["aluno_id"], b["aluno_id"])   # a mesma escola entra primeiro
        self.assertNotEqual(c["aluno_id"], b["aluno_id"])

    def test_agrupamento_nao_reune_homonimos_ja_separados(self):
        # dois homônimos (mesma edição em cidades diferentes) e uma abreviação que encaixa nos dois
        h1 = em("Joana Maria Prado Lins", 2018, "EE Alfa", "Maceió", nivel="1")
        h2 = em("Joana Maria Prado Lins", 2018, "EE Gama", "Penedo", nivel="1")
        ponte = [em("Joana M Prado Lins", 2019, "EE Alfa", "Maceió", nivel="2"),
                 em("Joana M Prado Lins", 2020, "EE Gama", "Penedo", nivel="2")]
        absorvidos = juntar([h1, h2, *ponte])
        self.assertNotEqual(h1["aluno_id"], h2["aluno_id"])
        self.assertEqual(len(absorvidos), 1)   # a abreviação foi para um deles, e o outro ficou de fora


class TestSexo(unittest.TestCase):
    def test_so_quem_foi_premiada_em_olimpiada_para_meninas(self):
        ps = [premiacao("Maria Souza", "SP"), premiacao("Ariel Lima", "RJ"),
              premiacao("Ariel Lima", "RJ", "EGMO", 2021),
              premiacao("Joao Reis", "CE")]
        for p in ps:
            p["aluno_id"] = normalizar(p["nome"]) + "|" + p["uf"]
        self.assertEqual(sexo.marcar_meninas(ps), 1)
        self.assertEqual([p["sexo"] for p in ps], [None, "F", "F", None])   # Maria: não há como saber

    def test_o_tm2_e_so_para_meninas(self):
        p = {**premiacao("Maria Souza", "SP", "TM2"), "aluno_id": "MARIA SOUZA|SP"}
        self.assertEqual(sexo.marcar_meninas([p]), 1)


class TestRanking(unittest.TestCase):
    def itens(self):
        return [{"nome": n, "p": p, "ouro": o, "prata": 0, "bronze": 0} for n, p, o in
                [("A", 10, 1), ("B", 30, 1), ("C", 30, 1), ("D", 0, 0), ("E", 5, 0)]]

    def test_empate_divide_a_posicao(self):
        ordenados = ranking.ordenar(self.itens(), "xp", "p")
        posicoes = [(p, i["nome"]) for p, i in ranking.posicionar(ordenados, ranking.chave_de_ordenacao("xp", "p"))]
        self.assertEqual(posicoes, [(1, "B"), (1, "C"), (3, "A"), (4, "E")])   # D não pontua: fica de fora

    def test_paginacao_mantem_a_posicao(self):
        ordenados = ranking.ordenar(self.itens(), "xp", "p")
        pagina = list(ranking.posicionar(ordenados, ranking.chave_de_ordenacao("xp", "p"), offset=1, limite=2))
        self.assertEqual([p for p, _ in pagina], [1, 3])

    def test_preencher_posicoes(self):
        itens = self.itens()
        ranking.preencher_posicoes(itens, "p", "pos")
        self.assertEqual({i["nome"]: i["pos"] for i in itens}, {"B": 1, "C": 1, "A": 3, "E": 4, "D": 5})


class TestGamificacao(unittest.TestCase):
    def test_tier(self):
        self.assertEqual(gamificacao.tier(0)["nome"], "Estreante")
        t = gamificacao.tier(10, metodo="impa")
        self.assertEqual((t["nome"], t["proximo"], t["falta"]), ("Promessa", "Talento", 8))
        self.assertEqual(gamificacao.tier(10**6)["progresso"], 1.0)

    def test_sequencia_pula_2020(self):
        self.assertEqual(gamificacao.maior_sequencia({2018, 2019, 2021, 2022, 2024}), 4)

    def test_conquistas(self):
        ps = [premiacao("A", "SP", ano=a) for a in (2017, 2018, 2019)]
        desbloqueadas = {c["id"] for c in gamificacao.conquistas_aluno(ps) if c["desbloqueada"]}
        self.assertTrue({"primeiro_podio", "midas", "hat_trick", "imparavel", "invicto"} <= desbloqueadas)
        self.assertNotIn("veterano", desbloqueadas)

    def escalada(self, ps):
        return next(c for c in gamificacao.conquistas_aluno(ps) if c["id"] == "escalada")["desbloqueada"]

    def test_escalada_vale_em_qualquer_olimpiada(self):
        ps = [premiacao("A", "SP", "OBM", 2016, "Prata"), premiacao("A", "SP", "OBM", 2017, "Ouro")]
        self.assertTrue(self.escalada(ps))

    def test_escalada_nao_compara_olimpiadas_diferentes(self):
        ps = [premiacao("A", "SP", "OBM", 2016, "Bronze"), premiacao("A", "SP", "OBMEP", 2017, "Ouro")]
        self.assertFalse(self.escalada(ps))


class TestEnderecos(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(enderecos.slug("MARIA SOUZA LIMA|AL"), "maria-souza-lima-al")
        self.assertEqual(enderecos.slug("Colégio  São Luís (SP)"), "colegio-sao-luis-sp")
        self.assertEqual(enderecos.slug(None), "")

    def test_escola_usa_o_nome_de_exibicao_e_aceita_o_slug_do_id(self):
        e = enderecos.Enderecos([("ANA|SP", "ANA|SP")],
                                [("BENEDITA ESCOLA MUNICIPAL|BORDA|MG", "EM BENEDITA BORDA MG")])
        oficial = "em-benedita-borda-mg"
        self.assertEqual(e.de("escola", "BENEDITA ESCOLA MUNICIPAL|BORDA|MG"), oficial)
        self.assertEqual(e.resolver("escola", oficial), ("BENEDITA ESCOLA MUNICIPAL|BORDA|MG", oficial))
        # o site monta o link pelo id; o servidor acha a escola e manda para o endereço oficial
        self.assertEqual(e.resolver("escola", "benedita-escola-municipal-borda-mg")[1], oficial)
        self.assertEqual(e.resolver("aluno", "ana-sp"), ("ANA|SP", "ana-sp"))
        self.assertIsNone(e.resolver("aluno", "ninguem"))
        self.assertEqual(e.fatia("escola", 0, 10), [oficial])

    def test_enderecos_repetidos_ganham_numero(self):
        e = enderecos.Enderecos([], [("B|X|SP", "USP SP"), ("A|Y|SP", "USP SP")])
        self.assertEqual(e.de("escola", "A|Y|SP"), "usp-sp")       # o id menor fica com o endereço
        self.assertEqual(e.de("escola", "B|X|SP"), "usp-sp-2")

    def test_endereco_da_grafia_corrigida_leva_ao_perfil_certo(self):
        e = enderecos.Enderecos([("JOAO PRIMAKI|PR", "JOAO PRIMAKI|PR"), ("JOAO PIMAKI|SP", "JOAO PIMAKI|SP")], [],
                                antigos_alunos=[("joao-pimaki-pr", "JOAO PRIMAKI|PR"),
                                                ("joao-pimaki-sp", "JOAO PRIMAKI|PR"),   # é de outra pessoa
                                                ("maria-pr", "MARIA|PR")])               # perfil que não existe
        self.assertEqual(e.resolver("aluno", "joao-pimaki-pr"), ("JOAO PRIMAKI|PR", "joao-primaki-pr"))
        self.assertEqual(e.resolver("aluno", "joao-pimaki-sp"), ("JOAO PIMAKI|SP", "joao-pimaki-sp"))
        self.assertIsNone(e.resolver("aluno", "maria-pr"))
        self.assertEqual(e.fatia("aluno", 0, 10), ["joao-pimaki-sp", "joao-primaki-pr"])   # fora do sitemap

    def test_nome_de_exibicao_da_escola(self):
        self.assertEqual(escolas.nome_de_exibicao("MILITAR DE FORTALEZA, COLEGIO"), "Colegio Militar de Fortaleza")
        self.assertEqual(escolas.nome_de_exibicao("EE PROF JOSE DA SILVA"), "EE Prof Jose da Silva")
        self.assertEqual(escolas.nome_de_exibicao("Colégio Etapa"), "Colégio Etapa")   # caixa mista fica igual


class TestRevisao(unittest.TestCase):
    """Regras que entraram com a revisão do back-end."""

    def test_mencao_honrosa_pontua_menos_que_o_bronze_em_todo_degrau(self):
        for degrau, tabela in pontuacao.ESCALA_SITE.items():
            with self.subTest(degrau=degrau):
                self.assertGreater(tabela["Menção Honrosa"], 0)
                self.assertLess(tabela["Menção Honrosa"], tabela["Bronze"])
        self.assertEqual(pontuacao.pontos_site("OBI", "Menção Honrosa"), 10)
        self.assertEqual(pontuacao.pontos_site("OITM", "Menção Honrosa"), 8)
        self.assertEqual([pontuacao.pontos_site("OMM", m) for m in ("Ouro", "Prata", "Bronze", "Menção Honrosa")],
                         [80, 48, 24, 8])
        self.assertEqual(pontuacao.pontos_site("OITM", "Elas em Destaque"), pontuacao.pontos_site("OITM", "Bronze"))
        self.assertEqual(pontuacao.pontos_impa("OBI", "Menção Honrosa"), 0)   # a tabela do edital não muda

    def test_limpar_nome(self):
        for sujo, limpo in (("Adenilson Arcanjo de Moura Júnior/td>", "Adenilson Arcanjo de Moura Júnior"),
                            ("Camilo Marcantonio Junior/B>", "Camilo Marcantonio Junior"),
                            ("Sofia Nunes Pinto de Oliveira 7ºB", "Sofia Nunes Pinto de Oliveira"),
                            ("Giulia Di Credico Paranhos 7c", "Giulia Di Credico Paranhos"),
                            ("Maria Larysse Yasmin Lira Pereira3", "Maria Larysse Yasmin Lira Pereira"),
                            ("Marcelo Kenzo Matsumura fulano.123@gmail.com", "Marcelo Kenzo Matsumura"),
                            ("Marianny Rocha Marques ;", "Marianny Rocha Marques"),
                            ("Fábio Franco C. de Alencar", "Fábio Franco C. de Alencar"),
                            ("Pedro II", "Pedro II")):
            with self.subTest(nome=sujo):
                self.assertEqual(limpar_nome(sujo), limpo)
        self.assertEqual(limpar_escola("EMEF> JOAO JAIME GADELHA"), "EMEF JOAO JAIME GADELHA")
        self.assertIsNone(limpar_escola(" "))

    def test_homonimos_da_mesma_uf_sao_separados(self):
        def p(ano, municipio, nivel="3", competicao="OBMEP", escola=None):
            return {**premiacao("JOAO DA SILVA", "SP", competicao, ano, nivel=nivel), "municipio": municipio,
                    "escola": escola}
        # mesma edição em duas cidades: duas pessoas; a maior parte fica com o id sem cidade
        ps = [p(2021, "Cubatão"), p(2020, "Cubatão", "2"), p(2021, "Barueri", "2")]
        identidade.atribuir_alunos(ps)
        self.assertEqual([x["aluno_id"] for x in ps],
                         ["JOAO DA SILVA|SP", "JOAO DA SILVA|SP", "JOAO DA SILVA|SP|BARUERI"])
        # nível da OBMEP regredindo e carreira de mais de 12 anos: também
        ps = [p(2014, "Joinville"), p(2019, "Mafra", "1"), p(2021, "Mafra", "2")]
        identidade.atribuir_alunos(ps)
        self.assertEqual(len({x["aluno_id"] for x in ps}), 2)
        ps = [p(2007, "Itu", "1"), p(2008, "Itu", "2"), p(2025, "Itu", "1")]
        identidade.atribuir_alunos(ps)
        self.assertEqual(len({x["aluno_id"] for x in ps}), 2)
        # quem só mudou de cidade continua uma pessoa; e a OBI premia duas modalidades no mesmo ano
        ps = [p(2018, "Itu", "1"), p(2019, "Itu", "2"), p(2021, "Campinas"),
              p(2021, "Campinas", "Programação Nível 1", "OBI", "Colégio X"),
              p(2021, "Campinas", "Iniciação Nível 2", "OBI", "Colégio X")]
        identidade.atribuir_alunos(ps)
        self.assertEqual({x["aluno_id"] for x in ps}, {"JOAO DA SILVA|SP"})

    def test_premiacao_sem_uf_fora_da_carreira_nao_entra_no_perfil(self):
        ps = [premiacao("ZULMIRA QUARESMA", "CE", ano=2015), premiacao("ZULMIRA QUARESMA", None, "IMO", 1985)]
        identidade.atribuir_alunos(ps)
        self.assertEqual([x["aluno_id"] for x in ps], ["ZULMIRA QUARESMA|CE", "ZULMIRA QUARESMA|"])

    def test_posicao_do_resumo_segue_o_criterio_do_ranking(self):
        itens = [{"nome": "A", "p": 18, "ouro": 0, "prata": 3, "bronze": 0},
                 {"nome": "B", "p": 18, "ouro": 1, "prata": 0, "bronze": 0},
                 {"nome": "C", "p": 18, "ouro": 1, "prata": 0, "bronze": 0}]
        ranking.preencher_posicoes(itens, "p", "pos")
        ordenados = ranking.ordenar(itens, "xp", "p")
        na_lista = {i["nome"]: pos for pos, i in ranking.posicionar(ordenados, ranking.chave_de_ordenacao("xp", "p"))}
        self.assertEqual({i["nome"]: i["pos"] for i in itens}, na_lista)
        self.assertEqual(na_lista, {"B": 1, "C": 1, "A": 3})

    def test_cidade_da_escola_depois_do_hifen(self):
        ps = [{**premiacao("ANA", "BA"), "escola": "Colégio Y", "municipio": "Salvador"},
              {**premiacao("BIA", "BA", "OBQ"), "escola": "IFBA - SALVADOR"}]
        self.assertEqual(escolas.completar_municipios(ps), 1)
        self.assertEqual(ps[1]["municipio"], "Salvador")

    def test_endereco_pelo_id_vai_para_o_primeiro_da_lista(self):
        grande, pequena = "A B|C|UF", "A B C||UF"
        e = enderecos.Enderecos([], [(grande, "Escola Grande C UF"), (pequena, "Escola Pequena UF")])
        self.assertEqual(e.resolver("escola", enderecos.slug(grande))[0], grande)


if __name__ == "__main__":
    unittest.main()
