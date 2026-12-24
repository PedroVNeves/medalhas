"""Nome atual de municípios que as listas oficiais escrevem de outro jeito.

As listas trazem nomes antigos (municípios renomeados, como Embu -> Embu das Artes), grafias que o IBGE não
usa mais (Parati -> Paraty) e, na OBM, abreviações (S. J. dos Campos). Cada forma viraria uma cidade à parte:
quem filtra pelo nome oficial não veria esses premiados. Os nomes à direita são os da lista de municípios do
IBGE (servicodados.ibge.gov.br/api/v1/localidades/municipios); renomeações conferidas pelo código do IBGE ou
porque o nome antigo e o novo nunca aparecem na mesma edição.

O Distrito Federal tem um só município no IBGE, Brasília: as regiões administrativas (Taguatinga, Gama…)
viram Brasília.

Nomes com o estado errado na lista ("Fortaleza – BA") ficam como estão: o erro é do estado, não do nome.
"""
from .texto import normalizar

DISTRITO_FEDERAL = "Brasília"

# (nome normalizado, UF) -> nome oficial
NOMES_ATUAIS: dict[tuple[str, str], str] = {
    # municípios renomeados
    ("EMBU", "SP"): "Embu das Artes",
    ("PICARRAS", "SC"): "Balneário Piçarras",
    ("ITAPAGE", "CE"): "Itapajé",
    ("AUGUSTO SEVERO", "RN"): "Campo Grande",
    ("PRESIDENTE JUSCELINO", "RN"): "Serra Caiada",
    ("SAO MIGUEL DE TOUROS", "RN"): "São Miguel do Gostoso",
    ("GOVERNADOR EDISON LOBAO", "MA"): "Ribeirãozinho do Maranhão",
    ("GOVERNADOR LOMANTO JUNIOR", "BA"): "Barro Preto",
    ("FORTALEZA DO TABOCAO", "TO"): "Tabocão",
    ("SAO VALERIO DA NATIVIDADE", "TO"): "São Valério",
    ("CAMPO DE SANTANA", "PB"): "Tacima",
    ("SAO DOMINGOS DE POMBAL", "PB"): "São Domingos",
    ("SAO BENTO DE POMBAL", "PB"): "São Bentinho",
    ("VILA ALTA", "PR"): "Alto Paraíso",
    ("ITABIRINHA DE MANTENA", "MG"): "Itabirinha",
    ("ITAMARACA", "PE"): "Ilha de Itamaracá",
    ("SAO LUIZ", "RR"): "São Luiz do Anauá",
    # grafias que o IBGE não usa
    ("SAO MIGUEL D OESTE", "SC"): "São Miguel do Oeste",
    ("BRASOPOLIS", "MG"): "Brazópolis",
    ("TOCOS DO MOGI", "MG"): "Tocos do Moji",
    ("SANTANA DO LIVRAMENTO", "RS"): "Sant'Ana do Livramento",
    ("SANTA TERESINHA", "BA"): "Santa Terezinha",
    ("PARATI", "RJ"): "Paraty",
    ("SAO THOME DAS LETRAS", "MG"): "São Tomé das Letras",
    ("IGUARACI", "PE"): "Iguaracy",
    ("SAO LUIS DO PARAITINGA", "SP"): "São Luiz do Paraitinga",
    ("BARAO DE MONTE ALTO", "MG"): "Barão do Monte Alto",
    ("MIRASSOL DOESTE", "MT"): "Mirassol d'Oeste",
    ("DONA EUSEBIA", "MG"): "Dona Euzébia",
    ("BELEM DE SAO FRANCISCO", "PE"): "Belém do São Francisco",
    ("FORMOSA D OESTE", "PR"): "Formosa do Oeste",
    ("POXOREO", "MT"): "Poxoréu",
    ("ACU", "RN"): "Assú",
    ("COUTO DE MAGALHAES", "TO"): "Couto Magalhães",
    ("BATAIPORA", "MS"): "Batayporã",
    ("SANTO ANTONIO DO LEVERGER", "MT"): "Santo Antônio de Leverger",
    ("TRAJANO DE MORAIS", "RJ"): "Trajano de Moraes",
    ("LAGOA DO ITAENGA", "PE"): "Lagoa de Itaenga",
    ("SANTA ISABEL DO PARA", "PA"): "Santa Izabel do Pará",
    ("CANDIDO DE GODOI", "RS"): "Cândido Godói",
    ("IPAUCU", "SP"): "Ipaussu",
    ("FLORINIA", "SP"): "Florínea",
    ("ELDORADO DOS CARAJAS", "PA"): "Eldorado do Carajás",
    ("CHIAPETA", "RS"): "Chiapetta",
    ("BELA VISTA DO CAROBA", "PR"): "Bela Vista da Caroba",
    ("ARES", "RN"): "Arez",
    ("GRACHO CARDOSO", "SE"): "Graccho Cardoso",
    ("CAMPOS DOS GOITACAZES", "RJ"): "Campos dos Goytacazes",
    ("MUQUEM DE SAO FRANCISCO", "BA"): "Muquém do São Francisco",
    ("PRESIDENTE CASTELO BRANCO", "SC"): "Presidente Castello Branco",
    ("CUVERLANDIA", "MT"): "Curvelândia",
    ("SAO JOAO DO PAU DALHO", "SP"): "São João do Pau d'Alho",
    ("AMPARO DE SAO FRANCISCO", "SE"): "Amparo do São Francisco",
    ("PAU DARCO DO PIAUI", "PI"): "Pau D'Arco do Piauí",
    ("PALMEIRINHA", "PE"): "Palmeirina",
    ("AROEIRA DO ITAIM", "PI"): "Aroeiras do Itaim",
    ("SAO RAIMUNDO DA DOCA BEZERRA", "MA"): "São Raimundo do Doca Bezerra",
    ("CORONEL FABRICIAO", "MG"): "Coronel Fabriciano",
    ("SAO SEBASTAO DO PARAISO", "MG"): "São Sebastião do Paraíso",
    # abreviações e erros de digitação (sobretudo nas listas antigas da OBM)
    ("S J DOS CAMPOS", "SP"): "São José dos Campos",
    ("S J DOS C", "SP"): "São José dos Campos",
    ("SJ DOS CAMPOS", "SP"): "São José dos Campos",
    ("S JOSE DOS CAMPOS", "SP"): "São José dos Campos",
    ("S J CAMPOS", "SP"): "São José dos Campos",
    ("SJC", "SP"): "São José dos Campos",
    ("S J DO RIO PRETO", "SP"): "São José do Rio Preto",
    ("S J RIO PRETO", "SP"): "São José do Rio Preto",
    ("SJ DE RIO PRETO", "SP"): "São José do Rio Preto",
    ("SJ DO RIO PRETO", "SP"): "São José do Rio Preto",
    ("SJ RIO PRETO", "SP"): "São José do Rio Preto",
    ("S J DO RIO PARDO", "SP"): "São José do Rio Pardo",
    ("S J DA BOA VISTA", "SP"): "São João da Boa Vista",
    ("S B DO CAMPO", "SP"): "São Bernardo do Campo",
    ("S CAETANO DO SUL", "SP"): "São Caetano do Sul",
    ("SAO CAETANO", "SP"): "São Caetano do Sul",
    ("S C DO RIO PARDO", "SP"): "Santa Cruz do Rio Pardo",
    ("S R DO PASSA QUATRO", "SP"): "Santa Rita do Passa Quatro",
    ("STA RITA DO PASSA QUATRO", "SP"): "Santa Rita do Passa Quatro",
    ("STA B D OESTE", "SP"): "Santa Bárbara d'Oeste",
    ("P PRUDENTE", "SP"): "Presidente Prudente",
    ("M DAS CRUZES", "SP"): "Mogi das Cruzes",
    ("RIB PRETO", "SP"): "Ribeirão Preto",
    ("SAO PAULA", "SP"): "São Paulo",
    ("SAO PAULLO", "SP"): "São Paulo",
    ("SAO CARLOS SP", "SP"): "São Carlos",
    ("DIVINOLANDIA SAO PAULO", "SP"): "Divinolândia",
    ("ITIBAIA", "SP"): "Atibaia",
    ("BOITUBA", "SP"): "Boituva",
    ("BOTUPORANGA", "SP"): "Votuporanga",
    ("JACARE", "SP"): "Jacareí",
    ("LOUREIRA", "SP"): "Louveira",
    ("LUIZ ANTONIO", "SP"): "Luís Antônio",
    ("TAUBAE", "SP"): "Taubaté",
    ("B HORIZONTE", "MG"): "Belo Horizonte",
    ("BELO H", "MG"): "Belo Horizonte",
    ("C LAFAYETE", "MG"): "Conselheiro Lafaiete",
    ("IGARAPI", "MG"): "Igarapé",
    ("ITABIRIRO", "MG"): "Itabirito",
    ("MARTINS CAMPOS", "MG"): "Martinho Campos",
    ("R DE JANEIRO", "RJ"): "Rio de Janeiro",
    ("RIO DE JANEIO", "RJ"): "Rio de Janeiro",
    ("RIO JANEIRO", "RJ"): "Rio de Janeiro",
    ("REZENDE", "RJ"): "Resende",
    ("B J DO ITABAPOANA", "RJ"): "Bom Jesus do Itabapoana",
    ("F WESTPHALEN", "RS"): "Frederico Westphalen",
    ("J DOS GUARARAPES", "PE"): "Jaboatão dos Guararapes",
    ("J DOS G", "PE"): "Jaboatão dos Guararapes",
    ("JABOATAO", "PE"): "Jaboatão dos Guararapes",
    ("JABOATAO DOS G", "PE"): "Jaboatão dos Guararapes",
    ("JOBOATAO DOS GUARARAPES", "PE"): "Jaboatão dos Guararapes",
    ("C DE STO AGOSTINHO", "PE"): "Cabo de Santo Agostinho",
    ("CAMPINA G", "PB"): "Campina Grande",
    ("S G DO AMARANTE", "CE"): "São Gonçalo do Amarante",
    ("FORTALEZA CE", "CE"): "Fortaleza",
    ("AP DE GOIANIA", "GO"): "Aparecida de Goiânia",
    ("S L DE MONTES BELOS", "GO"): "São Luís de Montes Belos",
    ("CURITIBA PR", "PR"): "Curitiba",
    ("CUIRITIBA", "PR"): "Curitiba",
    ("GUARAPUANA", "PR"): "Guarapuava",
    ("FLORIANOOPOLIS", "SC"): "Florianópolis",
    ("CAMPO GRANDE MS", "MS"): "Campo Grande",
    ("DOURADOS MS", "MS"): "Dourados",
    ("BARRA DE SAO FCO", "ES"): "Barra de São Francisco",
    ("JAGURE", "ES"): "Jaguaré",
    ("VENDA DO IMIGRANTE", "ES"): "Venda Nova do Imigrante",
    ("S R NONATO", "PI"): "São Raimundo Nonato",
    ("SAO LUIZ", "MA"): "São Luís",
    ("MALHADOS", "SE"): "Malhador",
    ("SAO CRISTOVAO SERGIPE", "SE"): "São Cristóvão",
    ("U DOS PALMARES", "AL"): "União dos Palmares",
    ("PORTO TROMBETAS", "PA"): "Oriximiná",   # distrito de Oriximiná
    # as mesmas coisas nas listas da Jacob Palis, da Elon Lages Lima e do TM²
    ("SAO BERNARDO", "SP"): "São Bernardo do Campo",
    ("GUARUHOS", "SP"): "Guarulhos",
    ("JUNDIA I", "SP"): "Jundiaí",
    ("BONFIM PAULISTA", "SP"): "Ribeirão Preto",   # distrito de Ribeirão Preto
    ("BELO HORIZANTE", "MG"): "Belo Horizonte",
    ("FORALEZA", "CE"): "Fortaleza",
    ("FOZ DE IGUACU", "PR"): "Foz do Iguaçu",
    ("JAGUARA DO SUL", "SC"): "Jaraguá do Sul",
    ("LIMONEIRO DE ANADIA", "AL"): "Limoeiro de Anadia",
    ("PASTOS BRONS", "MA"): "Pastos Bons",
    # e nas da OMM; a cidade certa é a da mesma escola nas outras listas
    ("BEO HORIZONTE", "MG"): "Belo Horizonte",
    ("CACHEIRA DE MINAS", "MG"): "Cachoeira de Minas",
    ("CANOA", "MG"): "Canaã",
    ("CARMO DO PARNAIBA", "MG"): "Carmo do Paranaíba",
    ("CIDADE NOVA", "MG"): "Belo Horizonte",   # bairro
    ("DORES DE TURVO", "MG"): "Dores do Turvo",
    ("INHOPIM", "MG"): "Inhapim",
    ("ITAIATUBA", "MG"): "Ituiutaba",
    ("ITUIUTUBA", "MG"): "Ituiutaba",
    ("LEMOS", "MG"): "Passos",
    ("MACHADO MINEIRO", "MG"): "Águas Vermelhas",   # distrito
    ("MUZOMBINHO", "MG"): "Muzambinho",
    ("PASSATEMPO", "MG"): "Passa Tempo",
    ("SANTA RITA DE SAPUCAI", "MG"): "Santa Rita do Sapucaí",
    ("SAO GONCALO DE SAPUCAI", "MG"): "São Gonçalo do Sapucaí",
    ("SAO JOAO DE NEPOMUCENO", "MG"): "São João Nepomuceno",
    ("SAO LORENCO", "MG"): "São Lourenço",
    ("VARGINA", "MG"): "Varginha",
    ("VESPACIANO", "MG"): "Vespasiano",
    ("VISCONDE DE RIO BRANCO", "MG"): "Visconde do Rio Branco",
}


def municipio_atual(municipio: str | None, uf: str | None) -> str | None:
    """Nome atual do município (NOMES_ATUAIS; Brasília no DF), ou o próprio nome quando não há o que trocar.

    >>> municipio_atual("S. J. dos Campos", "SP")
    'São José dos Campos'
    >>> municipio_atual("Taguatinga", "DF")
    'Brasília'
    >>> municipio_atual("Natal", "RN")
    'Natal'
    """
    if not municipio or not uf:
        return municipio
    if uf == "DF":
        return DISTRITO_FEDERAL
    return NOMES_ATUAIS.get((normalizar(municipio), uf), municipio)
