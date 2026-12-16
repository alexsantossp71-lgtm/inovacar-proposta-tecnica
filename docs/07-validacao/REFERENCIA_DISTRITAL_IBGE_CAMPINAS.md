# Referência distrital IBGE — Campinas (Censo 2022)

## Fontes oficiais confirmadas

O diretório oficial do IBGE publica o arquivo `SP_distritos_CD2022.gpkg`, em GeoPackage, com tamanho de aproximadamente 18 MB e data de modificação de 14/11/2024:

- Download: https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/SP_distritos_CD2022.gpkg
- Diretório: https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/
- Espelho oficial FTP (fallback automático): https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/distritos/gpkg/UF/SP/SP_distritos_CD2022.gpkg
- Cópia de trabalho no GitHub Release do projeto (último fallback): https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/download/ibge-distritos-sp-censo-2022-v1/SP_distritos_CD2022.gpkg
- SHA-256 esperado para a cópia do Release: `128ebbe89dee6252a9366e49e40680a7e858c9cbd795b4a0ea79b8bca7ed867b`.
- Página de produto do IBGE: https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/26565-grade-estatistica.html

A documentação do produto lista os campos `CD_MUN`, `NM_MUN`, `CD_DIST` e `NM_DIST`. O IBGE define distritos como unidades administrativas internas aos municípios, criadas, alteradas ou extintas por legislação municipal, observada a legislação estadual. A malha estatística de 2022 é uma referência da Base Territorial do Censo e a documentação alerta que forma, geocodificação e nomenclatura podem ser preliminares e sofrer atualização.

## Identificadores de Campinas observados nos documentos de setor do Censo 2022

A conferência dos documentos cartográficos oficiais do Censo 2022 identificou sete códigos distritais em Campinas: 05, 10, 15, 20, 25, 30 e 35. A lista anterior com quatro códigos estava incompleta.

| Distrito | Código distrital | Geocódigo composto usado pela aplicação |
|---|---:|---|
| Campinas (distrito-sede) | `05` | `350950205` |
| Barão Geraldo | `10` | `350950210` |
| Joaquim Egídio | `15` | `350950215` |
| Nova Aparecida | `20` | `350950220` |
| Sousas / Souzas | `25` | `350950225` |
| Ouro Verde | `30` | `350950230` |
| Campo Grande | `35` | `350950235` |

Evidência oficial adicional para Campinas, distrito 05: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095020500/MSU/350950205002682/A3_350950205002682_MSU.pdf

Evidências oficiais consultadas:

- Barão Geraldo, distrito 10: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095021000/MSU/350950210000101/d_350950210000101.pdf
- Joaquim Egídio, distrito 15: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_urbanos_estatisticos/SP/campinas_3509502/350950215/campinas_350950215_joaquim_egidio_15_mue_a2.pdf
- Nova Aparecida, distrito 20: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095022000/MSU/350950220000002/d_350950220000002.pdf
- Sousas, distrito 25: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095022500/MSU/350950225000044/d_350950225000044.pdf
- Ouro Verde, distrito 30: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095023000/MSU/350950230000009/d_350950230000009.pdf
- Campo Grande, distrito 35: https://geoftp.ibge.gov.br/cartas_e_mapas/mapas_para_fins_de_levantamentos_estatisticos/censo_demografico_2022/mapas_e_descritivos_de_setores_censitarios/SP/3509502/35095023500/MSU/350950235000141/d_350950235000141.pdf

O material cartográfico do IBGE também usa a grafia histórica `Souzas` em alguns documentos; a aplicação trata ambas as grafias como aliases do mesmo código 25 e preserva o nome original retornado pela fonte.

## Importação reproduzível

No diretório `prototype/car-acesso`, executar:

```powershell
python -m app.import_ibge_districts --check-only
python -m app.import_ibge_districts
```

A rotina tenta nesta ordem: GeoFTP do IBGE, espelho oficial FTP e, por último, o anexo do GitHub Release do projeto. Para o Release, exige o SHA-256 publicado e fixado no código. A URL efetivamente usada e o hash calculado são preservados no resultado. O arquivo temporário mantém a extensão `.gpkg`, e a cópia anterior é preservada até concluir a validação. A rotina verifica a integridade SQLite/GeoPackage, identifica a camada com os três campos e geometria e exige que Campinas (código IBGE `3509502`) contenha os sete códigos distritais 05, 10, 15, 20, 25, 30 e 35 com nomes compatíveis. A rotina importa somente a camada encontrada.

Após a ingestão local, o identificador impresso pelo comando pode ser migrado para PostGIS:

```powershell
python -m app.migrate_postgis --dataset <dataset_id> --skip-prepare
```

O workflow GitHub Actions também baixa o arquivo real do Release, verifica SHA-256 e executa `--check-only` em Python 3.12 e 3.13 antes da suíte automatizada. A API de referência passa a responder em `GET /api/v1/territory/campinas/districts` quando o conjunto estiver migrado.

## Validação do arquivo real — 15/12/2026

O asset do Release `ibge-distritos-sp-censo-2022-v1` foi baixado pelo GitHub Actions e passou pelas verificações reais:

- Tamanho: 19.050.496 bytes.
- SHA-256: `128ebbe89dee6252a9366e49e40680a7e858c9cbd795b4a0ea79b8bca7ed867b`.
- Camada: `SP_distritos_CD2022`.
- SRID declarado: `4674` (SIRGAS 2000).
- Total da camada paulista: 1.160 feições.
- O CI ampliado agora exige os sete códigos 05, 10, 15, 20, 25, 30 e 35; a execução #583 concluiu as etapas de validação, importação/API e suíte em Python 3.12 e 3.13 com sucesso.
- Migração de teste: 1.160 feições publicadas no PostGIS temporário, 1.160 geometrias não nulas e 0 geometrias inválidas.
- A API de teste do novo workflow valida a presença dos sete códigos distritais de Campinas.

Os testes de importação, migração PostGIS, consulta da API e suíte de testes do projeto passaram em Python 3.12 e 3.13 (GitHub Actions, execução #541).

**Escopo dessa validação:** o banco PostGIS usado pelo CI é temporário e é destruído ao fim do job. Isso valida o processo de ponta a ponta, mas não significa que os dados já estejam carregados no banco persistente Supabase/Vercel.

## Carga no PostGIS persistente — 15/12/2026

A camada foi carregada no PostgreSQL/PostGIS persistente configurado para o CAR Acesso, usando o workflow isolado `.github/workflows/car-acesso-import-ibge-districts.yml` (GitHub Actions, execução #1).

- Dataset publicado: `sp_distritos_cd2022_sp_distritos_cd2022`.
- Versão da fonte: `Censo Demográfico 2022 · malha distrital por UF · SP`.
- Total publicado: 1.160 feições.
- Geometrias não nulas: 1.160.
- Geometrias inválidas: 0.
- SRID gravado: 4674.
- Índice espacial GiST: presente.
- Verificação pós-migração: aprovada.
- Consulta da API na execução #583: validação automatizada ampliada para os sete códigos distritais.

O workflow foi limitado a esse dataset_id. Antes da escrita, verifica se já existe um conjunto com o mesmo identificador; só aceita uma versão existente quando SHA-256, origem, versão, contagem de linhas e feições coincidem exatamente. Se os metadados não coincidirem, aborta sem substituir o conjunto. Nenhum outro conjunto CAR foi solicitado para migração ou substituição nesta execução.

A execução #543 da suíte geral também passou em Python 3.12 e 3.13.

## Investigação da referência municipal — 15/12/2026

### Fontes da Prefeitura identificadas

A Prefeitura mantém o serviço público **Consultar Metadados Espaciais**, administrado pela Secretaria Municipal de Planejamento e Desenvolvimento Urbano (SMPDU). O catálogo permite consultar gratuitamente a descrição, data, projeção, origem e método de construção das camadas; os downloads em SHP são liberados gradualmente, conforme o tratamento de cada conjunto.

- Serviço: https://portal-adm.campinas.sp.gov.br/servico/consultar-metadados-espaciais
- Catálogo: https://campinas.sp.gov.br/sites/metadadosgeoespaciais
- Contatos SMPDU informados no serviço: (19) 2116-0854 e (19) 2116-0112.

A Prefeitura também publicou, em 27/03/2026, um pacote de tutorial QGIS que documenta o acesso ao banco espacial `gis_municipal` e a serviços WMS. O tutorial informa que as permissões de acesso às camadas variam conforme o usuário. A configuração de conexão não fornece credenciais públicas para leitura irrestrita do banco.

- Tutorial: https://portal-adm.campinas.sp.gov.br/node/139132
- ZIP: https://portal-adm.campinas.sp.gov.br/sites/default/files/secretarias/arquivos-avulsos/142/2026/03/27-164049/Tutorial%20de%20Acesso%20%C3%A0s%20Camadas_atual.zip

### Camadas históricas identificadas

A monografia de 2019 **“Cartografia e território: análise da disponibilidade e qualidade da cartografia básica existente no município de Campinas (SP)”**, da Unicamp, descreve duas referências distintas no catálogo histórico municipal:

1. **“Administrações Regionais e distritos”** — tabela `deplan.orcamento_participativo`, do banco `gis_municipal`, responsável indicado SEPLURB/DEPLAN. A especificação é poligonal, SIRGAS 2000 / UTM 23S (EPSG:31983), com 18 feições e atributos `CR`, `DESCRICAO`, `Shape_Length` e `Shape_Area`. A monografia lista, entre as 18 áreas, os códigos:
   - `BG` — Barão Geraldo;
   - `JE` — Joaquim Egídio;
   - `SO` — Sousas;
   - `NA` — Nova Aparecida;
   - `CG` — Campo Grande;
   - `OV` — Ouro Verde.

   Os outros códigos numéricos da tabela identificam áreas de Administrações Regionais. Portanto, não se deve interpretar todas as 18 feições como distritos legais. A monografia avaliou esse conjunto como utilizável para a gestão municipal em 2019, mas também registrou defasagem cartográfica e ausência, à época, de plano de atualização.

2. **“Distritos”** — uma entrada separada do catálogo histórico, descrita como base de 1996, com edição em 2014, responsabilidade SEPLURB/DEPLAN e acesso restrito à DIDC. A descrição também enumera Sousas, Joaquim Egídio, Barão Geraldo, Nova Aparecida, Campo Grande e Ouro Verde.

Essas referências ajudam a localizar o cadastro e a interpretar seus campos, mas não comprovam a vigência atual dos polígonos nem que as seis áreas correspondam integralmente a distritos administrativos definidos em lei. Não foram obtidos os vetores originais nem uma declaração atual da Prefeitura que homologasse a camada.

Referência: https://www.ige.unicamp.br/geoget/wp-content/uploads/sites/58/2024/06/Bordignon_IsabelaMagalhaes_2019_TCC.pdf

### Resultado da investigação

Até esta revisão não foi obtida uma camada municipal atual, com fonte, responsável, data de referência e fundamento legal suficientes para homologar os limites dos sete distritos. O cadastro IBGE 2022 permanece carregado e consultável como referência estatística, mas a validação legal continua bloqueada.

### Comparador geométrico preparado

Foi acrescentada a ferramenta `app.compare_district_boundaries`, que compara a malha do IBGE com um GeoPackage municipal fornecido pelo responsável pela fonte. Ela exige campos de código distrital comparáveis e calcula, para os códigos 10, 15, 20, 25, 30 e 35 (os seis distritos não-sede com correspondência nominal na camada municipal histórica):

- área IBGE e área municipal em hectares;
- variação percentual de área;
- interseção sobre união (IoU);
- área da diferença simétrica e sua proporção sobre a união;
- distância de Hausdorff em metros.

As métricas são calculadas em SIRGAS 2000 / UTM 23S (EPSG:31983). O relatório inclui SHA-256, camada, campos, SRID e nomes das fontes. O status é sempre `metrics_only_pending_authority_and_legal_review`; não existe limiar automático que aprove a geometria ou habilite filtro de imóveis.

Exemplo de execução, após receber uma camada municipal autorizada:

```powershell
python -m app.compare_district_boundaries `
  --ibge-arquivo ".\data\originais\ibge\SP_distritos_CD2022.gpkg" `
  --municipal-arquivo "C:\dados\campinas\limites_distritais_municipais.gpkg" `
  --municipal-camada "<nome_da_camada>" `
  --municipal-campo-codigo "<campo_codigo_distrito>" `
  --municipal-campo-nome "<campo_nome_distrito>" `
  --saida ".\relatorios\comparacao_distritos_campinas.json"
```

A ferramenta aceita um arquivo JSON de mapeamento explícito quando os códigos municipais não são numéricos. Para testar a estrutura histórica acima, o mapeamento nominal esperado para os seis distritos não-sede é `{"BG":"10","JE":"15","NA":"20","SO":"25","OV":"30","CG":"35"}`; isso é apenas uma correspondência de identificadores, não uma declaração de equivalência jurídica. A ferramenta não corrige automaticamente geometrias inválidas, não infere autoridade da fonte e não substitui análise jurídica. O resultado deve ser revisado com a Prefeitura e associado ao ato normativo que estabelece os limites vigentes.

## Limites de uso

A rota retorna polígonos de referência estatística de 2022, dissolve partes com o mesmo código distrital e informa cobertura incompleta quando algum dos sete códigos (05, 10, 15, 20, 25, 30 ou 35) não for encontrado. A resposta marca explicitamente:

- `authority_status = statistical_reference_only`
- `usable_as_property_search_filter = false`
- `validated_for_current_municipal_law = false`

Portanto, a PR não implementa ainda o recorte de imóveis por distrito. Antes disso, é preciso confrontar as feições do Censo 2022 com a legislação municipal vigente e com a camada oficial municipal correspondente, registrar a análise de divergências e aprovar a referência territorial para uso operacional.


## Atualização da legislação dos distritos — 15/12/2026

A pesquisa na Câmara Municipal, no Diário Oficial e no Instituto Geográfico e Cartográfico (IGC) confirmou que os limites de Campo Grande e Ouro Verde não devem ser avaliados somente pelo texto original de 2015. O IGC informa que a delimitação de divisas distritais é definida pelo Instituto e que a Prefeitura deve encaminhar cópia da lei que cria o distrito e define suas divisas. O Instituto também informa que a definição da linha de divisa considera a legislação e os mapas oficiais. Isso reforça a necessidade de obter o estudo cartográfico original e a revisão recomendada em 2019 antes de homologar polígonos.

- **Lei Municipal 15.058/2015 — Campo Grande:** cria o distrito e descreve suas divisas com Ouro Verde e Campinas.
- **Lei Municipal 15.059/2015 — Ouro Verde:** cria o distrito e descreve suas divisas com Campo Grande e Campinas.
- Em 2019, o Executivo apresentou o **PL 118/19 (Processo 230.003)** para alterar os incisos I e II do art. 1º da Lei 15.058/2015, por recomendação do IGC e para corrigir a descrição do perímetro de Campo Grande.
- Também apresentou o **PL 103/19 (Processo 229.826)** para alterar os incisos I e II do art. 1º da Lei 15.059/2015, acrescentando pontos de referência na linha divisória entre Ouro Verde e Campo Grande.
- A Câmara publicou que ambos foram aprovados em segunda discussão em dezembro de 2019. A notícia de aprovação não é, por si só, o texto legal promulgado. Até localizar a publicação dos atos sancionados/promulgados e seus anexos cartográficos, não registrar número de lei alteradora nem considerar o perímetro legal integralmente reconstruído.

Fontes:
- IGC-SP, serviço oficial “Criação de Distrito” (procedimento, atribuição de delimitação e base em legislação/mapas oficiais): https://www.igc.sp.gov.br/habit_igc/servicos
- Câmara Municipal, notícia de 11/09/2015 sobre as Leis 15.058/2015 e 15.059/2015: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais
- Diário Oficial de 06/12/2019, pauta de segunda votação dos PLs 118/19 e 103/19: https://portal-adm.campinas.sp.gov.br/sites/default/files/publicacoes-dom/dom/1129767572.pdf
- Câmara Municipal, aprovação final em 09/12/2019: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/dezembro/acao-afirmativa-camara-aprova-em-votacao-final-criacao-de-cotas-para-negros-em-concursos-publicos-de-campinas
- Câmara Municipal, primeira votação e justificativa técnica do PL 118/19 e PL 103/19: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/agosto/camara-aprova-em-votacao-final-projeto-de-lei-que-torna-obrigatoria-a-apresentacao-de-carteira-de-vacinacao-no-ato-da-matricula-em-escolas-e-determina-que-ausencia-de-vacinas-devera-ser-comunicada-ao-conselho-tutelar

**Conclusão operacional:** a existência dos sete distritos está documentada para referência territorial do Censo 2022. A delimitação legal atual de Campo Grande e Ouro Verde requer localizar os atos finais de 2019 e os estudos/mapas do IGC que lhes dão suporte. Não habilitar filtro cadastral de imóveis até essa conferência.


### Estudo cartográfico original do IGC: pista documental

O texto integral do PL 141/2015 (Ouro Verde), disponível no sistema legislativo da Câmara, afirma que o mapa de delimitação dos distritos de Ouro Verde e Campo Grande foi elaborado pelo IGC a pedido da Comissão de Estudos e que essa delimitação integrou a proposta para discussão pública. O documento também associa a criação ao plebiscito de 2014. Isso identifica o mapa como peça técnica primária a recuperar, mas o PDF do projeto consultado não contém o anexo cartográfico em seu conteúdo textual recuperado.

- PL 141/2015, texto integral no SAPL: https://sagl.campinas.sp.leg.br/media/sapl/public/materialegislativa/2015/301254/301254_texto_integral.pdf
- Trechos relevantes: justificativa sobre o mapa do IGC e sua incorporação à proposta (páginas indicadas no PDF).
- IGC-SP: https://www.igc.sp.gov.br/habit_igc/servicos

**Pendência específica:** localizar no SAPL os anexos cartográficos do PL 141/2015 e do projeto de criação de Campo Grande, além dos textos finais promulgados para os PLs 118/19 e 103/19. A aprovação em segunda discussão foi confirmada, mas não equivale à prova da sanção, promulgação e publicação dos atos alteradores. Até que esses documentos sejam obtidos, não converter a malha IBGE em limite legal nem habilitar filtro de imóveis por distrito.


### Verificação adicional das leis e tramitação — 15/12/2026

A pesquisa adicional permite separar com mais precisão três níveis de evidência:

1. **Leis originais sancionadas e publicadas:** a Câmara confirma que as Leis Municipais 15.058/2015 (Campo Grande) e 15.059/2015 (Ouro Verde) foram sancionadas e publicadas no Diário Oficial em 11/09/2015. O texto publicado descreve as divisas com referências ao rio Capivari, divisor Quilombo-Capivari, Rodovia dos Bandeirantes (SP-348), Rodovia Santos Dumont (SP-075) e rio Capivari-Mirim. Ambas vinculam a abrangência geográfica ao estudo do IGC.
2. **Projetos de alteração aprovados:** a Câmara registra expressamente como **APROVADOS**, em segunda discussão e votação em 09/12/2019, o PL 118/19 (Processo 230.003), para corrigir a descrição do perímetro de Campo Grande por recomendação do IGC, e o PL 103/19 (Processo 229.826), para acrescentar pontos de referência à linha divisória entre Ouro Verde e Campo Grande.
3. **Promulgação/publicação das alterações:** nas fontes consultadas nesta revisão, ainda não foi localizado o texto de lei sancionado/promulgado correspondente a cada PL, com número da lei alteradora e publicação no Diário Oficial. Portanto, não afirmar que as alterações de 2019 entraram em vigor somente com base na notícia da aprovação parlamentar. A tramitação final está comprovada; a etapa posterior de sanção/publicação continua sem documento primário localizado.

A notícia oficial da Câmara de 09/12/2019 é especialmente relevante porque informa a aprovação dos dois projetos, mas seu texto trata também de outro projeto (PLC de cotas) que seguiria para sanção. Não transferir essa informação sobre o PLC para os PLs distritais.

Fontes adicionais:
- Câmara Municipal, confirmação da sanção e publicação das Leis 15.058/2015 e 15.059/2015, com descrição das divisas: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais
- Diário Oficial de 11/09/2015, texto integral das duas leis: https://www.escavador.com/diarios/4224344/DOMCPS-SP/P/2015-09-11?page=1
- Câmara Municipal, pauta da segunda votação de 09/12/2019 e resultado APROVADO dos dois PLs: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/dezembro/acao-afirmativa-camara-aprova-em-votacao-final-criacao-de-cotas-para-negros-em-concursos-publicos-de-campinas
- Câmara Municipal, primeira votação dos PLs em agosto de 2019: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/agosto/camara-aprova-em-votacao-final-projeto-de-lei-que-torna-obrigatoria-a-apresentacao-de-carteira-de-vacinacao-no-ato-da-matricula-em-escolas-e-determina-que-ausencia-de-vacinas-devera-ser-comunicada-ao-conselho-tutelar

**Implicação para a implementação:** não reconstruir o polígono legal atual apenas a partir das descrições resumidas de 2015. Primeiro obter o mapa/estudo IGC que integra a base legal, depois recuperar os textos finais publicados dos PLs 118/19 e 103/19 e seus anexos ou memoriais. Só então comparar com a malha IBGE 2022 e com eventual vetor municipal homologado.


### Rastreio do processo eleitoral e identificação do PL de Campo Grande — 15/12/2026

A pesquisa localizou a referência oficial do TRE-SP que identifica o processo eleitoral que contém os estudos preparatórios do plebiscito:

- **TRE-SP, Resolução nº 312, de 03/07/2014:** regulamenta a consulta plebiscitária sobre a elevação das regiões de Ouro Verde e Campo Grande a distritos administrativos de Campinas. Nos considerandos, identifica expressamente os estudos dos autos do **Protocolizado nº 65.427/2012**, correspondente à **Petição nº 285-44.2012.6.26.0000, Classe 24**. Fonte: https://www.tre-sp.jus.br/legislacao/compilada/resolucoes-tre-sp/2014/resolucao-no-312-de-3-de-julho-de-2014
- A Câmara já havia informado que o estudo técnico do IGC sobre a delimitação perimétrica foi anexado à PET 28544. A combinação dessas duas referências identifica o processo judicial correto para solicitar/consultar a peça cartográfica original. Fonte: https://www.campinas.sp.leg.br/comunicacao/noticias/2016/maio/direito-consolidado-subprefeitura-do-distrito-do-ouro-verde-criado-no-ano-passado-por-lei-do-vereador-rafa-zimbaldi-e-aberta-e-oferece-servicos-a-230-mil
- **Projeto de Campo Grande identificado:** a Câmara registra que a criação de Campo Grande tramitou como **PL 140/15, Processo nº 218.621**; Ouro Verde tramitou como **PL 141/15, Processo nº 218.622**. Fonte: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/agosto/agora-e-pra-valer-apos-quatro-anos-de-luta-distritos-do-ouro-verde-e-campo-grande-sao-aprovados-na-camara-e-sairao-no-papel-para-beneficiar-quase-500-mil-pessoas
- O texto integral do PL 141/15 confirma a referência ao estudo do IGC e à Petição 285-44.2012.6.26.0000. O arquivo recuperado é o texto integral textual do projeto; não foi localizado nele o mapa anexado. Fonte: https://sagl.campinas.sp.leg.br/media/sapl/public/materialegislativa/2015/301254/301254_texto_integral.pdf

**Resultado desta etapa:** agora estão identificados os números processuais exatos para buscar o anexo cartográfico no TRE-SP (Protocolizado 65.427/2012; Petição 285-44.2012.6.26.0000) e o projeto de criação de Campo Grande no SAPL (PL 140/15; Processo 218.621). A Resolução TRE-SP nº 312/2014 comprova a referência aos estudos do processo, mas não substitui o mapa nem comprova, por si só, que o anexo está publicamente disponível. Permanecem pendentes a recuperação do mapa/estudo IGC, o acesso aos documentos completos do PL 140/15 e os atos finais publicados dos PLs 118/19 e 103/19.


### Situação legislativa dos ajustes de perímetro de 2019 — verificação adicional

Foi localizada a publicação oficial da pauta da **76ª Reunião Ordinária**, realizada em 09/12/2019, no Diário Oficial de 06/12/2019. Ela identifica os dois projetos como matérias de autoria do Prefeito Municipal e os inclui para segunda discussão e votação:
- PL 118/19, Processo 230.003: alteração dos incisos I e II do art. 1º da Lei 15.058/2015 (Distrito de Campo Grande).
- PL 103/19, Processo 229.826: alteração dos incisos I e II do art. 1º da Lei 15.059/2015 (Distrito de Ouro Verde).
Fonte: Diário Oficial de Campinas, edição nº 12.221, 06/12/2019, pauta da 76ª Reunião Ordinária, PDF https://portal-adm.campinas.sp.gov.br/sites/default/files/publicacoes-dom/dom/1129767572.pdf (trecho também indexado em https://www.escavador.com/diarios/4224344/DOMCPS-SP/P/2019-12-06).

A notícia oficial da Câmara publicada em 09/12/2019 registra expressamente **APROVADO** para ambos os projetos na segunda discussão e votação. Ela explica que o PL 118/19 corrige a descrição do perímetro de Campo Grande por recomendação do IGC e que o PL 103/19 acrescenta pontos de referência à linha divisória entre Ouro Verde e Campo Grande. Fonte: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/dezembro/acao-afirmativa-camara-aprova-em-votacao-final-criacao-de-cotas-para-negros-em-concursos-publicos-de-campinas

**Conclusão probatória:** a aprovação final dos dois projetos pela Câmara está confirmada. A pauta oficial, sozinha, comprova apenas inclusão na ordem do dia; a notícia posterior da Câmara comprova o resultado aprovado. Nenhuma dessas duas fontes, porém, é o ato de sanção/promulgação ou a publicação da lei resultante. A notícia da mesma data esclarece que o PLC de cotas, objeto principal da matéria, seguiria para sanção; essa frase não deve ser generalizada aos PLs distritais. Até a localização dos atos finais correspondentes, não registrar número de lei, sanção, promulgação ou vigência dos ajustes de perímetro como confirmados.

### Identificação dos projetos originais de criação — Campo Grande e Ouro Verde

A Câmara Municipal confirma que a criação de Campo Grande tramitou pelo **PL 140/15, Processo 218.621**, e Ouro Verde pelo **PL 141/15, Processo 218.622**. Ambos foram aprovados em segunda discussão na 43ª Reunião Ordinária de 05/08/2015. Fonte: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/agosto/agora-e-pra-valer-apos-quatro-anos-de-luta-distritos-do-ouro-verde-e-campo-grande-sao-aprovados-na-camara-e-sairao-no-papel-para-beneficiar-quase-500-mil-pessoas

O texto integral recuperado do PL 141/15 identifica o Protocolo 218622 e menciona expressamente o estudo do IGC. O texto integral do PL 140/15 e seus anexos cartográficos ainda não foram recuperados. A Resolução TRE-SP 312/2014 continua sendo a referência para o processo eleitoral de origem (Protocolizado 65.427/2012; Petição 285-44.2012.6.26.0000), mas o mapa/estudo cartográfico não foi obtido nesta etapa.


### Recuperação do texto integral do PL 140/15 — Campo Grande

Foi localizado o PDF integral oficial do **PL 140/15**, Protocolo 218621, no SAPL da Câmara:
https://sagl.campinas.sp.leg.br/media/sapl/public/materialegislativa/2015/301248/301248_texto_integral.pdf

O documento confirma a referência ao estudo do IGC, descreve as divisas originalmente propostas e registra a homologação do plebiscito de 05/10/2014. A localização do texto integral fecha a lacuna documental anterior quanto ao projeto de criação de Campo Grande. O PDF recuperado não comprova, no texto extraído, a presença do mapa técnico anexado; a cartografia original do IGC ainda precisa ser recuperada separadamente.

A notícia da Câmara de 11/09/2015 confirma que as Leis 15.058/2015 (Campo Grande) e 15.059/2015 (Ouro Verde) foram sancionadas e publicadas no Diário Oficial naquela data. Fonte: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais

**Atualização da conclusão:** os textos originais de criação dos dois distritos estão agora identificados e recuperados. Isso não resolve a pendência dos ajustes de perímetro aprovados em 2019: seus atos de sanção/promulgação e publicação ainda não foram localizados. Não presumir que a aprovação legislativa, por si só, alterou o texto legal vigente.


### Atualização de evidências legislativas e busca documental — 15/12/2026

A consulta adicional confirmou, em fontes oficiais da Câmara, a sequência de tramitação dos dois projetos de correção de perímetro:

- **PL 118/2019 — Processo 230.003 (Campo Grande):** a pauta publicada em 06/12/2019 o incluiu para segunda discussão e votação. A justificativa divulgada pela Câmara diz que a proposta, de autoria do Prefeito, corrigiria a descrição do perímetro por recomendação do IGC. Em 09/12/2019, a Câmara publicou o resultado **APROVADO**.
- **PL 103/2019 — Processo 229.826 (Ouro Verde):** a mesma pauta o incluiu para segunda discussão e votação. A justificativa diz que a proposta acrescentaria pontos de referência à linha demarcatória entre Ouro Verde e Campo Grande. Em 09/12/2019, a Câmara publicou o resultado **APROVADO**.
- A primeira votação também aparece em notícias oficiais da Câmara de agosto de 2019, para os dois projetos.

Fontes primárias:
- Pauta oficial do Diário Oficial de Campinas de 06/12/2019, edição nº 12.221, página 52: https://portal-adm.campinas.sp.gov.br/sites/default/files/publicacoes-dom/dom/1129767572.pdf#page=52
- Resultado oficial da segunda votação, 09/12/2019: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/dezembro/acao-afirmativa-camara-aprova-em-votacao-final-criacao-de-cotas-para-negros-em-concursos-publicos-de-campinas
- Primeira votação do PL 118/19, 21/08/2019: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/agosto/camara-aprova-em-votacao-final-projeto-de-lei-que-torna-obrigatoria-a-apresentacao-de-carteira-de-vacinacao-no-ato-da-matricula-em-escolas-e-determina-que-ausencia-de-vacinas-devera-ser-comunicada-ao-conselho-tutelar
- Primeira votação do PL 103/19, 21/08/2019: https://www.campinas.sp.leg.br/comunicacao/noticias/2019/agosto/camara-aprova-em-primeira-votacao-a-lei-do-puxadinho-e-o-envio-obrigatorio-de-relatorio-de-multas-da-emdec-ao-legislativo

A pauta de 06/12/2019 comprova a inclusão na ordem do dia; a notícia de 09/12/2019 comprova o resultado aprovado. **Nenhuma dessas peças é o ato de sanção/promulgação ou a publicação da lei alteradora.** Não foi atribuído número de lei às alterações. Uma consulta à edição do Diário Oficial de 11/12/2019 localizou outros atos, mas não foi considerada prova suficiente de inexistência das leis alteradoras em edições posteriores ou páginas não examinadas. A busca pelo texto final deve continuar no SAPL e no acervo integral do Diário Oficial.

A Resolução TRE-SP nº 312/2014 identifica os estudos do Protocolizado 65.427/2012, Petição 285-44.2012.6.26.0000, Classe 24. A Câmara confirmou em notícia oficial que a petição foi acompanhada do estudo técnico do IGC relativo à delimitação perimétrica:
- TRE-SP: https://www.tre-sp.jus.br/legislacao/compilada/resolucoes-tre-sp/2014/resolucao-no-312-de-3-de-julho-de-2014
- Câmara, cronologia e anexos da PET 28544: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/agosto/autor-das-leis-que-criam-os-distritos-do-ouro-verde-e-campo-grande-presidente-rafa-zimbaldi-visita-as-obras-das-futuras-subprefeituras

A descrição divulgada pela Câmara na data da publicação das leis de 2015 registra a divisa Campo Grande–Ouro Verde começando no Rio Capivari, na foz do Córrego da Ponte dos Gonçalves, seguindo pelo rio até a Rodovia dos Bandeirantes. O texto legal publicado em diário oficial contém redação resumida diferente. Essa diferença é mais uma razão para obter o mapa e o memorial do IGC, sem tentar reconstruir a geometria somente por paráfrase jornalística:
- Câmara, descrição divulgada em 11/09/2015: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais
- Texto das leis no Diário Oficial de 11/09/2015: https://www.escavador.com/diarios/4224344/DOMCPS-SP/P/2015-09-11?page=1

**Estado probatório atualizado:** existência e aprovação final dos PLs 118/19 e 103/19 estão confirmadas; sanção/publicação dos atos resultantes, números das leis alteradoras, anexos cartográficos de 2015/2019 e arquivo original do estudo IGC continuam pendentes. A malha IBGE 2022 continua exclusivamente como referência estatística. Não habilitar filtro de imóveis por distrito.
