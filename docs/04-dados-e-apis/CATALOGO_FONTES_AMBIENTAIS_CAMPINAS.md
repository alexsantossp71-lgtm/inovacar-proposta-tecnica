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
- Conteúdo declarado: área em hectares por classe de cobertura/uso para biomas, estados e municípios; série 1985–2025.
- Licença/atribuição: os materiais oficiais recentes da Coleção 11 consultados declaram Creative Commons CC-BY e exigem citação da fonte; não confirmam explicitamente a versão 4.0 para este arquivo XLSX específico. Não registrar CC BY 4.0 como licença definitivamente verificada do arquivo candidato.
- **Arquivo candidato identificado:** `MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY.zip` (ZIP contendo XLSX), com link de download direto do Google Drive: https://drive.usercontent.google.com/download?confirm=t&export=download&id=1otOqymHuixvkRGVl65zTTNyfaHo46Gqk
- A referência para nome, formato e link é o catálogo intermediário BBSIA/ENAP: https://bancobrasileiro.ia.br/fundacao/7d76e021-bbe6-4b85-aef1-abb43dcfbcf8 (consulta em 17/12/2026). O próprio catálogo ressalva que o arquivo está hospedado no Google Drive, não em URL estável do site MapBiomas, e que as páginas de licença/termos estavam indisponíveis (404). Tratar o link como pista pública de aquisição, não como comprovação independente de autenticidade, estabilidade ou licença do arquivo.
- **Limite de validação:** a URL foi localizada, mas a transferência e a integridade do arquivo ainda não foram verificadas. O script `prototype/car-acesso/scripts/obter_estatisticas_mapbiomas.py` foi integrado para baixar com limites de segurança, calcular SHA-256 e inspecionar a estrutura XLSX; sua integração no código não significa que o arquivo tenha sido efetivamente obtido ou validado. Não afirmar que os dados foram importados.

Para o BI municipal de Campinas, esta tabela tende a ser mais leve e prática do que baixar o GeoTIFF nacional. Após obter o arquivo, registrar URL efetiva, data, versão, tamanho e SHA-256; validar o código IBGE 3509502, nomes/identificadores de classe e ano, unidades e esquema. Se a tabela vier desagregada por bioma, agregar somente depois de verificar a chave e evitar somar linhas duplicadas. As estatísticas municipais não identificam imóveis rurais individuais nem substituem o raster para cruzamentos por perímetro.

MapBiomas é classificação temática por pixel, não perímetro cadastral, delimitação de APP/RL, nem prova de infração ambiental. A comparação com temas do CAR deve ser apresentada como cruzamento indicativo, nunca como certificação automática.

## Estados de implementação

| Fonte | Estado no catálogo | Estado de ingestão |
|---|---|---|
| SICAR — temas ambientais | Referência pública cadastrada | Pendente de download, validação e carga |
| MapBiomas Coleção 11 — raster 30 m | Asset e GeoTIFF anual catalogados | Pendente de captura, recorte, validação e carga |
| MapBiomas Coleção 11 — estatísticas municipais | Produto oficial listado; arquivo candidato e link Google Drive identificados via catálogo intermediário BBSIA/ENAP; licença do XLSX específico ainda requer confirmação | Script de aquisição/inspeção integrado; captura real, integridade, esquema, código IBGE e carga no BI pendentes |
| IBGE — distritos 2022 | Fonte oficial catalogada; importação testada em PostGIS temporário | A presença em banco temporário não comprova carga no Supabase de produção |

## Licença e atribuição\n\nOs materiais oficiais recentes da Coleção 11 consultados declaram uso público, aberto e gratuito sob Creative Commons CC-BY, com citação obrigatória da fonte. Para o arquivo XLSX municipal específico, a versão exata da licença ainda deve ser confirmada no próprio arquivo ou em página oficial vigente; não presumir CC BY 4.0 apenas com base em catálogos intermediários. Cada captura deve preservar a atribuição exigida e registrar a versão efetivamente baixada.\n\n## Critérios para liberar uma camada no aplicativo

- Cobertura de Campinas comprovada com limite territorial oficial.
- Arquivo íntegro e esquema documentado.
- Proveniência, versão, data de captura e licença registradas.
- Geometrias/raster válidos e CRS conhecido.
- Testes de API e consulta espacial aprovados.
- Interface distingue dado declarado, dado classificado por satélite e referência estatística.
- Nenhum resultado é apresentado como validação jurídica ou ambiental oficial.
