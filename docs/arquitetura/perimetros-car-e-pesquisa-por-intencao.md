# Perímetros do CAR e pesquisa territorial por intenção

## Objetivo

A pesquisa começa pela pergunta do usuário. O InovaCAR descobre as fontes compatíveis, consulta os perímetros declarados do SICAR e cruza esses imóveis com as feições temáticas já carregadas no PostGIS.

O usuário não escolhe arquivos, tabelas ou camadas.

## Fonte dos perímetros

O SICAR mantém uma consulta pública de geosserviços. A documentação oficial do Governo Federal identifica o SICAR como fonte de dados abertos do CAR e informa que os serviços geoespaciais permitem obter os polígonos de delimitação dos imóveis, área declarada, situação cadastral, município e estado.

- Consulta pública e downloads: https://consulta.car.gov.br/
- Geosserviços do CAR: https://consultapublica.car.gov.br/publico/geoservicos/index
- Endpoint WFS usado pelo adaptador: https://geoserver.car.gov.br/geoserver/sicar/wfs
- Camada estadual piloto: `sicar:sicar_imoveis_sp`.
- O GeoServer publica camadas estaduais separadas para as 27 UFs; o roteamento nacional ainda não foi implementado. A UF precisa ser conhecida antes de escolher a camada.

A camada e os campos WFS foram identificados em documentação técnica pública de integração com o GeoServer. Antes de ampliar a cobertura ou declarar o conector estável, a equipe deve repetir GetCapabilities e DescribeFeatureType no serviço vivo. Não se deve assumir que o esquema permanecerá imutável.

## Contrato do adaptador

Arquivo: `app/sicar_wfs.py`

- Consulta somente a camada estadual de São Paulo no piloto.
- Exige município como filtro obrigatório; nunca baixa a camada estadual inteira.
- Usa WFS 2.0.0, GeoJSON e `srsName=EPSG:4326`.
- Paginação limitada a 100 feições por chamada.
- Ordenação inicial pela área declarada decrescente.
- Filtros aceitos: município, situação declarada AT/PE/SU/CA e área declarada maior/menor que um valor em hectares.
- Usa parâmetros URL codificados, escape de literais CQL, User-Agent identificável e timeout.
- Mantém a validação TLS padrão do Python. Não desabilitar verificação de certificado para contornar eventual problema do servidor.
- A camada estadual publica `geo_area_imovel` em CRS nativo SIRGAS 2000 (EPSG:4674); a resposta solicitada em EPSG:4326 deve ser conferida no smoke test ao vivo.
- Se a fonte estiver indisponível, o sistema informa a falha e não apresenta feições temáticas como se fossem perímetros.

## Cruzamento com os temas locais

O backend consulta os conjuntos espaciais locais no PostGIS pelo município. Quando os perímetros SICAR retornam códigos CAR, as feições temáticas são limitadas aos mesmos códigos.

A consolidação do perfil é feita por `cod_imovel` e inclui:
- geometria do perímetro declarado SICAR;
- área declarada e situação, quando fornecidas pela fonte;
- temas encontrados nos conjuntos locais;
- arquivos/fontes que sustentam cada evidência;
- quantidade de feições temáticas relacionadas.

Não se somam áreas de APP, Reserva Legal, vegetação ou hidrografia, pois essas feições podem se sobrepor. A área declarada do CAR é exibida separadamente da área calculada geometricamente.

## Semântica e limites

- O perímetro SICAR é uma geometria declarada no cadastro; não é título de propriedade, certificação fundiária nem prova de posse.
- Cadastros podem se sobrepor. A interface deve mostrar cada código CAR e não descartar silenciosamente sobreposições.
- A situação AT/PE/SU/CA é declaratória e não equivale a uma análise de regularidade ambiental.
- A área do campo `area` é área declarada do imóvel, não a área temática `num_area`.
- Distância a rios, percentual de vegetação e interseções complexas continuam indisponíveis até que seus métodos e fontes estejam cobertos por testes geoespaciais.
- O piloto cobre a camada de São Paulo. Não direcionar consultas de outros estados para essa camada.

## Testes

- `tests/test_sicar_wfs.py` testa construção de filtros, escaping, limites, parsing GeoJSON e normalização da resposta sem depender da internet.
- `tests/sicar_live_smoke.py` e `.github/workflows/sicar-wfs-live.yml` executam GetCapabilities e uma consulta pequena de Campinas, com TLS verificado. A rotina é separada dos testes unitários e também roda semanalmente ou manualmente.
- A rotina confirma a presença da camada, GeoJSON, código CAR e geometria; ainda é necessário inspecionar `DescribeFeatureType` ao ampliar o conector para outras UFs.
- Não declarar o conector validado em produção até executar uma consulta real de Campinas, comparar contagem, geometria, CRS e atributos, e registrar data/hora da coleta.

## Próximas etapas

1. Aguardar o smoke test ao vivo do GitHub Actions e registrar sua evidência; depois comparar o comportamento no ambiente Vercel.
2. Testar Campinas: total de registros, amostra de geometrias e situação/área.
3. Implementar paginação da lista de perímetros e agrupamento de sobreposições no mapa.
4. Implementar filtros espaciais entre perímetro e hidrografia/APP/vegetação com SRID e unidade controlados.
5. Adicionar outras UFs por roteamento explícito e teste de município/UF.
6. Registrar versão, data de extração, origem e hash/identificador da consulta nos resultados.

## Referências

- Governo Federal, SICAR — finalidade, bases e APIs: https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar
- MMA, Nota Explicativa da Metodologia — descreve a obtenção de perímetros SICAR, atributos declarados e cuidados na interpretação de sobreposições: https://www.gov.br/mma/pt-br/assuntos/controle-ao-desmatamento-queimadas-e-ordenamento-ambiental-territorial/controle-do-desmatamento-1/NotaExplicativaManualdeCreditoRural_MMA_02_02_2026.pdf
- Consulta Pública CAR: https://consulta.car.gov.br/
- Catálogo oficial Conecta GOV — API SICAR Imóvel e dicionário de atributos cadastrais: https://www.gov.br/conecta/catalogo/apis/sicar-imovel
- Inspeção técnica pública do WFS e das camadas estaduais (referência auxiliar, não substitui a verificação no serviço vivo): https://github.com/leandromet/camposcope/blob/main/doc/05-sicar-geoserver.md
