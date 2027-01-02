# Validação da coleta da OBMEP Estadual

Esta validação foi feita sobre o banco SQLite produzido pelo workflow de validação, no commit `fe672ee5d96af7e8585a737f597376a85cf21b09`.

## Premiações coletadas

| Edição | Premiações | UFs cobertas | Níveis | Redes | Fontes oficiais |
|---|---:|---:|---:|---:|---:|
| 2023 | 26.239 | 27 | 3 | 2 | 162 |
| 2024 | 26.352 | 27 | 3 | 2 | 162 |
| 2025 | 26.914 | 27 | 3 | 2 | 162 |
| 2026 | 26.206 | 27 | 3 | 2 | 162 |
| **Total** | **105.711** | **27** | **3** | **2** | **648** |

As 27 UFs correspondem aos 26 estados e ao Distrito Federal. Cada edição foi coletada a partir de 162 fontes (27 UFs × 3 níveis × 2 redes).

## Integridade dos registros

Consultas automatizadas à tabela `premiacoes`, filtrando a competição `OBMEP-E`, encontraram, em todas as quatro edições:

- nenhum registro sem UF;
- nenhum registro sem nível;
- nenhum registro sem rede (pública/privada);
- nenhum registro sem município;
- nenhuma premiação sem escola associada;
- nenhuma medalha fora de Ouro, Prata ou Bronze;
- nenhum `aluno_n` repetido dentro da mesma edição estadual.

## Associação aos perfis

As premiações são associadas aos perfis de alunos da base unificada. Quantidade de perfis estaduais que também possuem ao menos outra premiação no banco:

| Edição | Perfis com outra premiação | Perfis com OBMEP nacional no mesmo ano |
|---|---:|---:|
| 2023 | 12.601 | 8.458 |
| 2024 | 13.099 | 8.496 |
| 2025 | 12.987 | 8.612 |
| 2026 | 12.012 | 8.473 |

A competição estadual permanece identificada separadamente como `OBMEP-E`, sem ser confundida com a competição nacional `OBMEP`.

## Testes e geração da base

- **227 testes automatizados** executados com resultado `OK`.
- A geração da base com `python build_db.py --refresh --sem-mencoes-obmep` terminou com sucesso.
- O artefato `medalhas-db-validacao-obmep-estadual` foi enviado com sucesso pelo GitHub Actions.
- As linhas do relatório do Piauí com marcador `---` foram ignoradas como linhas sem medalha; outros valores desconhecidos continuam gerando erro.

## Limites da validação

Os totais e verificações acima são consultas automatizadas à base gerada; não constituem auditoria manual, nome por nome, contra as 648 páginas oficiais. A base foi gerada com `--sem-mencoes-obmep`, conforme o modo de desenvolvimento descrito no guia do projeto. Portanto, ela valida a coleta estadual, mas não substitui a base completa de produção.

A publicação no site depende da revisão do mantenedor e da integração ao processo de deploy do projeto.
