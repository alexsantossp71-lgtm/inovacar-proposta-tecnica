# Fontes públicas e metodologia de validação territorial — Campinas

**Atualização:** 16/12/2026  
**Projeto:** InovaCAR / CAR Acesso  
**Política de pesquisa:** utilizar somente dados, documentos, serviços e arquivos já publicados e acessíveis diretamente pela internet. Não enviar e-mails, protocolos, pedidos de acesso, formulários ou solicitações a órgãos públicos.

## 1. Objetivo

Manter uma trilha reproduzível das fontes públicas que podem sustentar a referência territorial de Campinas, sem confundir:

- malha estatística do IBGE;
- limites administrativos definidos em lei;
- camadas municipais de gestão e planejamento;
- polígonos acadêmicos ou históricos;
- geometria declaratória dos imóveis do CAR.

Uma camada só pode ser habilitada como filtro territorial de imóveis quando sua origem, vigência, fundamento e geometria estiverem suficientemente demonstrados por documentos públicos verificáveis.

## 2. Fontes públicas identificadas

### 2.1 IBGE — malha distrital do Censo 2022

- Release e arquivo utilizado: [ibge-distritos-sp-censo-2022-v1](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/ibge-distritos-sp-censo-2022-v1).
- Arquivo: `SP_distritos_CD2022.gpkg`.
- Camada: `SP_distritos_CD2022`.
- SRID: 4674 — SIRGAS 2000.
- Estado de São Paulo: 1.160 feições.
- Campinas (código IBGE 3509502): sete códigos distritais de referência — 05, 10, 15, 20, 25, 30 e 35.
- SHA-256: `128ebbe89dee6252a9366e49e40680a7e858c9cbd795b4a0ea79b8bca7ed867b`.

A camada é adequada para referência estatística do Censo 2022. Ela não é, por si só, prova de que os polígonos correspondem à descrição legal municipal vigente.

Documentação técnica do projeto: [REFERENCIA_DISTRITAL_IBGE_CAMPINAS.md](./REFERENCIA_DISTRITAL_IBGE_CAMPINAS.md).

### 2.2 Prefeitura de Campinas — catálogo público de metadados espaciais

- [Serviço de consulta de metadados espaciais](https://portal-adm.campinas.sp.gov.br/servico/consultar-metadados-espaciais).
- [Catálogo de metadados geoespaciais](https://campinas.sp.gov.br/sites/metadadosgeoespaciais).

O catálogo é a primeira fonte a consultar para localizar camadas municipais publicadas, seus metadados, data, projeção, origem e método. A disponibilidade de arquivos para download varia por conjunto. A existência de uma camada no catálogo não equivale automaticamente à sua homologação como limite distrital legal.

### 2.3 Prefeitura — tutorial público de acesso a dados espaciais

- [Tutorial QGIS da Prefeitura](https://portal-adm.campinas.sp.gov.br/node/139132).
- [Pacote público do tutorial](https://portal-adm.campinas.sp.gov.br/sites/default/files/secretarias/arquivos-avulsos/142/2026/03/27-164049/Tutorial%20de%20Acesso%20%C3%A0s%20Camadas_atual.zip).

O tutorial descreve conexões e serviços espaciais municipais. Ele não publica credenciais irrestritas para bancos que exijam autenticação. O InovaCAR deve consumir somente endpoints e arquivos cujo acesso público esteja efetivamente disponível, sem tentar contornar controles de acesso.

### 2.4 Unicamp — inventário cartográfico histórico

- [Monografia de 2019: Cartografia e território — análise da disponibilidade e qualidade da cartografia básica existente no município de Campinas (SP)](https://www.ige.unicamp.br/geoget/wp-content/uploads/sites/58/2024/06/Bordignon_IsabelaMagalhaes_2019_TCC.pdf).

O trabalho descreve a camada histórica “Administrações Regionais e distritos”, com 18 feições, além de uma entrada separada denominada “Distritos”, descrita como base de 1996 editada em 2014. O documento registra limitações e defasagem cartográfica. É uma pista para identificar a proveniência de dados históricos, não uma validação atual.

### 2.5 Legislação municipal e tramitação legislativa publicada

- [Lei Municipal 15.058/2015 — criação do Distrito de Campo Grande: notícia oficial da Câmara sobre sanção e publicação](https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais).
- [PL 140/2015 — Campo Grande, texto integral](https://sagl.campinas.sp.leg.br/media/sapl/public/materialegislativa/2015/301248/301248_texto_integral.pdf).
- [PL 141/2015 — Ouro Verde, texto integral](https://sagl.campinas.sp.leg.br/media/sapl/public/materialegislativa/2015/301254/301254_texto_integral.pdf).
- [TRE-SP, Resolução 312/2014](https://www.tre-sp.jus.br/legislacao/compilada/resolucoes-tre-sp/2014/resolucao-no-312-de-3-de-julho-de-2014).
- [Diário Oficial de Campinas, edição de 06/12/2019, pauta legislativa](https://portal-adm.campinas.sp.gov.br/sites/default/files/publicacoes-dom/dom/1129767572.pdf#page=52).
- [Câmara de Campinas, notícia de 09/12/2019 sobre votação final dos PLs 118/2019 e 103/2019](https://www.campinas.sp.leg.br/comunicacao/noticias/2019/dezembro/acao-afirmativa-camara-aprova-em-votacao-final-criacao-de-cotas-para-negros-em-concursos-publicos-de-campinas).

As fontes públicas consultadas confirmam a criação dos distritos Campo Grande e Ouro Verde em 2015 e a aprovação legislativa, em segunda discussão, dos projetos de alteração de perímetro em 2019. Nesta revisão, não foram localizados os números das leis resultantes dos projetos de 2019 nem os respectivos textos finais publicados. Não se deve presumir sanção, veto ou vigência com base apenas na notícia de votação.

### 2.6 IGC-SP — competência institucional e serviço publicado

- [IGC-SP — serviços](https://www.igc.sp.gov.br/habit_igc/servicos).

A página pública descreve a atuação do Instituto Geográfico e Cartográfico na delimitação de distritos e a relação com leis e mapas oficiais. A referência reforça a necessidade de distinguir descrição textual, mapa técnico e geometria efetivamente validada.

## 3. Resultado da verificação atual

| Elemento | Situação | Uso permitido no InovaCAR |
|---|---|---|
| IBGE Censo 2022 | Arquivo público validado e carregado | Referência estatística, não filtro legal |
| Leis de criação de 2015 | Identificadas em fontes públicas | Contexto jurídico e proveniência |
| Alterações legislativas de 2019 | Votação final documentada; texto legal final não localizado | Não reconstruir geometria por inferência |
| Camada municipal atual homologada | Não identificada nas fontes acessadas | Não habilitar filtro distrital |
| Camada histórica municipal | Descrita em estudo de 2019, sem vigência atual demonstrada | Comparação exploratória, não filtro |
| Mapa/memorial original do IGC | Referenciado em documentos públicos, arquivo cartográfico não localizado | Não reconstruir limites por aproximação |

## 4. Procedimento de pesquisa exclusivamente pública

1. Consultar o catálogo municipal e identificar camadas publicadas com metadados, data, projeção, escala, responsável e método.
2. Verificar se o arquivo ou serviço pode ser acessado diretamente sem autenticação especial ou autorização individual.
3. Registrar URL exata, data de acesso, licença/termos, hash do arquivo, camada, campos, CRS e versão.
4. Ler a legislação e os anexos efetivamente publicados; não usar notícia como substituto do texto normativo.
5. Comparar geometrias somente quando os dois arquivos forem obtidos de fontes públicas identificadas.
6. Produzir métricas geométricas em CRS projetado apropriado, mantendo relatório de divergências e limitações.
7. Manter a camada bloqueada para filtro de imóveis até existir evidência pública suficiente da validade legal e cartográfica.
8. Registrar também fontes indisponíveis, links quebrados e limitações de acesso, sem presumir que estejam globalmente fora do ar.

## 5. Critérios técnicos para eventual validação

Quando uma camada municipal oficial e publicamente acessível for encontrada, a comparação deverá registrar:

- órgão produtor e custodiante identificados na própria fonte;
- ato legal e versão aplicável;
- data de referência e data de publicação;
- sistema de referência, escala/resolução e método;
- integridade do arquivo e SHA-256;
- validade geométrica, geometrias vazias, sobreposições e lacunas;
- área, interseção sobre união (IoU), diferença simétrica e distância de Hausdorff;
- divergências por distrito e limitações de precisão;
- testes de consulta espacial e revisão independente.

Métricas geométricas não substituem fundamento legal nem homologação. O comparador do projeto deve continuar classificando resultados como métricas pendentes de validação de autoridade e revisão legal.

## 6. Regras de segurança vigentes

1. A malha IBGE 2022 permanece como referência estatística.
2. A API mantém `validated_for_current_municipal_law=false` e `usable_as_property_search_filter=false`.
3. A interface não pode chamar os polígonos do IBGE de limites legais municipais vigentes.
4. Não inferir distrito por bairro, CEP, proximidade visual ou camada histórica sem validação.
5. Não publicar BI por distrito como se a cobertura legal estivesse completa.
6. Não enviar e-mails, protocolos, formulários ou pedidos de informação. A pesquisa deste projeto utiliza exclusivamente materiais públicos já publicados e acessíveis diretamente.

## 7. Histórico de decisões

- 15/12/2026: identificadas fontes legislativas públicas de 2015 e 2019; mantido o bloqueio do filtro distrital.
- 16/12/2026: política de pesquisa pública exclusiva explicitada; removidos modelos de solicitação externa do repositório.
