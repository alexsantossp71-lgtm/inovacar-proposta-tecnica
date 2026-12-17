# Catálogo de fontes ambientais públicas — Campinas

## Objetivo

Documentar as fontes públicas que podem enriquecer as consultas do CAR-Acesso. O catálogo técnico da API registra referências e adaptadores; **não significa que os arquivos já tenham sido baixados, validados ou importados para o PostGIS de produção**.

## SICAR / Consulta Pública

- Portal oficial: https://consulta.car.gov.br/
- Downloads e geosserviços: https://consulta.car.gov.br/geoservices
- Sobre o serviço, acesso a dados estruturados e geosserviços: https://consulta.car.gov.br/about
- Frequência de atualização declarada pelo portal: mensal.
- Temas relevantes: APP, Reserva Legal, vegetação nativa, área consolidada, uso restrito, pousio e servidão administrativa.

### Regras de ingestão

1. Obter os arquivos municipais/estaduais pelo portal público, sem solicitar dados a titulares.
2. Registrar URL efetiva do arquivo, data de captura, versão/data de referência, licença/termos de uso, tamanho e SHA-256.
3. Validar integridade do GeoPackage, camadas, esquema, CRS, geometrias inválidas/vazias e cobertura territorial de Campinas.
4. Confirmar que o código do imóvel CAR permite relacionar o tema ao perímetro correspondente; não relacionar apenas por proximidade espacial.
5. Importar somente após validação, preservando a fonte e a semântica declaratória do tema.

Os temas ambientais do CAR são informações declaradas no cadastro. Não comprovam domínio, posse, conformidade legal ou validação pelo órgão ambiental.

## MapBiomas — Cobertura e Uso da Terra, Coleção 11

- Produto oficial: https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/
- Catálogo de assets: https://brasil.mapbiomas.org/downloads/assets-no-google-earth-engine/
- Asset público GEE: `projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3`
- GeoTIFF anual público (modelo de URL): `https://storage.googleapis.com/mapbiomas-public/initiatives/brasil/collection11/lulc/coverage/brazil_coverage/brazil_coverage-col11_{year}.tif`
- Coleção 11: série 1985–2025; resolução nominal de 30 m.
- A página do produto informa o link direto do GeoTIFF anual; a página geral de downloads também informa que a função genérica de download está temporariamente suspensa. A integração deve validar o link anual exato antes de cada captura, sem depender da interface genérica.

### Estratégia técnica

O GeoTIFF anual é uma alternativa pública ao Earth Engine e não exige conta GEE para o download. Como o arquivo disponibilizado é nacional, a integração ainda precisa:

1. verificar disponibilidade, tamanho e integridade do arquivo anual;
2. obter uma geometria oficial e completa de Campinas para o recorte;
3. recortar e reprojetar apenas quando necessário, preservando resolução e valores de classe;
4. validar CRS, transform, resolução, NoData, bandas e legenda da coleção;
5. publicar estatísticas por classe e ano, identificando claramente a origem e a resolução.

O asset GEE permanece como alternativa para recortes em nuvem; seu uso operacional requer conta/projeto GEE. Não assumir que o GeoTIFF foi baixado ou incorporado até que a execução e os metadados sejam comprovados.

### Estatísticas municipais oficiais

- Catálogo oficial: https://brasil.mapbiomas.org/downloads/estatisticas/
- Produto: Biomas, Estados e Municípios — Cobertura 30m, Coleção 11.
- Conteúdo: área em hectares por classe de cobertura/uso e ano, com série 1985–2025.

Para o BI municipal de Campinas, esta tabela é uma fonte mais leve e prática do que baixar o GeoTIFF nacional. A ingestão deve validar o código IBGE 3509502, os nomes/identificadores de classe e ano, unidades e versão do arquivo. Se a tabela vier desagregada por bioma, agregar somente depois de verificar a chave e evitar somar linhas duplicadas. As estatísticas municipais não identificam imóveis rurais individuais nem substituem o raster para cruzamentos por perímetro.

MapBiomas é classificação temática por pixel, não perímetro cadastral, delimitação de APP/RL, nem prova de infração ambiental. A comparação com temas do CAR deve ser apresentada como cruzamento indicativo, nunca como certificação automática.

## Estados de implementação

| Fonte | Estado no catálogo | Estado de ingestão |
|---|---|---|
| SICAR — temas ambientais | Referência pública cadastrada | Pendente de download, validação e carga |
| MapBiomas Coleção 11 — raster 30 m | Asset e GeoTIFF anual catalogados | Pendente de captura, recorte, validação e carga |
| MapBiomas Coleção 11 — estatísticas municipais | Catálogo oficial de tabelas por município, classe e ano | Pendente de download, validação do código IBGE e carga para BI |
| IBGE — distritos 2022 | Fonte oficial catalogada; importação testada em PostGIS temporário | A presença em banco temporário não comprova carga no Supabase de produção |

## Critérios para liberar uma camada no aplicativo

- Cobertura de Campinas comprovada com limite territorial oficial.
- Arquivo íntegro e esquema documentado.
- Proveniência, versão, data de captura e licença registradas.
- Geometrias/raster válidos e CRS conhecido.
- Testes de API e consulta espacial aprovados.
- Interface distingue dado declarado, dado classificado por satélite e referência estatística.
- Nenhum resultado é apresentado como validação jurídica ou ambiental oficial.
