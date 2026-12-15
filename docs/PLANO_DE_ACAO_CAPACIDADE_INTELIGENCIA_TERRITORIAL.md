# Plano de ação — InovaCAR: inteligência territorial e descoberta de imóveis rurais

**Status do documento:** plano de produto e engenharia  
**Data:** 15/12/2026  
**Repositório:** `alexsantossp71-lgtm/inovacar-proposta-tecnica`  
**Aplicação:** https://inovacar-proposta-tecnica.vercel.app/

## 1. Visão do produto

O InovaCAR deverá permitir que uma pessoa descreva, em linguagem natural, o tipo de imóvel ou situação territorial que deseja encontrar. O sistema interpreta a intenção, identifica os critérios espaciais e temáticos, seleciona automaticamente as fontes pertinentes, executa cruzamentos geográficos e apresenta os imóveis correspondentes em um mapa e em um painel analítico.

O usuário não deve precisar conhecer nomes de bases, serviços WFS/FeatureServer, códigos de camadas ou estruturas técnicas dos dados.

**Proposta de valor:** transformar perguntas em pesquisas territoriais rastreáveis, combinando dados de diferentes fontes e apresentando resultados geográficos e estatísticos compreensíveis.

O diferencial não deve ser apresentado como “ter mapa”, “ter filtros” ou “ter dashboard” isoladamente. A inovação pretendida é orquestrar fontes heterogêneas para responder perguntas que hoje exigem conhecimento técnico e consultas manuais em vários sistemas.

## 2. Princípios obrigatórios

1. **Pesquisa orientada à intenção:** o usuário descreve o que quer descobrir; não escolhe previamente uma base de dados.
2. **Seleção automática e justificável de fontes:** o sistema escolhe fontes conforme os critérios e registra quais foram utilizadas, sua data e limitações.
3. **Mapa como interface principal:** os imóveis encontrados são apresentados espacialmente; hover mostra um resumo e clique abre o perfil detalhado.
4. **BI vinculado à pesquisa:** indicadores e gráficos devem refletir exatamente o universo e o subconjunto efetivamente analisados.
5. **Rastreabilidade:** cada resultado deve indicar a origem dos atributos, data de referência, método de cruzamento e eventuais limitações.
6. **Integridade dos dados:** nunca inventar atributos, áreas, distâncias, cobertura ou estatísticas. Ausência de informação deve ser mostrada como ausência.
7. **Cobertura explícita:** distinguir cobertura disponível, total informado pela fonte, registros retornados, registros analisados e resultados correspondentes.
8. **CAR não é título de propriedade:** deixar claro que o cadastro é declaratório e não comprova domínio, posse ou regularidade ambiental.
9. **Geometrias com semântica correta:** não confundir perímetro do imóvel com APP, reserva legal, hidrografia, unidades de conservação ou outras camadas temáticas.
10. **Expansão gradual:** só declarar cobertura municipal, estadual ou nacional quando ela estiver carregada, validada e monitorada.

## 3. Fluxo funcional pretendido

1. Usuário escreve uma pergunta, por exemplo: “Encontre imóveis com mais de 100 hectares, próximos de rios, com vegetação nativa e fora de unidades de conservação em Campinas”.
2. O interpretador converte a frase em um plano estruturado de pesquisa: localização, características, operadores, unidades, limiares e ambiguidades.
3. O sistema valida se os critérios são compreendidos e se existem fontes adequadas para respondê-los.
4. O orquestrador seleciona automaticamente as fontes e consulta os serviços ou bases necessários.
5. O mecanismo geoespacial normaliza os dados e realiza os cruzamentos espaciais.
6. O sistema calcula os resultados e registra cobertura, denominadores, dados ausentes, erros e truncamentos.
7. O mapa destaca os imóveis correspondentes; hover apresenta resumo e clique abre o perfil territorial.
8. O dashboard apresenta estatísticas do conjunto analisado e permite compreender os critérios e as limitações.
9. O usuário pode ajustar a pergunta e refinar a pesquisa sem precisar selecionar manualmente as bases.

## 4. Plano de execução por etapas

### Fase 0 — Consolidar a base existente

**Objetivo:** garantir que a experiência atual esteja estável antes de ampliar capacidades.

- [ ] Confirmar implantação de produção após o merge da PR #8 e testar a URL publicada.
- [ ] Fazer teste funcional ponta a ponta da página inicial, busca, mapa, hover, clique e painel de detalhes.
- [ ] Revisar a PR #7 (paginação e BI no servidor), validar o diff e os resultados de CI antes de decidir sobre merge.
- [ ] Registrar limitações conhecidas da cobertura atual de Campinas.
- [ ] Criar testes de regressão para pesquisa vazia, resultados parciais, falha de fonte e limite de paginação.

**Critério de conclusão:** versão de produção testada; comportamento da busca e do mapa documentado; resultados parciais e falhas não são apresentados como completos.

### Fase 1 — Interpretador de intenção e plano de pesquisa

**Objetivo:** converter linguagem natural em critérios executáveis, sem executar consultas ambíguas ou inventar parâmetros.

- [ ] Definir um esquema tipado para o plano de pesquisa (localidade, critérios, operadores, valores, unidades, fontes candidatas, ambiguidades e confiança).
- [ ] Implementar extração de localização: município, distrito, bairro, estado, região e expressões geográficas.
- [ ] Implementar critérios quantitativos: área, distância, percentual, datas e faixas.
- [ ] Implementar critérios qualitativos: situação cadastral, vegetação, hidrografia, áreas protegidas e outras camadas disponíveis.
- [ ] Diferenciar operadores: maior/menor, dentro/fora, próximo/distante, interseção e sobreposição.
- [ ] Validar unidades e limiares. Quando a frase não especificar distância ou houver ambiguidade material, solicitar esclarecimento ou apresentar o parâmetro adotado de forma explícita antes de executar.
- [ ] Criar conjunto de perguntas de teste com resultados esperados e medir precisão da interpretação.
- [ ] Exibir um resumo simples dos critérios interpretados, com possibilidade de correção pelo usuário.

**Critério de conclusão:** perguntas de teste são convertidas em planos estruturados consistentes; ambiguidades não são silenciosamente transformadas em filtros arbitrários.

### Fase 2 — Catálogo e orquestração automática de fontes

**Objetivo:** fazer o sistema escolher as fontes adequadas de acordo com a pergunta.

- [ ] Criar catálogo interno de fontes e camadas com cobertura geográfica, tema, escala, licença, atualização, formato, atributos, unidade, qualidade e disponibilidade.
- [ ] Criar adaptadores independentes para APIs, ArcGIS Feature Services, WFS, arquivos vetoriais e banco espacial.
- [ ] Implementar seleção automática de fontes por critério e cobertura.
- [ ] Implementar cache, paginação, limites de consulta, timeout, repetição controlada e tratamento de indisponibilidade.
- [ ] Normalizar projeções, geometrias, identificadores e nomes de atributos.
- [ ] Registrar proveniência por atributo e por resultado.
- [ ] Exibir quando uma fonte não cobre a região, está indisponível ou oferece apenas dados incompletos.
- [ ] Nunca substituir uma fonte indisponível por outra sem registrar a substituição e suas diferenças.

**Critério de conclusão:** uma mesma pergunta aciona automaticamente as fontes pertinentes; o usuário não escolhe bases e consegue auditar quais foram usadas.

### Fase 3 — Motor geoespacial e confiabilidade dos critérios

**Objetivo:** executar cruzamentos espaciais reais e reproduzíveis.

- [ ] Consolidar PostGIS como mecanismo de consulta espacial, quando adequado à arquitetura atual.
- [ ] Validar e corrigir geometrias inválidas sem perder o registro da transformação.
- [ ] Padronizar sistema de referência espacial e unidades métricas.
- [ ] Calcular área geométrica a partir dos polígonos em método geodésico ou projeção equivalente adequada; distinguir área calculada de área declarada no CAR.
- [ ] Investigar e validar a unidade do campo `num_area_imovel` da fonte IBAMA antes de usá-lo como hectares.
- [ ] Incorporar hidrografia oficial e calcular distância real entre imóveis e feições hidrográficas.
- [ ] Definir como o usuário informa “próximo”; se houver padrão, documentar e exibir o limiar em metros.
- [ ] Incorporar camadas ambientais oficiais pertinentes, com data e escala conhecidas.
- [ ] Implementar operações espaciais: contém, intersecta, está dentro, está fora, distância e sobreposição.
- [ ] Distinguir resultado confirmado, estimado, indisponível e não avaliado.

**Critério de conclusão:** cada critério espacial tem método, unidade, fonte e teste verificável; nenhum filtro é simulado com texto ou aproximação não declarada.

### Fase 4 — Cobertura territorial e limites administrativos

**Objetivo:** expandir a pesquisa sem afirmar cobertura que ainda não existe.

- [ ] Consolidar a cobertura real dos dados CAR por município/UF.
- [ ] Validar limites oficiais de municípios, distritos e bairros com fontes oficiais e metadados.
- [ ] Para Campinas, obter e validar polígonos oficiais dos distritos Barão Geraldo, Sousas e Joaquim Egídio; não tratar limites de APA como limites distritais.
- [ ] Documentar limitações de malhas preliminares ou de fontes não oficiais.
- [ ] Criar rotina de atualização, validação e monitoramento de cobertura.
- [ ] Definir regras para pesquisa sem localidade: usar apenas a cobertura efetivamente disponível; Campinas enquanto esse for o universo validado.
- [ ] Habilitar expansão estadual/nacional somente após carga, validação, desempenho e monitoramento.

**Critério de conclusão:** o sistema sempre informa a abrangência geográfica efetiva e não confunde ausência de resultado com ausência de cobertura.

### Fase 5 — Perfil territorial do imóvel

**Objetivo:** transformar cada polígono em um perfil consolidado e rastreável.

- [ ] Criar identificador estável para relacionar o imóvel às fontes disponíveis.
- [ ] Apresentar dados cadastrais disponíveis e situação declarada, sem inferir propriedade.
- [ ] Apresentar área declarada e área geométrica calculada em campos distintos.
- [ ] Apresentar contexto ambiental: hidrografia, vegetação, áreas protegidas e demais camadas efetivamente disponíveis.
- [ ] Informar origem, data, escala, método e qualidade de cada informação.
- [ ] Mostrar divergências entre fontes sem escolher automaticamente uma como verdadeira.
- [ ] Exibir no mapa o perímetro do imóvel separado das camadas temáticas.

**Critério de conclusão:** clique em um imóvel abre um perfil compreensível, com proveniência e distinção entre fatos da fonte, cálculos e dados ausentes.

### Fase 6 — BI analítico da pesquisa

**Objetivo:** produzir estatísticas que correspondam ao universo realmente pesquisado.

- [ ] Construir agregações no servidor, não apenas no navegador.
- [ ] Definir denominador de cada indicador e mostrar quantidade de registros sem informação.
- [ ] Separar total informado pela fonte, total retornado, total analisado e total que atende aos critérios.
- [ ] Exibir distribuição por município, situação cadastral, faixas de área e critérios ambientais quando os dados forem confiáveis.
- [ ] Sinalizar explicitamente resultados parciais, truncados ou com fontes indisponíveis.
- [ ] Permitir que selecionar uma categoria no gráfico filtre os imóveis no mapa.
- [ ] Não apresentar estatísticas de amostra como estatísticas do universo completo.
- [ ] Registrar o plano de pesquisa usado para gerar cada painel.

**Critério de conclusão:** cada número do dashboard é reproduzível, tem denominador definido e corresponde ao mesmo conjunto de dados indicado no mapa.

### Fase 7 — Experiência de pesquisa e explicabilidade

**Objetivo:** tornar a complexidade técnica invisível sem esconder limitações importantes.

- [ ] Manter a página inicial simples: título, subtítulo, caixa de busca e mapa.
- [ ] Apresentar resultados no mapa com hover e clique.
- [ ] Mostrar resumo dos critérios interpretados e opção de refinamento.
- [ ] Apresentar dashboard depois da execução da pesquisa.
- [ ] Disponibilizar detalhes técnicos, fontes e limitações em área secundária, sem sobrecarregar a tela inicial.
- [ ] Implementar estados de carregamento, sem resultados, cobertura parcial e falha de fonte.
- [ ] Garantir acessibilidade, responsividade e desempenho em dispositivos comuns.

**Critério de conclusão:** um usuário sem conhecimento de geoprocessamento consegue formular uma pesquisa, compreender os resultados e identificar suas limitações.

### Fase 8 — Qualidade, segurança e operação

- [ ] Criar testes unitários para interpretação, adaptadores, cálculos e agregações.
- [ ] Criar testes de integração com respostas reais ou fixtures versionadas das fontes.
- [ ] Criar testes ponta a ponta para fluxos principais e casos de falha.
- [ ] Monitorar latência, erros, paginação, consumo de fontes e atualizações.
- [ ] Proteger credenciais no servidor e nunca expor segredos no frontend.
- [ ] Aplicar limites de uso, validação de entrada e proteção contra consultas excessivamente custosas.
- [ ] Documentar arquitetura, modelo de dados, fontes e procedimentos operacionais.
- [ ] Criar critérios de aceite antes de anunciar cobertura ou capacidade nova.

**Critério de conclusão:** sistema testável, monitorado, seguro e com documentação suficiente para manutenção.

## 5. Arquitetura lógica de referência

```text
Usuário
  |
  v
Interface de pesquisa (linguagem natural + mapa)
  |
  v
Interpretador de intenção
  |
  v
Plano estruturado de pesquisa
  |
  v
Orquestrador de fontes <---- Catálogo de dados e cobertura
  |
  +---- Adaptador CAR
  +---- Adaptador hidrografia
  +---- Adaptadores ambientais
  +---- Limites administrativos
  |
  v
Normalização e validação geoespacial
  |
  v
Motor espacial / PostGIS
  |
  +---- Resultados geográficos
  +---- Perfil territorial
  +---- Agregações do BI
  |
  v
Mapa + detalhes + dashboard + proveniência
```

A arquitetura é uma referência lógica. A implementação deverá respeitar a estrutura existente do repositório, evitando reescritas desnecessárias.

## 6. Modelo mínimo do plano de pesquisa

Cada consulta deverá gerar um objeto estruturado equivalente a:

```json
{
  "location": {
    "type": "municipality",
    "name": "Campinas",
    "uf": "SP"
  },
  "criteria": [
    {
      "theme": "property_area",
      "operator": "gt",
      "value": 100,
      "unit": "ha",
      "method": "geometry_calculation"
    },
    {
      "theme": "distance_to_river",
      "operator": "lte",
      "value": 500,
      "unit": "m",
      "source": "official_hydrography"
    }
  ],
  "sources": [],
  "ambiguities": [],
  "coverage": {},
  "execution": {
    "status": "planned"
  }
}
```

O exemplo é ilustrativo. O sistema só deverá preencher fonte, unidade, método e limiar quando esses elementos estiverem definidos e validados. O valor de 500 metros não deve ser adotado silenciosamente como regra universal.

## 7. Indicadores de sucesso do produto

- Taxa de interpretação correta das perguntas de teste.
- Percentual de critérios executados com fonte e método validados.
- Percentual de resultados com proveniência completa.
- Diferença entre total da fonte, total analisado e total retornado claramente comunicada.
- Tempo de resposta por volume de imóveis e quantidade de fontes.
- Taxa de falhas por fonte e recuperação após indisponibilidade.
- Consistência entre imóveis no mapa e denominadores do dashboard.
- Taxa de sucesso dos testes automatizados e ponta a ponta.
- Cobertura territorial validada por município/UF.

Metas numéricas deverão ser definidas após estabelecer uma linha de base mensurável; não inventar metas de desempenho sem benchmark.

## 8. Ordem recomendada de implementação

1. Consolidar produção e revisar a PR #7.
2. Definir o esquema tipado do plano de pesquisa e criar testes de interpretação.
3. Criar catálogo de fontes e cobertura.
4. Validar cálculo de área e incorporar hidrografia oficial.
5. Validar limites administrativos e distritais.
6. Implementar o motor de cruzamentos espaciais.
7. Consolidar perfil territorial do imóvel.
8. Completar BI no servidor com denominadores e estados de completude.
9. Evoluir a interface e a explicabilidade.
10. Expandir cobertura geográfica de forma gradual.
11. Executar validação ponta a ponta, segurança, desempenho e monitoramento.

## 9. Fora do escopo até haver evidência técnica

- Declarar cobertura nacional completa antes de carregar e validar os dados.
- Afirmar que CAR comprova propriedade ou regularidade ambiental.
- Tratar área declarada como área geométrica confirmada.
- Usar proximidade de rios sem camada hidrográfica e cálculo de distância reais.
- Tratar limites de APA como limites de distritos.
- Exibir BI calculado sobre amostra como se representasse todos os imóveis.
- Fazer a IA inventar atributos ausentes ou preencher lacunas sem indicar estimativa.

## 10. Governança deste plano

Este documento é o roteiro de produto e engenharia, não uma declaração de que todas as funcionalidades já existem.

Para cada etapa:
- abrir tarefas ou issues pequenas e verificáveis;
- inspecionar o estado atual do código antes de implementar;
- registrar fontes, decisões técnicas e limitações;
- executar testes automatizados e, quando aplicável, E2E;
- revisar o diff antes de merge;
- atualizar este documento marcando itens concluídos somente após validação;
- não mesclar PRs nem alterar produção sem autorização explícita quando a decisão de merge não tiver sido solicitada.

## 11. Estado inicial conhecido em 15/12/2026

- PR #8: mesclada; simplificou a página inicial para priorizar título, subtítulo, busca e mapa. A implantação e o comportamento em produção ainda precisam de verificação independente.
- PR #7: aberta na última verificação registrada; propõe paginação e BI no servidor. Revisar estado atual, diff e CI antes de decidir.
- Cobertura geográfica implementada e conhecida: Campinas, com dados CAR disponíveis no projeto.
- Integração IBAMA/IBGE para seleção por UF foi implementada anteriormente, mas não equivale a cobertura nacional completa validada.
- Unidade do campo `num_area_imovel`: não comprovada; não usar como hectares sem validação.
- Cálculo confiável de área, proximidade real de rios e limites distritais oficiais: pendentes de validação/implementação.
- Dashboard completo e sincronizado com todo o universo de resultados: ainda precisa ser validado.

---

**Resultado esperado:** um sistema no qual a pessoa faz uma pergunta sobre o território, o InovaCAR organiza a pesquisa, consulta automaticamente as fontes apropriadas, cruza os dados e apresenta imóveis e análises confiáveis em uma única experiência.
