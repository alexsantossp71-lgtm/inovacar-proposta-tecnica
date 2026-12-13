# InovaCAR — Pesquisa Territorial Orientada por Intenção

**Status:** especificação arquitetural para implementação incremental  
**Produto:** InovaCAR / CAR Acesso  
**Branch:** feat/pesquisa-territorial-por-intencao  
**Data:** 2026-12-13

## 1. Decisão de produto

O usuário não escolhe arquivos, tabelas, temas ou bases de dados. Ele informa a pergunta territorial que deseja responder. O InovaCAR interpreta a intenção, identifica automaticamente as fontes adequadas, verifica se os dados e métodos necessários existem, executa os cruzamentos possíveis e apresenta no mapa os imóveis que satisfazem os critérios.

**Princípio central:** o usuário pesquisa a realidade territorial; o sistema escolhe as fontes e os procedimentos técnicos.

A escolha da fonte é responsabilidade interna do catálogo semântico e do planejador de consultas. A interface poderá mostrar as fontes usadas como transparência e evidência, mas não como etapa obrigatória de configuração.

## 2. Diagnóstico da versão atual

A aplicação já possui:
- FastAPI e API versionada;
- PostgreSQL/PostGIS como backend operacional previsto;
- catálogo de conjuntos migrados (car_datasets);
- feições com atributos JSONB e geometria PostGIS (car_features);
- índices GiST, GIN e índices para cod_imovel;
- consulta por atributos, GeoJSON, recorte espacial, relacionamento por código e exportação;
- DuckDB para preparação local dos arquivos.

Limitações que impedem a experiência pretendida:
1. A interface app/static/index.html começa por uma caixa de seleção de conjunto/camada.
2. A pesquisa exige que o usuário conheça nomes reais de colunas e valores exatos.
3. O endpoint de consulta recebe um único dataset_id; não existe planejador que descubra e combine fontes.
4. O catálogo atual contém metadados técnicos de arquivos, mas não um dicionário semântico confiável de conceitos, sinônimos, unidades, cobertura e métodos.
5. Os atributos JSONB preservam flexibilidade, mas não substituem definições semânticas nem regras de cálculo.
6. Não existe ainda um perfil integrado de imóvel que consolide evidências de diferentes conjuntos.
7. A presença de um campo ou geometria não comprova atualidade, cobertura, validade cadastral ou autorização de uso.

A versão atual é uma base técnica útil, mas ainda não implementa pesquisa territorial por intenção.

## 3. Experiência-alvo

A tela inicial deve apresentar uma pergunta principal:

> O que você deseja descobrir sobre os imóveis rurais?

Exemplos:
- “Encontre imóveis rurais com mais de 50 hectares em Campinas.”
- “Mostre imóveis a até 500 metros de cursos d'água.”
- “Localize imóveis cuja cobertura de vegetação nativa seja inferior a 30%.”
- “Encontre imóveis com sobreposição entre cadastros.”
- “Identifique áreas rurais próximas à expansão urbana.”
- “Compare imóveis semelhantes a este, mas com maior cobertura vegetal.”

O usuário poderá complementar a pergunta com localização, período, critérios ou seleção de uma região no mapa. Não deverá selecionar a base de dados.

### 3.1 Prévia antes de executar

Antes da consulta, o sistema apresenta um plano legível:
- interpretação da pergunta;
- critérios identificados;
- indicadores e respectivas definições;
- fontes disponíveis que serão consultadas;
- fontes ausentes ou indisponíveis;
- data de referência e cobertura;
- operações espaciais previstas;
- critérios que exigem confirmação do usuário.

A pessoa confirma ou ajusta a interpretação. A IA nunca deve transformar uma ambiguidade em critério silencioso.

### 3.2 Resultados

A tela de resultados deve conter:
- mapa com geometrias dos imóveis encontrados;
- total de imóveis e quantidade efetivamente avaliável;
- filtros adicionais que atualizam os resultados;
- lista paginada sincronizada com o mapa;
- perfil territorial ao selecionar um imóvel;
- critérios atendidos, não atendidos e não avaliáveis;
- evidências, fonte, data, método e limitações de cada indicador;
- exportação autorizada em CSV e GeoJSON; formatos maiores poderão ser assíncronos.

A interface não deverá exibir números demonstrativos como se fossem resultados reais. Dados de demonstração precisam ser explicitamente identificados.

## 4. Arquitetura funcional

A solução será implementada inicialmente como monólito modular FastAPI, sem introduzir microsserviços desnecessários.

### 4.1 Componentes

1. **Interpretador de intenção** — converte linguagem natural em estrutura tipada de critérios. Pode usar IA para interpretação, mas deve retornar JSON validado e não executar SQL.
2. **Catálogo semântico** — relaciona conceitos do usuário a conjuntos, campos, sinônimos, unidades, cobertura, período, licença, atualização, qualidade e métodos disponíveis.
3. **Planejador de consultas** — seleciona fontes e define operações necessárias, respeitando custo, limites, permissões e disponibilidade.
4. **Validador de capacidade** — verifica se todos os critérios podem ser avaliados com os dados existentes. Critérios sem suporte ficam como “não avaliáveis”; nunca são presumidos.
5. **Motor geoespacial** — executa interseção, distância, contenção, área, sobreposição, agregação e filtros espaciais no PostGIS.
6. **Motor de evidências** — registra proveniência de cada resultado e a explicação de inclusão/exclusão.
7. **Perfil territorial** — consolida atributos e evidências por imóvel sem apagar conflitos entre fontes.
8. **API de resultados** — entrega mapa, tabela, estatísticas, paginação e exportação.

### 4.2 Fluxo

~~~mermaid
flowchart TD
    U[Usuário descreve o que quer descobrir]
    I[Interpretador de intenção]
    P[Plano estruturado e validado]
    C[Catálogo semântico]
    V[Validador de cobertura e capacidade]
    Q[Planejador multi fonte]
    G[Motor PostGIS e regras]
    E[Motor de evidências]
    R[Mapa, lista e perfil territorial]
    U --> I --> P
    P --> C --> V
    V -->|critérios avaliáveis| Q
    V -->|lacunas e ambiguidades| U
    Q --> G --> E --> R
~~~

## 5. Contratos de dados

### 5.1 Registro semântico de fonte/campo

Cada campo utilizável deverá possuir, no mínimo:
- concept_id: identificador estável do conceito;
- dataset_id: conjunto de origem;
- field_path: coluna ou caminho JSONB real;
- label_pt_br: rótulo compreensível;
- synonyms: termos que usuários podem empregar;
- data_type: texto, número, data, booleano, geometria etc.;
- unit: unidade explícita, quando aplicável;
- definition: definição semântica;
- source_authority: órgão ou entidade responsável;
- source_date e valid_time: referência temporal conhecida;
- geographic_coverage: cobertura efetiva;
- license e usage_constraints;
- quality_status: validado, parcial, desconhecido ou indisponível;
- derivation_method: fórmula ou operação para indicadores derivados.

Não se deve inferir unidade, significado ou atualização apenas pelo nome da coluna.

### 5.2 Plano de pesquisa

Contrato conceitual, sujeito à implementação com Pydantic:

~~~json
{
  "question": "Imóveis com mais de 50 hectares e até 500 metros de cursos d'água em Campinas",
  "location": {
    "type": "municipality",
    "name": "Campinas",
    "uf": "SP"
  },
  "criteria": [
    {
      "concept": "property_area",
      "operator": "gt",
      "value": 50,
      "unit": "ha"
    },
    {
      "concept": "distance_to_hydrography",
      "operator": "lte",
      "value": 500,
      "unit": "m"
    }
  ],
  "spatial_scope": null,
  "as_of": null,
  "requires_confirmation": false
}
~~~

Esse objeto é um plano declarativo, não SQL. O backend valida cada conceito e converte apenas operações permitidas em consultas parametrizadas.

### 5.3 Evidência por imóvel e critério

Cada evidência deverá conter:
- código/identificador interno do imóvel;
- critério avaliado;
- estado: atende, não atende, não avaliável ou conflito;
- valor observado e unidade;
- fonte e conjunto de origem;
- versão/hash ou referência da fonte;
- data de captura e data de validade, se conhecidas;
- método/fórmula;
- observações e limitações.

O sistema deve distinguir “não atende” de “não há dados para avaliar”.

## 6. Regras geoespaciais e semânticas

Operações iniciais:
- área de geometria com unidade e sistema de referência explícitos;
- distância entre geometrias, usando cálculo geodésico ou projeção métrica apropriada;
- interseção e sobreposição;
- percentual de cobertura dentro da geometria do imóvel;
- recorte por município ou polígono desenhado;
- agrupamento e estatísticas por região.

Regras obrigatórias:
1. Validar SRID e tipo geométrico antes do cálculo.
2. Não calcular distâncias em graus.
3. Documentar se a distância é entre bordas, centroides ou outro referencial.
4. Definir o denominador de percentuais (área total válida do imóvel, área sem lacunas etc.).
5. Tratar geometrias inválidas, vazias e ausentes como não avaliáveis, com motivo.
6. Preservar diferenças entre geometrias e datas de fontes distintas.
7. Nunca chamar dado declaratório de verificação oficial.

## 7. Segurança da interpretação por IA

A IA poderá interpretar a pergunta, propor sinônimos, identificar ambiguidades e explicar critérios/resultados.

A IA não poderá:
- inventar campos, fontes ou valores;
- gerar e executar SQL livre;
- afirmar que um imóvel está regular/irregular sem evidência e competência institucional;
- ocultar falta de cobertura;
- transformar ausência de dado em valor zero;
- afirmar propriedade, posse ou titularidade;
- substituir validação humana em decisões administrativas.

O backend deve validar estrutura, operadores, unidades, limites e conceitos em allowlist. Consultas sempre parametrizadas. Segredos e DSNs nunca chegam ao navegador nem aos logs.

## 8. API proposta

Rotas novas, versionadas:
- GET /api/v1/semantic/catalog — conceitos pesquisáveis e cobertura.
- POST /api/v1/search/interpret — interpreta a pergunta e devolve plano, ambiguidades e critérios.
- POST /api/v1/search/preview — valida plano, fontes, cobertura e estimativa sem executar extração extensa.
- POST /api/v1/search/execute — executa consulta confirmada e devolve resultados paginados.
- GET /api/v1/search/{search_id} — recupera resultado e proveniência.
- GET /api/v1/properties/{property_id}/profile — perfil territorial integrado.
- POST /api/v1/search/{search_id}/export — exportação controlada.

Os endpoints atuais de catálogo, consulta, GeoJSON, relacionados e CSV serão mantidos durante a migração para evitar regressão. A interface nova não dependerá de seleção manual de dataset_id.

## 9. Estratégia de implementação

### Fase 0 — Fundação e inventário
- inventariar conjuntos reais disponíveis no PostGIS;
- identificar campos, geometrias, SRIDs, cobertura municipal e datas;
- medir completude e duplicidade;
- criar catálogo semântico inicial somente para conceitos comprovados;
- registrar lacunas e campos sem definição.

**Saída:** catálogo de fontes e dicionário semântico auditável.

### Fase 1 — Motor determinístico de pesquisa
- definir modelos Pydantic do plano;
- criar validador de conceitos, operadores e unidades;
- implementar planejamento multi-conjunto;
- implementar consultas por área, atributos e recorte espacial;
- retornar evidências e motivos de não avaliação;
- testes unitários e integração PostGIS.

**Saída:** API capaz de executar pesquisas estruturadas sem depender de IA.

### Fase 2 — Interface orientada por intenção
- substituir seleção obrigatória de conjunto por caixa de pergunta;
- criar prévia editável dos critérios;
- apresentar fontes e limitações em modo transparente;
- integrar mapa e lista de resultados;
- permitir selecionar região no mapa;
- abrir perfil territorial por imóvel.

**Saída:** fluxo completo de pesquisa sem o usuário escolher bases.

### Fase 3 — Interpretação assistida por IA
- integrar provedor de IA por adaptador configurável;
- exigir saída estruturada e validar com schema;
- apresentar confirmação quando houver ambiguidade;
- fallback para filtros guiados sem IA;
- testes com perguntas adversariais e critérios inexistentes.

**Saída:** linguagem natural com execução segura e explicável.

### Fase 4 — Perfil integrado e descoberta
- consolidar informações de múltiplas fontes;
- comparar versões e divergências;
- adicionar similaridade e descoberta de padrões;
- criar análises agregadas por território;
- incorporar novas fontes somente após avaliação de licença, cobertura e qualidade.

**Saída:** inteligência territorial ampliada.

## 10. Critérios de aceite

A primeira versão só será considerada concluída quando:
1. A tela inicial não exigir escolha de base ou camada.
2. Uma pergunta puder originar critérios estruturados e revisáveis.
3. O planejador selecionar automaticamente mais de uma fonte quando necessário.
4. Um conceito sem fonte/campo disponível for identificado como não avaliável, sem consulta inventada.
5. A consulta retornar imóveis e geometrias compatíveis com os critérios.
6. Cada imóvel apresentar evidência por critério, fonte, data e método.
7. Critérios espaciais usarem SRID e unidades corretos.
8. Mapa e tabela apresentarem os mesmos resultados e totais.
9. Consultas forem parametrizadas, limitadas e auditáveis.
10. Testes cobrirem resultados positivos, negativos, dados ausentes, conflito de fontes, geometrias inválidas, múltiplas fontes e limites de consulta.
11. A interface informar quando não há dados carregados, sem fabricar resultados.
12. As rotas legadas continuarem funcionando até migração controlada.

## 11. Testes de referência

**Imóveis acima de 50 ha em Campinas**
- Identificar município, área, unidade e operador.
- Localizar automaticamente a fonte cadastral que possui geometria/área.
- Retornar imóveis que atendam ao limite e mostrar evidência.

**Imóveis com vegetação nativa inferior a 30%**
- Só executar se existir fonte, período e método que definam vegetação nativa.
- Explicar o denominador e o período.
- Se não houver fonte adequada, indicar a lacuna e não retornar falsos zeros.

**Imóveis até 500 m de cursos d'água**
- Usar camada hidrográfica com cobertura e data conhecidas.
- Calcular distância em unidade métrica adequada.
- Informar se a distância considera borda ou outro referencial.

**Imóveis com conflito cadastral**
- Definir operacionalmente o conflito (por exemplo, sobreposição geométrica acima de uma tolerância).
- Apresentar evidência geométrica e tolerância.
- Não concluir irregularidade jurídica.

## 12. Relação com a infraestrutura existente

A solução deve aproveitar:
- FastAPI já implantado;
- Supabase PostgreSQL/PostGIS já provisionado;
- tabelas car_datasets e car_features;
- DuckDB e scripts de preparação/migração;
- Vercel para hospedagem da aplicação/API.

Não criar um segundo banco nem migrar toda a arquitetura sem justificativa. Antes de qualquer execução real, validar que a migração dos conjuntos Campinas foi concluída e que o catálogo PostGIS contém dados. A execução anterior do GitHub Actions foi cancelada e não comprova carga concluída.

A implantação pública exige também avaliar autenticação, cotas, proteção contra abuso, licenças, LGPD quando aplicável e governança das fontes. O protótipo não deve ser apresentado como serviço oficial do SICAR.

## 13. Entregáveis de engenharia

- catálogo semântico versionado;
- modelos Pydantic para intenção e plano;
- motor determinístico de planejamento e execução;
- rotas de interpretação, prévia e execução;
- perfil territorial e evidências;
- interface nova sem seleção de base;
- testes unitários, integração e E2E;
- documentação OpenAPI e manual de operação;
- relatório com cobertura, limitações, desempenho e evidências de testes.

**Regra de conclusão:** não marcar fase como pronta por existir código ou por a página carregar. Cada fase exige testes reproduzíveis com dados reais, métricas e registro das limitações.


## 14. Inventário verificado no ambiente de produção — 2026-12-13

Durante a preparação desta especificação, foram consultados os endpoints públicos da implantação Vercel:

- GET /api/v1/health: HTTP 200, backend PostGIS.
- GET /api/v1/postgis/health: HTTP 200, PostGIS 3.3.
- GET /api/v1/postgis/catalog: HTTP 200, catálogo com 25 conjuntos.
- GET /api/v1/export.csv?dataset_id=sp_campinas_area_pousio&limit=10: HTTP 200, CSV com registros reais de Campinas.

O catálogo retornou 25 conjuntos e 40.010 linhas somadas entre as representações. Esse total **não é quantidade de imóveis únicos**: há duplicidade de representação entre CSV e GeoPackage, além de tabelas de dicionário. O inventário inclui 8 conjuntos com geometria (18.723 feições somadas), 9 conjuntos CSV e 8 tabelas de dicionário. Há 17 arquivos-fonte representados no catálogo.

### 14.1 Temas observados

- APP;
- Área consolidada;
- Área de imóvel;
- Área de pousio;
- Hidrografia;
- Reserva Legal;
- Servidão administrativa;
- Uso restrito;
- Vegetação nativa.

### 14.2 Campos observados

Nos conjuntos temáticos aparecem campos como cod_imovel, cod_estado, municipio, nom_tema, des_condic, ind_status e num_area. O conjunto de área do imóvel também contém dat_criaca, dat_atuali, num_retific, mod_fiscal e ind_tipo. As camadas espaciais têm geometria MULTIPOLYGON e SRID 4326 no catálogo consultado.

### 14.3 Cuidados para a primeira versão semântica

- A consulta ao dicionário da camada APP confirmou que num_area representa a “Área do tema em hectares”. Esse conceito foi habilitado como área temática, nunca como área total do imóvel. O conjunto AREA_IMOVEL.csv não possui dicionário equivalente no catálogo consultado; seu campo num_area permanece sem semântica confirmada.
- O dicionário também descreve the_geom como “Geometria declarada do tema”. Portanto, as geometrias APP, Reserva Legal, vegetação, hidrografia e demais temas não podem ser tratadas automaticamente como perímetro integral do imóvel.
- A camada chamada HIDROGRAFIA foi publicada no catálogo como MULTIPOLYGON e seu dicionário descreve a geometria como declarada do tema. Não assumir que representa linhas centrais de cursos d'água nem calcular distância a rios sem validar a natureza da feição e a documentação específica.
- Os conjuntos CSV e GeoPackage podem representar o mesmo tema e compartilhar códigos. O planejador deve escolher uma representação canônica para cada operação e usar a outra como fonte complementar, evitando duplicar contagens.
- Os metadados atuais indicam licença “Pendente de confirmação”. Isso precisa ser resolvido antes de redistribuir ou expor dados em massa.
- O campo municipio permite reconhecer o recorte de Campinas nos dados consultados; a cobertura de outros municípios não deve ser presumida.
- O catálogo e uma exportação pequena foram verificados, mas isso não substitui testes POST de consulta espacial, reconciliação completa de contagens, validade geométrica e E2E com navegador.

Esse inventário permite iniciar a Fase 0 com dados reais. O primeiro dicionário semântico deve ser conservador: identidade do imóvel, município/UF, tema, condição/situação e datas só quando a semântica for confirmada. Indicadores derivados de vegetação, APP, hidrografia e percentuais devem aguardar validação dos significados, unidades, geometria e denominadores.


### 14.4 Dicionário de origem consultado

A exportação da tabela sp_campinas_app_dicionario foi validada em produção e retornou:
- cod_imovel: número de inscrição no Cadastro Ambiental Rural;
- cod_estado: unidade da federação;
- municipio: município do cadastro;
- nom_tema: nome do tema que compõe o cadastro;
- des_condic: condição do cadastro no fluxo de análise pelo órgão competente;
- ind_status: AT (Ativo), PE (Pendente), SU (Suspenso), CA (Cancelado);
- num_area: área do tema em hectares;
- the_geom: geometria declarada do tema.

Essa confirmação foi incorporada ao primeiro catálogo semântico: área temática em hectares é pesquisável apenas nos conjuntos temáticos que efetivamente possuem o campo. A semântica de área total do imóvel não é inferida a partir desse campo.

**Lacuna estrutural prioritária:** no inventário atual não foi identificado um conjunto espacial cujo dicionário confirme que a geometria representa o perímetro integral do imóvel rural. As geometrias temáticas permitem mapear APP, Reserva Legal, vegetação e outros temas, mas não devem ser desenhadas como limites do imóvel. Para cumprir a experiência completa de “mostrar no mapa os imóveis”, será necessário obter e validar a camada de perímetro dos imóveis ou uma fonte oficial equivalente, com licença e cobertura confirmadas.
