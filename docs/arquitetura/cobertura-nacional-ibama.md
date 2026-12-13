# Cobertura nacional de perímetros CAR via IBAMA

## Objetivo

Selecionar automaticamente a camada estadual do serviço CAR_NACIONAL do IBAMA a partir do município informado. O usuário não escolhe base, camada ou tabela.

## Resolução geográfica

- A aplicação consulta a API oficial de localidades do IBGE para resolver o nome exato do município e obter a sigla da UF.
- A comparação do nome ignora acentos e diferenças entre maiúsculas/minúsculas.
- A resolução só prossegue quando o nome aponta para uma única UF. Municípios homônimos ou resposta incompleta falham de forma fechada; a aplicação não assume São Paulo.
- O adaptador mapeia as 27 camadas estaduais publicadas pelo serviço CAR_NACIONAL do IBAMA.
- A consulta ArcGIS é feita na camada estadual identificada, filtrada pelo município.
- O fallback SICAR WFS legado só é tentado para São Paulo. Nunca é usado para mascarar falha de outra UF com dados paulistas.

## Camadas do serviço

| UF | ID | UF | ID | UF | ID |
|---|---:|---|---:|---|---:|
| TO | 0 | SP | 1 | SE | 2 |
| SC | 3 | RS | 4 | RR | 5 |
| RO | 6 | RN | 7 | RJ | 8 |
| PR | 9 | PI | 10 | PE | 11 |
| PB | 12 | PA | 13 | MT | 14 |
| MS | 15 | MG | 16 | MA | 17 |
| GO | 18 | ES | 19 | DF | 20 |
| CE | 21 | BA | 22 | AP | 23 |
| AM | 24 | AL | 25 | AC | 26 |

Fonte: catálogo REST do serviço CAR_NACIONAL do IBAMA. A disponibilidade de uma camada no catálogo não substitui o teste de cobertura, atualização, completude e qualidade de seus registros.

## Validação de integração realizada

Em ambiente de desenvolvimento, com chamadas reais à API do IBGE e ao serviço ArcGIS do IBAMA, foi feita consulta de uma feição por município:

| Município | UF resolvida | Camada | Registros correspondentes | Feições retornadas |
|---|---|---|---:|---:|
| Campinas | SP | car_publico_sp_a | 5.410 | 1 |
| Curitiba | PR | car_publico_pr_a | 143 | 1 |
| Belo Horizonte | MG | car_publico_mg_a | 25 | 1 |
| Rio de Janeiro | RJ | car_publico_rj_a | 586 | 1 |

Os totais são resultados da fonte no momento do teste, não estatísticas permanentes.

## Segurança e interpretação

- A consulta usa TLS com validação de certificado.
- Valores textuais usados em filtros são escapados; os identificadores de camada vêm do mapa interno de UF.
- Município homônimo/ambíguo não é resolvido por aproximação.
- O código CAR e a geometria são declarações cadastrais; não comprovam domínio, matrícula, posse, regularidade fundiária ou conformidade ambiental.
- O campo num_area_imovel é preservado como valor bruto (declared_area_source_value) e sua unidade não é certificada neste conector. Não apresentar esse valor como hectares nem executar filtro por hectares sem validação documental da unidade.
- A disponibilidade das 27 camadas no serviço não prova que todas as UFs passaram por smoke test. Até aqui foram testadas quatro UFs.

## Limites ainda existentes

- A paginação completa dos perímetros e a agregação estatística no servidor ainda precisam ser implementadas.
- O retorno atual limita a primeira página a 100 feições.
- Os critérios espaciais de APP, hidrografia, vegetação, Reserva Legal e distâncias ainda precisam de executores validados por fonte.
- A experiência de mapa/hover/clique/dashboard ainda exige E2E visual com navegador após implantação.
