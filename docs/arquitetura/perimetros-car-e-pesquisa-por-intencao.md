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

## Fonte alternativa IBAMA (ArcGIS REST)

Foi identificada uma camada pública hospedada no domínio do IBAMA:
- Serviço: `https://pamgia.ibama.gov.br/server/rest/services/CAR_NACIONAL/Cadastro_Ambiental_Rural__Área_Imóvel_/FeatureServer`
- Camada SP: `car_publico_sp_a` (ID 1), geometria poligonal, CRS de origem EPSG:4674.
- O serviço lista camadas estaduais para as 27 UFs; isso não significa que o roteamento nacional já esteja implementado.
- Campos observados na camada SP: `cod_imovel`, `nom_municipio`, `cod_uf`, `ind_status_imovel`, `ind_tipo_imovel`, `num_area_imovel`, `num_modulo_fiscal`, `dat_atualizacao`, `dt_carga` e `ultimo_valido`.
- A camada informa suporte a consulta, GeoJSON, paginação e limite de até 2.000 registros por resposta. O adaptador limita cada chamada a 100.
- A inspeção de metadados não substitui uma consulta real de Campinas. A rede disponível nesta sessão não permitiu validar a resposta de dados ao vivo.

Arquivo: `app/sicar_arcgis.py`. É a primeira fonte tentada; o WFS SICAR permanece como fallback. Ambos mantêm TLS/certificados verificados.

## Contrato do adaptador WFS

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

## Segurança na ausência de perímetro

A execução agora falha de forma fechada: se ArcGIS e WFS não fornecerem perímetros, a API retorna `perimeter_source_unavailable` e `results: null`. Feições temáticas isoladas não são exibidas como se fossem imóveis. Esse comportamento evita falsos resultados e mapas enganosos.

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

- `tests/test_sicar_wfs.py` testa construção de filtros, escaping, limites, parsing GeoJSON e normalização da resposta sem depender da internet.\n- `tests/test_sicar_arcgis.py` testa filtros ArcGIS, mapeamento de atributos, GeoJSON e TLS verificado.\n- `tests/test_search_fail_closed.py` garante que falhas simultâneas nas fontes de perímetro não produzam falsos imóveis.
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
- IBAMA, FeatureServer nacional de perímetros CAR: https://pamgia.ibama.gov.br/server/rest/services/CAR_NACIONAL/Cadastro_Ambiental_Rural__Área_Imóvel_/FeatureServer\n- Consulta Pública CAR: https://consulta.car.gov.br/
- Catálogo oficial Conecta GOV — API SICAR Imóvel e dicionário de atributos cadastrais: https://www.gov.br/conecta/catalogo/apis/sicar-imovel
- Inspeção técnica pública do WFS e das camadas estaduais (referência auxiliar, não substitui a verificação no serviço vivo): https://github.com/leandromet/camposcope/blob/main/doc/05-sicar-geoserver.md


## Interface de resultados: mapa, perfil e BI

A interface principal apresenta, após uma pesquisa executada:
- Mapa Leaflet com os perímetros CAR em estilo próprio e feições temáticas separadas.
- Tooltip de hover com código CAR, município, área declarada e situação quando disponíveis.
- Clique no polígono abre o perfil territorial, com atributos, temas, fontes e ressalvas.
- Dashboard da pesquisa com contagem de imóveis carregados, total informado pela fonte quando disponível, soma/média de áreas declaradas, distribuição por situação, faixas de área e município.
- Barras do BI podem destacar no mapa os registros da categoria selecionada; a ação de limpar seleção restaura a visualização.

**Limite estatístico atual:** a busca carrega até 100 perímetros por resposta. A contagem total do serviço ArcGIS é solicitada separadamente; médias, somas e distribuições são calculadas apenas sobre os perfis carregados. A interface identifica esse escopo e não extrapola estatísticas parciais para o universo completo. Paginação e agregações integrais no servidor são necessárias antes de chamar o BI de consolidado para todos os resultados.


## Evidência de consulta real em Vercel — 13/12/2026

O endpoint diagnóstico `GET /api/v1/search/source-health?municipality=Campinas` foi executado na prévia Vercel e respondeu HTTP 200:
- Fonte: IBAMA ArcGIS REST, camada `car_publico_sp_a`.
- Contagem informada pela fonte: **5.410 registros** para Campinas.
- Amostra retornada: 1 feição com geometria do tipo Polygon.
- Atributos mínimos `cod_imovel`, `municipio` e `uf`: presentes.
- CRS solicitado e devolvido: EPSG:4326.

O diagnóstico não expõe código CAR e comprova conectividade, contagem e existência de uma geometria de amostra no runtime Vercel. Ele **não substitui** o POST completo de pesquisa nem valida visualmente hover, clique, perfil e BI. O total de 5.410 é o resultado do filtro municipal no serviço; não deve ser interpretado como total de imóveis que atendem a outros critérios adicionais.
