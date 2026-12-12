# Plano de conclusão e evolução do InovaCAR — CAR Acesso

**Projeto:** InovaCAR — Desafio 3  
**Componente:** CAR Acesso  
**Data da avaliação:** 12/12/2026  
**Status:** plano proposto; itens ainda não homologados permanecem pendentes.

---

## 1. Objetivo

Este documento registra a avaliação técnica do estado conhecido do CAR Acesso e define um plano executável para concluir o piloto de Campinas, elevar a qualidade operacional e preparar a evolução da solução para outras fontes e regiões.

O objetivo do produto é oferecer uma plataforma web on-line para consulta seletiva, exploração geográfica e distribuição controlada de dados do Cadastro Ambiental Rural (CAR). O usuário deve conseguir definir o que precisa, consultar apenas o recorte autorizado e obter resultados sem precisar baixar e processar grandes bases no próprio computador.

Este plano não declara o sistema pronto para uso público. Ele separa o que já foi verificado, o que permanece pendente e quais evidências serão exigidas para cada entrega.

## 2. Resumo executivo

A avaliação indica que o projeto possui uma base técnica aproveitável:

- Aplicação FastAPI publicada na Vercel.
- PostgreSQL com PostGIS respondendo no ambiente de validação.
- Interface web com catálogo, filtros, consulta paginada, mapa, pesquisa relacionada e exportação CSV.
- Workflow de migração de dados para PostGIS.
- Testes de integração executados em CI com serviço PostGIS.
- Documentação de arquitetura e fontes do CAR no repositório.

Entretanto, a solução ainda não está concluída como serviço público de consulta do CAR. Na última verificação registrada, o catálogo PostGIS estava vazio, a migração de Campinas não havia sido executada e a versão mais recente de validação ainda não estava integrada à branch principal.

### 2.1. Situação verificada em 12/12/2026

| Área | Evidência disponível | Situação |
|---|---|---|
| Interface web | Página da implantação de validação respondeu HTTP 200 | Implantada; jornada completa ainda precisa de E2E |
| API | Health, catálogo e OpenAPI responderam HTTP 200 | Básico operacional |
| PostGIS | Health reportou PostGIS 3.3 | Conexão e extensão operacionais |
| Catálogo | Resposta indicou nenhum conjunto migrado | Bloqueador para consulta real |
| CI | 11 testes passaram em Python 3.12 e 3.13 com PostGIS | Base de testes aprovada no commit verificado |
| Migração | Workflow existe, mas não foi executado | Pendente |
| Publicação | Implantação de validação READY; produção aponta para versão anterior na branch principal | Divergência a resolver |
| PR de implantação | PR #3 aberta em rascunho, com 29 commits e 11 arquivos alterados na consulta registrada | Revisão pendente |
| Busca relacionada legada | Rota /api/v1/related/{cod_imovel} apresentou HTTP 500 | Defeito conhecido |
| Busca relacionada PostGIS | Rota /api/v1/postgis/related/{cod_imovel} respondeu HTTP 200 | Sem dados enquanto o catálogo estiver vazio |

Links de evidência:

- [Aplicação de validação](https://inovacar-proposta-tecnica-n7jvt0wh4.vercel.app/)
- [Endereço principal de produção](https://inovacar-proposta-tecnica.vercel.app/)
- [PR #3 — implantação Vercel/PostGIS](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/pull/3)
- [CI — testes](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/actions/runs/48981471335)
- [CI — workflow de push](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/actions/runs/48981465826)
- [Release de dados de Campinas](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1)

**Limite da verificação:** esses resultados comprovam respostas HTTP, saúde da API/PostGIS e testes automatizados no CI. Não equivalem a um teste E2E completo em navegador nem comprovam que uma consulta com dados reais já funciona em produção.

## 3. Avaliação da arquitetura e implementação

### 3.1. Pontos positivos

1. **Separação entre interface e API:** o navegador consome endpoints da aplicação, sem precisar acessar diretamente o banco.
2. **Uso de PostGIS:** adequado para consultas espaciais e índices geográficos em uma aplicação web multiusuário.
3. **DuckDB para ingestão e análise:** pode continuar sendo usado na preparação, validação e migração dos dados.
4. **Contratos de API documentados:** FastAPI/OpenAPI oferece base para testes e integração.
5. **Migração automatizada:** há workflow dedicado para baixar, validar e importar arquivos.
6. **Testes com banco geográfico:** o CI sobe um serviço PostGIS e executa testes de integração.
7. **Documentação arquitetural:** o repositório registra a intenção de operar on-line, com proveniência, segurança e consultas seletivas.

### 3.2. Pendências técnicas

#### Publicação e controle de versão

- A PR #3 contém a evolução de implantação mais recente e permanece em rascunho.
- A implantação de validação associada à branch feat/vercel-deploy-postgis não deve ser confundida com a publicação principal.
- É necessário revisar a PR contra a branch principal atual, executar os testes e confirmar as configurações antes de qualquer mesclagem.
- A promoção para produção deve ocorrer somente após homologação e aprovação explícita.

#### Dados e catálogo

- O catálogo PostGIS estava vazio na última verificação.
- A existência do arquivo GeoPackage e do workflow não comprova que os dados foram importados.
- Antes da publicação, é necessário confirmar origem, licença, condições de redistribuição, campos pessoais ou restritos e data de referência.
- A importação deve gerar relatório de registros, geometrias, SRIDs, erros e divergências.

#### Consultas e desempenho

A implementação utiliza uma estrutura genérica de atributos JSONB. Essa abordagem facilita a ingestão de conjuntos heterogêneos, mas precisa ser avaliada com consultas reais.

Pontos que merecem medição e otimização:

- Filtros por expressões sobre atributos JSONB e índices efetivamente utilizados.
- Índices B-tree para campos frequentemente pesquisados.
- Índice espacial GiST e uso correto de SRID.
- Seleção de colunas no SQL, evitando recuperar atributos que não serão exibidos.
- Paginação e contagem de registros.
- Consulta relacionada entre conjuntos.
- Limites de extensão, complexidade e volume para GeoJSON.
- Exportações maiores que a capacidade de uma resposta síncrona.

Não se deve criar índices indiscriminadamente. A decisão deve ser baseada nos filtros mais utilizados, no plano de execução com EXPLAIN ANALYZE e na medição com os dados de Campinas.

#### Segurança e operação

Antes da abertura pública, é necessário confirmar:

- Autenticação e autorização para funções administrativas.
- Separação de credenciais de consulta e de migração.
- Privilégio mínimo no banco.
- Proteção de segredos no backend.
- Limites de requisições, concorrência, paginação e exportação.
- Validação de filtros, nomes de campos e parâmetros espaciais.
- Política de retenção de arquivos exportados.
- Logs de auditoria sem registrar segredos ou dados pessoais desnecessários.
- Backup e restauração testada.
- Monitoramento de erros, latência, conexões e consumo.

A inicialização automática do esquema PostGIS pela aplicação deve ser revisada para que a credencial usada em execução normal não tenha privilégios de criação ou migração desnecessários.

#### Interface e experiência de uso

A interface atual já contempla seleção de conjunto, filtros, tabela, mapa, pesquisa relacionada e exportação CSV. A prioridade não é reescrever o frontend antes de validar o fluxo existente.

É necessário verificar:

- Estados vazios, carregamento e erro.
- Filtros combinados e remoção de filtros.
- Paginação e total de registros.
- Consistência entre filtros, tabela, mapa e arquivo exportado.
- Feedback quando o catálogo não possui conjuntos.
- Responsividade e acessibilidade.
- Exibição de fonte, versão, data de referência e limitações dos dados.

#### Defeito conhecido

A rota legada /api/v1/related/{cod_imovel} apresentou HTTP 500 na verificação anterior. A rota PostGIS nova respondeu HTTP 200. O comportamento esperado da rota legada deve ser esclarecido por teste de regressão e corrigido ou descontinuado formalmente, com documentação e compatibilidade controlada. Não considerar esse defeito resolvido até existir teste aprovado.

## 4. Plano de execução priorizado

As fases são sequenciais quando houver dependência de dados, publicação ou segurança. Atividades de documentação, testes e interface podem ocorrer em paralelo após a estabilização inicial.

### Fase 1 — Estabilização da implantação

**Prioridade:** P0 — bloqueadora  
**Objetivo:** consolidar a base FastAPI/PostGIS e decidir com segurança a integração da PR #3.

Atividades:

1. Revisar os 29 commits e os 11 arquivos modificados na PR #3.
2. Comparar a branch da PR com a branch principal atual.
3. Revisar dependências de produção, configuração FastAPI e diretório raiz da Vercel.
4. Conferir variáveis de ambiente sem expor valores secretos.
5. Revisar inicialização e permissões do PostGIS.
6. Corrigir ou formalizar a descontinuação da rota legada de busca relacionada.
7. Executar testes Python 3.12 e 3.13.
8. Verificar health, catálogo, OpenAPI e Swagger na implantação candidata.
9. Registrar plano de rollback da publicação.

**Critérios de aceite:**

- PR revisada e sem conflitos.
- Testes de CI aprovados.
- Endpoints documentados respondendo conforme contrato.
- Nenhum segredo exposto.
- Decisão explícita sobre a mesclagem e a publicação.
- Versão de produção identificável por commit.

**Dependências:** nenhuma.

### Fase 2 — Governança, preparação e migração dos dados de Campinas

**Prioridade:** P0 — bloqueadora  
**Objetivo:** preencher o catálogo com um conjunto real e autorizado.

Fonte disponível:

- Release: dados-car-campinas-v1.
- Arquivo: SP_Campinas_APP.gpkg.
- Tamanho registrado: 32.395.264 bytes.
- SHA-256 registrado: 3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9.

Atividades:

1. Documentar fonte, licença, condições de uso e redistribuição.
2. Classificar os atributos, identificando dados pessoais ou restritos.
3. Confirmar se os CSVs e o GeoPackage representam a mesma versão e cobertura.
4. Fazer backup antes de qualquer alteração no banco de destino.
5. Configurar o secret CAR_ACESSO_POSTGRES_DSN no GitHub Actions, sem compartilhar credenciais em issues, commits ou conversas.
6. Executar primeiro a migração em ambiente de homologação.
7. Conferir o checksum do arquivo de origem.
8. Executar a importação e registrar os logs.
9. Comparar contagens, identificadores, geometrias, SRIDs e extensões espaciais entre origem e destino.
10. Investigar geometrias inválidas, nulas ou duplicadas.
11. Homologar as consultas básicas.
12. Executar a migração de produção somente após aprovação do relatório de homologação.

**Critérios de aceite:**

- Origem e autorização documentadas.
- Checksum validado.
- Relatório de migração produzido.
- Contagens e geometrias conferidas.
- Catálogo PostGIS preenchido.
- Consultas reais aprovadas.
- Backup anterior e procedimento de reversão disponíveis.

**Dependências:** fase 1 e credenciais de banco configuradas no GitHub Actions.

**Cuidado operacional:** o workflow de migração exige confirmação textual MIGRAR e pode substituir conjuntos de mesmo identificador. Não executar a etapa destrutiva sem backup, homologação e confirmação explícita.

### Fase 3 — Conclusão das funcionalidades essenciais

**Prioridade:** P1 — alta  
**Objetivo:** garantir que o usuário complete uma consulta de ponta a ponta.

Atividades:

1. Selecionar conjunto de dados no catálogo.
2. Exibir metadados e dicionário dos campos.
3. Aplicar filtros por atributos com operadores e tipos adequados.
4. Selecionar os campos retornados.
5. Executar consulta paginada.
6. Exibir total, quantidade apresentada e parâmetros aplicados.
7. Aplicar recorte espacial com validação de coordenadas e SRID.
8. Exibir geometrias no mapa e permitir inspeção dos atributos.
9. Pesquisar código de imóvel nos conjuntos disponíveis.
10. Relacionar registros sem misturar identificadores ou versões de fontes diferentes.
11. Exportar CSV respeitando exatamente os filtros e campos selecionados.
12. Exibir erros de forma compreensível e sem detalhes internos sensíveis.

**Critérios de aceite:**

- Fluxo completo executável no navegador.
- Tabela e mapa representam o mesmo recorte.
- Pesquisa relacionada apresenta a origem de cada correspondência.
- Arquivo exportado corresponde à consulta.
- Filtros inválidos geram respostas controladas.
- Estados de catálogo vazio e sem resultados são claros.

**Dependências:** fase 2 para homologação com dados reais.

### Fase 4 — Otimização de banco e consultas

**Prioridade:** P1 — alta  
**Objetivo:** reduzir latência, uso de CPU, memória e volume transferido.

Atividades:

1. Coletar consultas representativas com dados de Campinas.
2. Registrar planos de execução com EXPLAIN (ANALYZE, BUFFERS).
3. Criar índices B-tree para campos com filtros frequentes e seletividade adequada.
4. Avaliar índices funcionais ou GIN para atributos JSONB conforme os operadores utilizados.
5. Confirmar uso do GiST em consultas espaciais.
6. Selecionar no SQL somente os campos solicitados.
7. Evitar contagens repetidas e consultas redundantes durante a paginação.
8. Otimizar a pesquisa relacionada entre conjuntos.
9. Definir limites de registros, extensão geográfica e tamanho de resposta.
10. Planejar exportação assíncrona para solicitações grandes.
11. Repetir os testes após cada mudança e comparar os resultados.

**Critérios de aceite:**

- Linha de base de desempenho registrada.
- Planos de execução revisados.
- Consultas representativas com tempos e recursos medidos.
- Nenhuma regressão de resultado.
- Limites de consulta documentados.
- Ganhos comprovados por medição, não por estimativa.

### Fase 5 — Segurança, privacidade e operação

**Prioridade:** P0 para abertura pública; evolução contínua  
**Objetivo:** permitir acesso público controlado sem expor funções administrativas ou dados indevidos.

Atividades:

1. Definir perfis e permissões.
2. Proteger rotas administrativas e de migração.
3. Usar credenciais distintas para aplicação, administração e migração.
4. Aplicar privilégio mínimo no PostgreSQL.
5. Implementar rate limiting e limites de concorrência.
6. Validar todos os parâmetros e restringir nomes de colunas a uma lista permitida.
7. Definir limites para consultas espaciais e exportações.
8. Definir classificação, finalidade, retenção e descarte de dados.
9. Implementar auditoria de operações administrativas e exportações.
10. Configurar monitoramento e alertas.
11. Criar backup automático e testar restauração.
12. Realizar análise de dependências e vulnerabilidades.
13. Definir procedimento de resposta a incidentes.

**Critérios de aceite:**

- Rotas administrativas protegidas.
- Credenciais com privilégio mínimo.
- Limites ativos e testados.
- Dados pessoais tratados conforme finalidade e autorização.
- Backup restaurado em teste.
- Logs e alertas operacionais disponíveis.
- Riscos críticos de segurança tratados.

### Fase 6 — Usabilidade, acessibilidade e documentação do usuário

**Prioridade:** P1/P2  
**Objetivo:** tornar o portal utilizável por cidadãos, pesquisadores e técnicos sem conhecimento de programação.

Atividades:

1. Melhorar a organização de catálogo, filtros, mapa e resultados.
2. Tornar a interface responsiva.
3. Garantir navegação por teclado e rótulos acessíveis.
4. Explicar campos por meio de dicionário de dados.
5. Exibir fonte, versão, data de referência e limitações em cada conjunto.
6. Diferenciar informação declarada, informação analisada e situação administrativa.
7. Explicar filtros, exportações e limites.
8. Melhorar estados de carregamento, erro, ausência de dados e processamento.
9. Produzir guia rápido de utilização e perguntas frequentes.

**Critérios de aceite:**

- Tarefas comuns concluídas por usuários de teste sem assistência técnica.
- Acessibilidade básica verificada.
- Metadados visíveis.
- Documentação coerente com a versão publicada.

### Fase 7 — Homologação e liberação controlada

**Prioridade:** P0 — bloqueadora  
**Objetivo:** reunir evidências para decidir se a versão pode ser aberta ao público.

Matriz mínima de testes:

| Tipo | Cenários |
|---|---|
| Unitário | filtros, normalização, validação e serialização |
| Integração | API, PostGIS, catálogo e migração |
| Dados reais | contagens, geometrias, SRID e atributos de Campinas |
| E2E | abrir portal, filtrar, consultar, mapear, relacionar e exportar |
| Segurança | autorização, entradas maliciosas, abuso e limites |
| Carga | concorrência, consultas extensas e exportações |
| Recuperação | backup, restauração e rollback |
| Compatibilidade | navegadores e tamanhos de tela suportados |

**Critérios de aceite:**

- Todos os cenários críticos aprovados.
- Nenhum defeito crítico ou alto sem tratamento formal.
- Evidências de testes anexadas ao repositório.
- Plano de rollback testado ou ensaiado.
- Aprovação explícita da versão candidata.

### Fase 8 — Expansão para outras regiões e fontes oficiais

**Prioridade:** P2 — evolução após o piloto  
**Objetivo:** evoluir de um piloto validado para uma plataforma de maior abrangência.

Atividades:

1. Confirmar processo de autorização e credenciais para APIs oficiais do SICAR.
2. Verificar contratos, cotas, limites, SLA e ambiente de homologação.
3. Implementar adaptadores desacoplados por fonte.
4. Incluir novos conjuntos com proveniência e versão.
5. Definir estratégia de atualização e reconciliação.
6. Implementar catálogo nacional conforme cobertura e autorização.
7. Adicionar exportações GeoJSON, GeoPackage e Parquet quando permitidas.
8. Avaliar cache e filas conforme métricas de uso.
9. Criar API de integração para sistemas institucionais.
10. Medir redução de tráfego e processamento em comparação com o método de referência.

**Critérios de aceite:**

- Integração formalmente autorizada.
- Contratos e limites respeitados.
- Atualizações rastreáveis.
- Cobertura e qualidade documentadas.
- Benefícios de desempenho medidos.

## 5. Backlog consolidado

| ID | Prioridade | Entrega | Dependência | Evidência de conclusão |
|---|---|---|---|---|
| CAR-001 | P0 | Revisar PR #3 contra a branch principal | — | Revisão técnica e checklist |
| CAR-002 | P0 | Corrigir ou descontinuar rota relacionada legada | CAR-001 | Teste de regressão |
| CAR-003 | P0 | Validar configuração Vercel e PostGIS | CAR-001 | Health, OpenAPI e logs |
| CAR-004 | P0 | Confirmar licença e classificação dos dados Campinas | — | Registro de proveniência e autorização |
| CAR-005 | P0 | Preparar backup e homologação da migração | CAR-003, CAR-004 | Backup e relatório |
| CAR-006 | P0 | Executar migração Campinas | CAR-005 | Catálogo preenchido e contagens conferidas |
| CAR-007 | P1 | Homologar filtros e paginação com dados reais | CAR-006 | Testes de API |
| CAR-008 | P1 | Homologar mapa e consultas espaciais | CAR-006 | Testes de geometria e navegador |
| CAR-009 | P1 | Homologar busca relacionada | CAR-006 | Testes entre conjuntos |
| CAR-010 | P1 | Homologar exportação CSV | CAR-007 | Comparação com consulta de origem |
| CAR-011 | P1 | Medir e otimizar consultas PostGIS | CAR-006, CAR-007 | Planos e benchmark |
| CAR-012 | P0 | Implementar controles de acesso e limites | CAR-001 | Testes de segurança |
| CAR-013 | P0 | Backup, restauração e rollback | CAR-003 | Evidência de restauração |
| CAR-014 | P1 | Testes E2E do fluxo completo | CAR-007 a CAR-010 | Relatório automatizado |
| CAR-015 | P1 | Documentação de uso e dicionário | CAR-006 | Guias publicados |
| CAR-016 | P2 | Adaptadores para APIs oficiais autorizadas | CAR-012, CAR-015 | Homologação com fonte |
| CAR-017 | P2 | Expansão territorial e catálogo ampliado | CAR-016 | Novos conjuntos homologados |
| CAR-018 | P2 | Métricas de redução de tráfego e custo | CAR-011, CAR-014 | Relatório comparativo |

## 6. Cronograma indicativo

As estimativas são referências de planejamento, não compromissos de prazo. Dependem de acesso ao banco, autorização de dados e disponibilidade dos ambientes.

| Fase | Estimativa |
|---|---:|
| 1. Estabilização da implantação | 2–4 dias úteis |
| 2. Governança e migração Campinas | 2–4 dias úteis |
| 3. Funcionalidades essenciais | 4–7 dias úteis |
| 4. Otimização | 3–5 dias úteis |
| 5. Segurança e operação | 3–5 dias úteis |
| 6. Usabilidade e documentação | 3–5 dias úteis |
| 7. Homologação | 3–5 dias úteis |
| 8. Expansão | Projeto posterior, após autorização |

As fases podem se sobrepor parcialmente, mas a migração e a homologação dependem de dados autorizados e ambiente preparado. Não se deve acelerar a publicação eliminando controles de segurança ou validação.

## 7. Arquitetura-alvo recomendada

A evolução deve preservar uma arquitetura simples e modular. Não é necessário começar com dezenas de microsserviços.

\`\`\`text
Navegador
   |
   v
HTTPS / proteção de borda / rate limiting
   |
   v
Frontend web
   |
   v
API FastAPI
   |
   +---- Catálogo e metadados
   |
   +---- Autenticação, autorização e cotas
   |
   +---- Serviço de consultas
   |        |
   |        v
   |    PostgreSQL + PostGIS
   |
   +---- Serviço de exportação
   |        |
   |        v
   |    Fila / worker / armazenamento temporário
   |
   +---- Auditoria, métricas e logs
             |
             v
        Monitoramento

Adaptadores de dados autorizados
   |
   +---- APIs oficiais do SICAR, quando autorizadas
   +---- Dados abertos oficiais com licença verificada
   +---- Snapshots autorizados e versionados
\`\`\`

### 7.1. Responsabilidades dos componentes

- **Frontend:** filtros, catálogo, prévia, mapa, resultados e solicitação de exportação.
- **FastAPI:** contratos, validação, autorização, paginação, limites e orquestração.
- **PostgreSQL/PostGIS:** armazenamento consultável, índices, filtros e operações espaciais.
- **DuckDB:** ingestão, preparação, validação e análise de arquivos.
- **Worker de exportação:** geração de arquivos maiores sem bloquear requisições web.
- **Armazenamento temporário:** arquivos com acesso controlado e expiração.
- **Observabilidade:** métricas, logs, auditoria e alertas.

Redis, microsserviços adicionais ou infraestrutura mais complexa só devem ser introduzidos quando medições demonstrarem necessidade.

## 8. Governança e interpretação dos dados

O CAR é um cadastro declaratório. A interface e os documentos do InovaCAR devem distinguir claramente:

- Informação declarada pelo cadastrante.
- Informação disponibilizada por uma fonte oficial.
- Situação ou análise administrativa informada pela fonte.
- Resultado derivado ou agregado pelo InovaCAR.

A plataforma não deve afirmar que uma consulta comprova propriedade, posse, certificação ou regularidade ambiental. Também não deve afirmar integração oficial, atualização em tempo real ou redução de carga do SICAR sem autorização e evidência mensurável.

Cada conjunto deve possuir, sempre que disponível:

- Nome e descrição.
- Órgão ou fonte responsável.
- Licença e condições de uso.
- Data de obtenção.
- Data de referência e versão.
- Cobertura territorial.
- Sistema de referência espacial.
- Dicionário de campos.
- Restrições e limitações conhecidas.

Dados pessoais, incluindo identificadores de pessoas, exigem análise específica de finalidade, necessidade, base legal, acesso e retenção. A disponibilidade pública de um dado não implica autorização irrestrita para qualquer forma de tratamento ou redistribuição.

## 9. Indicadores de qualidade e desempenho

A evolução deverá ser acompanhada por indicadores objetivos.

| Indicador | Como medir |
|---|---|
| Disponibilidade | Percentual de respostas bem-sucedidas no período |
| Latência | Mediana e percentil 95 por tipo de consulta |
| Eficiência SQL | Plano de execução, buffers e linhas examinadas |
| Volume transferido | Bytes retornados por consulta e exportação |
| Eficiência de exportação | Tempo, tamanho e taxa de falha |
| Concorrência | Consultas simultâneas sem degradação crítica |
| Qualidade da migração | Diferenças de contagem, identificadores e geometria |
| Segurança | Falhas de autorização, abuso e vulnerabilidades |
| Recuperabilidade | Resultado e duração de restauração |
| Benefício do produto | Comparação com download e processamento de referência |

Metas numéricas devem ser estabelecidas após a linha de base do piloto, considerando capacidade contratada, volume real e perfil de uso. Não inventar metas de desempenho antes de medir.

## 10. Riscos e respostas

| Risco | Consequência | Resposta |
|---|---|---|
| Dados não autorizados ou licença incompatível | Impedimento de publicação | Verificar licença e autorização antes da migração |
| Credencial de banco ausente ou incorreta | Migração não executada | Configurar secret no GitHub Actions e validar em homologação |
| Divergência entre branch de validação e produção | Publicação de versão incompleta | Revisar PR, fixar commit e homologar antes da promoção |
| Catálogo vazio | Portal sem consultas reais | Executar migração e validar contagens |
| Consultas pesadas | Lentidão e custo | Índices, limites, paginação e benchmark |
| Exportação excessiva | Saturação da API e do banco | Fila, cotas, armazenamento temporário e expiração |
| Exposição de dados pessoais | Risco legal e de privacidade | Classificação, minimização e autorização |
| Falha de banco ou publicação | Indisponibilidade e perda de dados | Backup, restauração e rollback |
| Interpretação indevida do CAR | Informação enganosa ao usuário | Avisos claros sobre natureza declaratória e fonte |

## 11. Definição de pronto para o piloto público

O piloto de Campinas somente poderá ser considerado pronto quando todos os critérios críticos abaixo forem comprovados:

- [ ] Versão homologada publicada no domínio principal.
- [ ] Catálogo de Campinas preenchido e validado.
- [ ] Fonte, licença, versão e data de referência documentadas.
- [ ] Consultas por atributos funcionando com dados reais.
- [ ] Busca relacionada funcionando e com teste de regressão.
- [ ] Consultas espaciais e mapa conferidos.
- [ ] Exportação CSV comparada com a consulta original.
- [ ] Controles administrativos e limites de uso ativos.
- [ ] Classificação e proteção de dados revisadas.
- [ ] Backup e restauração testados.
- [ ] Testes E2E, segurança e carga aprovados.
- [ ] Documentação de usuário e operação publicada.
- [ ] Plano de rollback disponível.
- [ ] Aprovação explícita da liberação pública.

O checklist deve ser atualizado com links para testes, relatórios, commits e implantações. A existência de uma tarefa ou endpoint não é evidência suficiente de conclusão.

## 12. Próxima sequência de trabalho

A ordem recomendada para execução é:

1. Revisar a PR #3 contra a branch principal atual, sem mesclar automaticamente.
2. Corrigir o defeito da rota relacionada legada ou documentar sua descontinuação.
3. Confirmar governança e autorização dos dados de Campinas.
4. Preparar backup e executar migração em homologação.
5. Validar consultas, mapa, pesquisa relacionada e exportação com dados reais.
6. Otimizar as consultas com base em medições.
7. Concluir segurança, observabilidade e recuperação.
8. Executar homologação E2E e liberar somente a versão aprovada.
9. Planejar integração oficial e expansão territorial como etapa posterior.

**Decisão recomendada:** concluir primeiro o piloto de Campinas como serviço web confiável e mensurável. Não iniciar expansão nacional nem declarar o produto profissional ou pronto para uso público antes de cumprir os critérios de aceite.

## 13. Referências do projeto

- [Repositório GitHub](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica)
- [PR #3 — Vercel/PostGIS](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/pull/3)
- [Release — dados CAR Campinas v1](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1)
- [CI — testes](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/actions/runs/48981471335)
- [Documentação arquitetural — plataforma on-line](./05-proposta-tecnica/arquitetura-alvo-car-acesso-plataforma-online.md)
- [Contexto e fontes do CAR/SICAR](./03-car-sicar/contexto-e-fontes.md)
- [Documentação de implantação](../prototype/car-acesso/VERCEL_DEPLOYMENT.md)
