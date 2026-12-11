# CAR Acesso — Plataforma Inteligente de Consulta e Distribuição de Dados do CAR

**Proposta técnica para o InovaCAR — Ciclo 1 | Desafio 3**  
**Versão:** 1.0 — 11/12/2026  
**Status:** proposta de solução; hipóteses técnicas ainda dependem de validação com o SFB/MGI e de testes com fontes oficiais.

---

## 1. Resumo executivo

Propõe-se desenvolver o **CAR Acesso**, uma camada interoperável de consulta, análise e distribuição otimizada dos dados do Cadastro Ambiental Rural (CAR), integrada à infraestrutura oficial do SICAR.

A solução ataca um problema operacional específico: usuários precisam consultar recortes pequenos ou pontuais, mas frequentemente precisam baixar grandes conjuntos de dados, processá-los localmente e construir ferramentas próprias. Esse padrão gera tráfego desnecessário, aumenta a carga sobre os serviços centrais, dificulta o acesso por usuários não especializados e multiplica implementações incompatíveis.

O CAR Acesso muda o padrão de consumo: **o usuário informa o que precisa; a plataforma filtra, consulta, prepara e entrega somente o resultado autorizado e necessário**.

A proposta combina:

1. **API de consulta granular:** consultas por código do imóvel, município, UF, situação, período, atributos e recortes geográficos, conforme os campos efetivamente disponíveis e autorizados.
2. **Filtros antes da extração:** o usuário define critérios antes de gerar qualquer arquivo.
3. **Motor geoespacial:** consultas espaciais indexadas, sem exigir que o usuário baixe toda a base.
4. **Exportação assíncrona:** consultas grandes são processadas em segundo plano e disponibilizadas como arquivos temporários, com limites e rastreabilidade.
5. **Catálogo e dicionário de dados:** cada campo possui definição, origem, formato, atualização, restrição e significado.
6. **Camada de interoperabilidade:** respostas consistentes, APIs documentadas e formatos abertos.
7. **Cache e reutilização controlada:** resultados repetidos podem ser reaproveitados, reduzindo chamadas à origem, respeitando as regras de atualização e redistribuição.
8. **Painel operacional:** visão de uso, gargalos, disponibilidade, latência, volume de consultas e economia de processamento.
9. **Interface analítica simples:** pesquisadores, fiscais e técnicos podem construir consultas sem dominar programação ou geoprocessamento.

A característica essencial é a implantação preferencial **junto à infraestrutura governamental do SICAR**, ou em ambiente formalmente autorizado e conectado a ela. O CAR Acesso não pretende substituir o SICAR, assumir competências dos órgãos estaduais nem manter uma base paralela sem governança.

## 2. Entendimento do desafio

O Briefing do InovaCAR descreve uma base nacional com grande volume de dados geoespaciais e atributos alfanuméricos. Aponta que a necessidade de baixar bases completas para consultas regionais ou pontuais gera tráfego excessivo e lentidão nos servidores centrais. Também identifica dificuldades com burocracia, instabilidade, qualidade dos dados e dicionários de dados insatisfatórios.

O público explicitamente considerado inclui:

- pesquisadores que precisam obter dados para estudos;
- fiscais e equipes de monitoramento ambiental;
- técnicos que precisam consultar e cruzar informações;
- órgãos e gestores que necessitam acompanhar o uso e o ciclo de vida dos dados;
- instituições financeiras que realizam análises de conformidade socioambiental, observadas as permissões aplicáveis.

O briefing espera, entre outras características, APIs para consultas específicas, filtros avançados antes do download, classificação e agrupamento de imóveis, painéis gerenciais, interoperabilidade e componentes computacionais funcionais. Também rejeita propostas meramente conceituais ou de redesign visual sem reestruturação técnica e ganho real de desempenho no backend.

**Consequência para a proposta:** o produto principal não será um painel bonito nem um chatbot. Será um serviço de dados que execute consultas seletivas, reduza transferências desnecessárias e ofereça evidência mensurável dessa redução.

Fonte primária: [Briefing dos Desafios — InovaCAR, seção Desafio 3, páginas 10 a 12](https://repositorio.enap.gov.br/server/api/core/bitstreams/61b61be7-bdfd-4ab6-b982-3c6661319b30/content).

## 3. Solução proposta

### 3.1. Conceito

O CAR Acesso funcionará como uma **camada de consulta e distribuição inteligente**, posicionada entre os sistemas oficiais e os diferentes consumidores de dados.

Em vez de cada usuário ou aplicação fazer downloads extensos e implementar sua própria lógica, a plataforma oferece um ponto padronizado de acesso. Ela interpreta os filtros, verifica permissões, identifica a fonte apropriada, executa a consulta com o menor custo possível e entrega apenas o conjunto solicitado.

A solução terá três caminhos de atendimento:

| Tipo de necessidade | Caminho de execução | Resultado |
|---|---|---|
| Consulta pontual | Consulta seletiva à fonte oficial ou a uma visão autorizada e atualizada | Resposta rápida e pequena |
| Consulta analítica filtrada | Consulta em estrutura otimizada e indexada, quando houver dados e autorização para isso | Tabela, indicadores ou recorte geográfico |
| Extração volumosa | Solicitação assíncrona, com validação, fila, processamento e expiração | Arquivo preparado sob demanda |

O sistema escolhe o caminho adequado de acordo com volume, tipo de consulta, atualidade exigida, permissões e limites operacionais.

### 3.2. O que o usuário verá

A interface terá uma área de consulta com filtros combináveis. Exemplos de perguntas que deverão ser possíveis, **desde que os campos existam e estejam liberados na fonte**:

- imóveis cadastrados em determinado município ou estado;
- cadastros analisados em um intervalo de datas;
- imóveis com determinada situação cadastral;
- imóveis que apresentem área declarada de recomposição;
- registros dentro de um recorte geográfico;
- quantidade de cadastros por município, situação ou período;
- evolução de indicadores ao longo do tempo.

O usuário primeiro define o recorte, visualiza uma estimativa de quantidade e tamanho, ajusta os filtros e só então solicita a consulta ou a exportação.

A interface deve informar claramente:
- quais filtros foram aplicados;
- quais campos serão retornados;
- a quantidade estimada de registros;
- a data de referência dos dados;
- a fonte consultada;
- eventuais limitações ou campos indisponíveis;
- se o resultado é declaratório, analítico ou uma situação administrativa informada pela fonte.

Não se deve apresentar informação declarada pelo cadastrante como se fosse validação ou certificação ambiental oficial.

## 4. Arquitetura técnica

### 4.1. Visão geral

A arquitetura separa a experiência do usuário, a lógica de consulta e os conectores com as fontes. Isso evita acoplamento direto da interface às APIs do SICAR e permite substituir ou evoluir componentes sem reconstruir o produto inteiro.

```mermaid
flowchart TB
    U[Pesquisadores, fiscais, técnicos e sistemas consumidores]
    UI[Portal de consulta e exploração]
    API[API de acesso CAR Acesso]
    IAM[Autenticação, autorização e cotas]
    PLAN[Orquestrador e planejador de consultas]
    CAT[Catálogo e dicionário de dados]
    CACHE[Cache de consultas permitidas]
    SRC[Adaptadores das fontes oficiais]
    DB[(Repositório otimizado autorizado<br/>PostgreSQL + PostGIS)]
    JOB[Fila e trabalhadores de exportação]
    OBJ[(Armazenamento temporário de arquivos)]
    OBS[Auditoria, métricas e monitoramento]
    OFF[APIs e conjuntos oficiais do SICAR]

    U --> UI --> API
    API --> IAM
    API --> PLAN
    PLAN --> CAT
    PLAN --> CACHE
    PLAN --> SRC
    SRC --> OFF
    SRC --> DB
    PLAN --> DB
    PLAN --> JOB --> OBJ
    API --> OBS
    SRC --> OBS
    JOB --> OBS
    UI -->|consulta, mapa, tabela e download| API
```

O diagrama representa componentes lógicos. A implantação inicial pode ser um **monólito modular**, com processos de consulta e exportação separados. Não é necessário começar com dezenas de microsserviços.

### 4.2. Camadas

**A. Portal de consulta**

- Aplicação web responsiva.
- Formulário de filtros com linguagem clara.
- Prévia do resultado e estimativa de volume.
- Tabelas, indicadores e mapas.
- Histórico das solicitações do próprio usuário.
- Exportação em formatos abertos autorizados.
- Documentação e exemplos de uso da API.

**B. API de acesso**

Responsável por:
- validar parâmetros e tipos;
- aplicar paginação e limites;
- verificar autenticação e autorização;
- aplicar cotas por perfil e cliente;
- normalizar respostas;
- gerar identificadores de solicitação;
- fornecer metadados e informações de proveniência.

A API deve ser versionada e documentada com OpenAPI.

**C. Planejador de consultas**

É o núcleo de otimização. Decide como executar a solicitação com base em:
- tamanho estimado do resultado;
- filtros recebidos;
- necessidade de informação atualizada em tempo real;
- fonte que possui o campo;
- permissões do usuário;
- custo computacional estimado;
- disponibilidade da fonte;
- política de cache aplicável.

Uma consulta pequena não deve disparar uma exportação nacional. Uma consulta repetida e ainda válida não deve necessariamente gerar nova chamada à origem.

**D. Adaptadores de fontes oficiais**

Cada API, conjunto de dados ou serviço terá um adaptador independente. O adaptador conhece o contrato da fonte, autenticação, parâmetros, paginação, erros e limites.

Fontes candidatas identificadas no levantamento inicial:
- API SICAR Imóvel;
- API SICAR Demonstrativo;
- API SICAR Tema;
- dados abertos do CAR;
- serviços públicos de consulta e visualização, conforme condições de uso.

A existência de uma API no catálogo não comprova que as credenciais estejam disponíveis ao proponente. O acesso, a autorização, as cotas e a possibilidade de uso por uma solução externa precisam ser confirmados com os responsáveis.

**E. Repositório otimizado**

Quando houver autorização para manter uma cópia operacional ou visão derivada, os dados poderão ser organizados para consulta eficiente. A estrutura deve preservar:
- identificador de origem;
- data de extração;
- versão ou referência temporal;
- proveniência;
- regras de atualização;
- classificação de acesso;
- restrições de redistribuição.

O repositório não será uma cópia irrestrita de todo o SICAR. Só receberá os dados necessários à finalidade autorizada.

**F. Cache**

O cache reduzirá chamadas repetidas, mas terá regras por tipo de informação. Dados estáveis podem ter validade maior; dados sujeitos a atualização frequente terão validade menor ou exigirão consulta direta. A política deve respeitar os termos da fonte e nunca transformar cache em autorização para redistribuir informação.

**G. Processamento assíncrono**

Extrações grandes serão executadas em fila:
1. validar filtros e permissões;
2. estimar volume e custo;
3. registrar a solicitação;
4. executar a consulta em lotes;
5. gerar o arquivo;
6. disponibilizar link temporário e protegido;
7. eliminar o arquivo após o prazo de retenção.

O usuário não ficará aguardando uma requisição HTTP aberta durante um processamento demorado.

**H. Observabilidade e auditoria**

Registrar, sem expor dados pessoais desnecessários:
- origem e tipo de consulta;
- data e duração;
- quantidade de registros retornados;
- volume transferido;
- acertos e erros de cache;
- latência por fonte;
- falhas e indisponibilidade;
- consumo de recursos;
- identidade técnica do cliente, quando necessária para controle e auditoria.

## 5. Estratégia de dados: como reduzir a carga no SICAR

Esta é a parte mais importante da proposta. Uma interface intermediária, sozinha, não reduz o custo total se continuar fazendo as mesmas requisições volumosas à origem.

### 5.1. Estratégia preferencial: serviço próximo à fonte oficial

A melhor implantação é hospedar o mecanismo de consulta no ambiente governamental ou em infraestrutura formalmente autorizada, próximo aos bancos e serviços do SICAR.

Com isso, filtros e consultas podem ser executados perto dos dados, evitando que grandes volumes atravessem a rede para só depois serem filtrados.

Sempre que tecnicamente possível e aprovado pelo órgão responsável, a solução deve utilizar:
- visões de consulta específicas;
- índices convencionais e espaciais;
- replicação controlada ou publicação incremental;
- consultas somente de leitura;
- processamento próximo ao armazenamento;
- limites de concorrência e prioridade;
- exportação em lotes.

A solução não deve exigir alterações destrutivas no banco transacional do SICAR. O ideal é operar sobre uma camada de leitura ou réplica autorizada.

### 5.2. Alternativa: ingestão incremental autorizada

Se a implantação junto à origem não for possível no protótipo, pode-se testar uma arquitetura consumidora baseada em conjuntos oficiais de dados abertos.

Nesse modelo:
1. obter os arquivos por canal oficial e dentro das condições de uso;
2. registrar versão, data, tamanho e hash;
3. processar os arquivos fora do horário de maior demanda, quando possível;
4. particionar os dados por UF, município ou outra chave adequada;
5. gerar índices espaciais e estatísticos;
6. atualizar apenas quando uma nova versão oficial estiver disponível;
7. servir consultas a partir da estrutura otimizada.

Se a fonte não oferecer mecanismo de atualização incremental, não se deve fingir que ele existe. O sistema deverá trabalhar com versões completas identificadas, comparar metadados e planejar a atualização de forma controlada.

### 5.3. Filtros antes do download

O usuário não deve baixar uma base para depois descobrir que só precisava de 200 registros.

O fluxo será:

1. selecionar a fonte e os campos;
2. aplicar filtros;
3. validar a consulta;
4. estimar registros e tamanho;
5. apresentar a estimativa;
6. executar consulta ou exportação;
7. entregar somente o resultado autorizado.

### 5.4. Índices e processamento geoespacial

Para dados espaciais, o PostgreSQL com PostGIS permite índices espaciais e consultas por interseção, proximidade e recortes territoriais. A escolha final dos índices depende do esquema e do volume real.

Para dados analíticos e arquivos de grande volume, formatos colunares como Parquet podem reduzir leitura e transferência. DuckDB pode ser usado em tarefas de preparação e análise offline, sem substituir o banco operacional.

Não se deve definir antecipadamente que toda consulta será atendida por uma única tecnologia. O planejador pode combinar banco espacial, arquivos particionados e consulta à fonte oficial.

## 6. API proposta

Os caminhos abaixo são uma **proposta de contrato**, não endpoints oficiais existentes. Devem ser ajustados após conhecer os campos, contratos e permissões reais.

| Operação proposta | Finalidade |
|---|---|
| `GET /v1/catalog/datasets` | Listar conjuntos de dados e metadados |
| `GET /v1/catalog/datasets/{id}/schema` | Consultar campos, tipos e descrições |
| `POST /v1/car/query` | Executar consulta filtrada |
| `GET /v1/car/records/{id}` | Consultar registro, se permitido |
| `POST /v1/car/exports` | Solicitar extração assíncrona |
| `GET /v1/car/exports/{jobId}` | Consultar andamento da extração |
| `GET /v1/car/exports/{jobId}/download` | Baixar resultado autorizado |
| `GET /v1/indicators/summary` | Obter indicadores agregados |
| `GET /v1/health` | Verificar saúde do serviço |

### 6.1. Exemplo de consulta

Exemplo ilustrativo de corpo de requisição:

```json
{
  "dataset": "car_public_records",
  "filters": {
    "uf": "MG",
    "municipio_codigo": "3106200",
    "situacao": ["ativa"],
    "data_analise": {
      "from": "2026-11-01",
      "to": "2026-11-30"
    }
  },
  "fields": [
    "codigo_imovel",
    "municipio",
    "situacao",
    "data_analise"
  ],
  "pagination": {
    "limit": 100,
    "cursor": null
  }
}
```

Os nomes dos campos são demonstrativos. O contrato definitivo usará apenas campos presentes no dicionário oficial e liberados para aquela finalidade.

### 6.2. Consulta espacial

A API poderá aceitar:
- código IBGE de município;
- UF;
- identificador territorial autorizado;
- geometria GeoJSON com limite de tamanho e complexidade;
- referência a uma área previamente cadastrada.

O backend valida a geometria, aplica limites e executa a consulta espacial com índice. A aplicação não deve aceitar polígonos arbitrariamente grandes sem controle.

### 6.3. Exportação

A exportação terá:
- limite de linhas ou volume por perfil;
- fila e prioridade;
- prazo de expiração;
- formatos compatíveis com a finalidade;
- arquivo temporário protegido;
- registro de quem solicitou e dos filtros utilizados;
- aviso de versão e data dos dados.

Formatos candidatos: CSV para tabelas simples, GeoJSON para recortes geográficos menores, GeoPackage para uso em SIG e Parquet para processamento analítico. A liberação de cada formato depende da natureza dos dados e das condições de redistribuição.

## 7. Catálogo, qualidade e transparência dos dados

O usuário precisa entender o que está consultando. A plataforma terá um catálogo com:

- nome do conjunto;
- órgão responsável;
- descrição funcional;
- definição de cada campo;
- tipo e domínio dos valores;
- unidade de medida;
- cobertura geográfica;
- período coberto;
- data da última atualização conhecida;
- frequência de atualização declarada;
- origem e método de obtenção;
- licença e condições de uso;
- classificação de acesso;
- limitações conhecidas;
- versão do conjunto.

Cada resposta terá metadados de proveniência. Quando a origem não fornecer determinada informação, isso será explicitado; não será inventada uma data de atualização ou uma garantia de qualidade.

Também haverá distinção clara entre:
- dado declarado no cadastro;
- resultado de análise;
- situação administrativa;
- dado agregado ou derivado pela plataforma.

Indicadores derivados terão fórmula, período, universo e limitações documentados.

## 8. Classificação e agrupamento de imóveis

O briefing menciona classificação, qualificação e clusterização automática de imóveis por padrões. Essa capacidade será implementada como módulo complementar, depois de estabilizada a camada de dados.

Exemplos possíveis, sujeitos à disponibilidade e autorização dos campos:
- agrupamento por situação cadastral;
- distribuição por município e UF;
- identificação de padrões de área declarada;
- agrupamento por existência de informações de recomposição;
- identificação de registros com dados ausentes ou inconsistentes para fins de qualidade.

A classificação será explicável. Cada grupo deverá apresentar critérios, campos usados, versão da regra e limitações. Não será apresentada como decisão oficial sobre regularidade ambiental, infração ou elegibilidade a crédito.

Modelos de aprendizado de máquina não são necessários para o primeiro MVP. Regras determinísticas e estatísticas transparentes são mais fáceis de validar e auditar. IA só será incorporada se houver benefício demonstrável e dados adequados.

## 9. Painel gerencial para SFB/MGI

O painel administrativo permitirá acompanhar o serviço e, caso haja autorização e disponibilidade dos dados, indicadores do ciclo de vida do registro.

### Indicadores operacionais
- quantidade de consultas por período;
- consultas por conjunto de dados;
- latência p50, p95 e p99;
- taxa de erro por fonte;
- disponibilidade;
- volume de dados transferidos;
- quantidade de exportações;
- tempo médio de geração de arquivos;
- taxa de acerto do cache;
- estimativa de chamadas à origem evitadas.

### Indicadores de dados
- data de referência por conjunto;
- cobertura por UF e município;
- registros por situação;
- campos ausentes;
- divergências entre fontes;
- histórico de versões;
- atrasos de atualização.

O painel não deve expor dados pessoais nem permitir inferir informações protegidas. Métricas serão agregadas e sujeitas a controle de acesso.

## 10. Segurança, privacidade e governança

O CAR é um registro público, mas isso não significa que todo campo, operação ou forma de redistribuição seja irrestrita. O desenho seguirá o princípio de que **publicidade do cadastro não elimina controle de finalidade, acesso, segurança e proteção de dados pessoais**.

Controles previstos:

1. Separação entre dados públicos, dados de acesso controlado e dados pessoais.
2. Acesso mínimo necessário por perfil.
3. Autenticação de usuários e clientes de API quando aplicável.
4. Credenciais das fontes armazenadas somente no backend, em cofre ou mecanismo seguro equivalente.
5. TLS em trânsito e criptografia em repouso conforme o ambiente de implantação.
6. Limites por usuário, cliente, IP e operação.
7. Proteção contra abuso, consultas excessivas e extrações desproporcionais.
8. Logs sem tokens, senhas, CPF/CNPJ ou payloads pessoais desnecessários.
9. Auditoria das consultas sensíveis e exportações.
10. Política de retenção e descarte.
11. Avaliação de base legal, finalidade, necessidade e compartilhamento conforme a LGPD.
12. Revisão de segurança antes da implantação em produção.

**Escopo inicial recomendado:** não utilizar a API de consulta por CPF/CNPJ. O MVP deve priorizar dados abertos e atributos públicos não identificáveis. Qualquer consulta identificada exigirá autorização formal, finalidade documentada e controles específicos.

## 11. Tecnologias recomendadas

A proposta prioriza software livre, padrões abertos e possibilidade de transferência integral da tecnologia.

| Componente | Tecnologia candidata | Justificativa |
|---|---|---|
| Interface web | React ou Vue | Ecossistema maduro e multiplataforma |
| API e backend | Python + FastAPI | Rapidez de desenvolvimento, validação e OpenAPI |
| Banco relacional/geoespacial | PostgreSQL + PostGIS | SQL aberto, índices espaciais e consultas territoriais |
| Cache | Redis ou cache PostgreSQL, conforme perfil | Reutilização controlada de resultados |
| Fila de tarefas | Celery/RQ ou solução equivalente | Exportações assíncronas |
| Arquivos analíticos | Parquet | Formato aberto e eficiente |
| Processamento local | DuckDB e bibliotecas geoespaciais abertas | Preparação e análise de arquivos |
| Mapas | OpenLayers ou Leaflet | Visualização geográfica no navegador |
| Documentação da API | OpenAPI/Swagger | Interoperabilidade e adoção por terceiros |
| Monitoramento | Prometheus + Grafana | Métricas e painéis operacionais |
| Empacotamento | Docker | Reprodutibilidade e portabilidade |

A seleção é preliminar. A infraestrutura de implantação deve ser compatível com os padrões e requisitos tecnológicos do órgão público responsável. Não se deve introduzir dependência de serviço proprietário para funções essenciais.

## 12. Plano de desenvolvimento do MVP

O MVP precisa demonstrar o núcleo do desafio, e não tentar construir todo o ecossistema nacional em uma primeira entrega.

### Etapa 1 — Confirmar a fonte e o recorte

- selecionar um conjunto de dados aberto e oficialmente publicado;
- identificar seus metadados, licença, versão e cobertura;
- mapear campos e limitações;
- verificar se há API ou arquivo oficial adequado;
- registrar o que pode ser armazenado e redistribuído;
- estabelecer uma linha de base de tempo, tamanho e etapas necessárias no processo atual.

**Entrega:** ficha da fonte e conjunto de teste reproduzível.

### Etapa 2 — Construir o motor de consulta

- importar apenas a amostra ou conjunto autorizado;
- criar esquema e índices;
- implementar filtros por atributos;
- implementar filtro geográfico, se houver geometria adequada;
- implementar paginação;
- documentar a API;
- registrar métricas de consulta.

**Entrega:** API funcional que devolve somente o recorte solicitado.

### Etapa 3 — Construir exportação eficiente

- criar estimativa de volume;
- implementar fila de tarefas;
- gerar arquivo filtrado;
- limitar tamanho e concorrência;
- expirar arquivos;
- registrar proveniência e filtros.

**Entrega:** exportação assíncrona funcional.

### Etapa 4 — Interface e catálogo

- tela de consulta;
- filtros antes do download;
- prévia dos resultados;
- catálogo e dicionário;
- tabela e mapa, quando aplicável;
- histórico de solicitações.

**Entrega:** jornada completa demonstrável por usuário não programador.

### Etapa 5 — Medição comparativa

Executar o mesmo caso de uso por dois caminhos:
1. processo de referência, conforme permitido, que representa a forma atual de obter e filtrar os dados;
2. CAR Acesso, com filtro executado no serviço otimizado.

Medir:
- bytes transferidos;
- quantidade de registros lidos e retornados, quando mensurável;
- tempo total;
- número de chamadas à origem;
- consumo de CPU e memória no ambiente de teste;
- taxa de erro;
- qualidade e equivalência do resultado.

**Entrega:** relatório com metodologia, ambiente, amostras, resultados e limitações.

## 13. Critérios de aceite do protótipo

O MVP só será considerado demonstrável quando:

- [ ] utilizar uma fonte identificada e autorizada;
- [ ] exibir origem, versão ou data de referência e limitações;
- [ ] permitir filtros antes de qualquer download;
- [ ] executar pelo menos uma consulta granular real;
- [ ] retornar apenas os campos solicitados e permitidos;
- [ ] oferecer paginação ou mecanismo equivalente;
- [ ] realizar pelo menos uma exportação filtrada;
- [ ] registrar métricas de latência e volume transferido;
- [ ] demonstrar comparação com um processo de referência;
- [ ] comprovar que o resultado não exige baixar a base completa para o caso de uso testado;
- [ ] documentar a API;
- [ ] aplicar controles básicos de acesso, limites e proteção de segredos;
- [ ] disponibilizar código-fonte e instruções de execução;
- [ ] apresentar limitações sem alegar integração ou autorização ainda não obtida.

## 14. Como comprovar a redução de carga

A proposta não deve prometer percentuais de economia antes de medir. A demonstração deve apresentar dados observados.

Exemplo de metodologia:

- escolher um recorte territorial e filtros que possam ser repetidos;
- registrar o procedimento de referência;
- medir tamanho do arquivo ou tráfego transferido no procedimento de referência;
- executar a mesma consulta no CAR Acesso;
- comparar o volume retornado, tempo, chamadas e recursos;
- repetir os testes em condições documentadas;
- separar resultados de cache frio e cache aquecido;
- publicar scripts, parâmetros e resultados sanitizados.

Indicadores principais:

| Indicador | O que demonstra |
|---|---|
| Redução de bytes transferidos | Menos dados trafegam para responder à mesma pergunta |
| Redução de chamadas à origem | Menos requisições repetidas chegam ao SICAR |
| Tempo de resposta p50/p95 | Agilidade percebida em consultas |
| Tempo de exportação | Eficiência para extrações maiores |
| Taxa de cache | Proporção de consultas atendidas sem nova chamada à fonte |
| Equivalência dos resultados | O ganho de desempenho não compromete a correção |
| Custo por consulta | Sustentabilidade operacional |

A comparação deve ser justa: mesmo recorte, mesmos campos, mesma versão dos dados e condições de teste explicitadas.

## 15. Diferenciais da proposta

1. **Ataca a causa operacional:** filtra antes de transferir, em vez de apenas facilitar o download.
2. **Reduz chamadas redundantes:** cache e reutilização controlada de resultados.
3. **Atende diferentes níveis técnicos:** interface visual para usuários e API para desenvolvedores.
4. **Integra em vez de substituir:** camada complementar à infraestrutura do SICAR.
5. **Torna os dados compreensíveis:** catálogo, dicionário, proveniência e limitações.
6. **É auditável:** consultas, versões e métricas podem ser reproduzidas.
7. **Evita dependência proprietária:** tecnologias abertas e arquitetura transferível.
8. **Pode crescer gradualmente:** começa com um conjunto e um fluxo, amplia fontes e funcionalidades conforme autorização e evidências.

O diferencial não é a soma de tecnologias isoladas. É a combinação de consulta seletiva, governança de dados, redução mensurável de tráfego e distribuição interoperável.

## 16. Riscos e medidas de mitigação

| Risco | Consequência | Mitigação |
|---|---|---|
| API oficial não disponível ao proponente | Integração direta inviável no MVP | Começar por dados abertos oficiais e solicitar acesso formal em paralelo |
| Ausência de atualização incremental | Custo de atualização de cópias | Versionar snapshots e atualizar em janelas controladas |
| Dados inconsistentes entre fontes | Resultados divergentes | Registrar proveniência, versão e regra de precedência |
| Redistribuição não autorizada | Risco jurídico e institucional | Validar licença, termos e autorização antes de armazenar ou servir |
| Exposição de dados pessoais | Incidente de privacidade | Minimização, segregação, controle de acesso e revisão LGPD |
| Cache desatualizado | Resposta incorreta ou defasada | TTL por conjunto, invalidação e indicação da data de referência |
| Consultas abusivas | Sobrecarga do próprio CAR Acesso | Cotas, limites, filas e monitoramento |
| Escopo grande demais | Protótipo incompleto | Um conjunto, um caso de uso e uma exportação no MVP |
| Implantação externa sem acesso à infraestrutura | Não reduzir chamadas para todos os consumidores | Priorizar implantação governamental; medir apenas o benefício do protótipo externo sem alegar redução sistêmica |

## 17. O que precisamos confirmar com os responsáveis pelo SICAR

Estas questões são bloqueadoras para a arquitetura definitiva:

1. Existe ambiente de homologação para APIs e serviços do SICAR?
2. Quais APIs e conjuntos podem ser consumidos por proponentes externos?
3. É possível obter credenciais de teste e qual é o processo de autorização?
4. Quais são os limites, cotas, políticas de paginação e disponibilidade?
5. Há mecanismo oficial de exportação incremental, réplica de leitura ou publicação de atualizações?
6. É permitido hospedar um serviço de consulta no ambiente governamental ou em nuvem autorizada?
7. Quais campos são públicos, restritos ou pessoais?
8. Quais condições se aplicam ao armazenamento temporário e à redistribuição de dados?
9. Quais padrões técnicos e de segurança devem ser seguidos para integração ao SICAR?
10. Há interesse institucional em disponibilizar o componente como módulo reutilizável do ecossistema?

Até essas respostas serem obtidas, a proposta deve distinguir claramente a arquitetura desejada daquilo que já foi tecnicamente comprovado.

## 18. Estratégia de implantação

### Fase A — Protótipo demonstrável

- usar um conjunto oficial de dados abertos;
- executar consultas por filtros e recortes;
- produzir exportação seletiva;
- medir desempenho e tráfego;
- publicar código, documentação e evidências.

### Fase B — Piloto institucional

- obter autorização e ambiente de homologação;
- conectar adaptadores às APIs oficiais;
- testar segurança, cotas e equivalência;
- validar com pesquisadores, fiscais e técnicos;
- medir impacto em infraestrutura controlada.

### Fase C — Serviço governamental

- implantação próxima à infraestrutura oficial;
- governança conjunta com SFB/MGI e demais órgãos competentes;
- ampliação gradual de fontes e conjuntos;
- catálogo nacional versionado;
- monitoramento e suporte;
- transferência de tecnologia e capacitação.

A Fase C depende de decisão institucional, infraestrutura, autorização e governança. Não é algo que o proponente possa declarar como garantido.

## 19. Sustentabilidade e modelo de operação

A solução deve ser entregue como software livre, com código-fonte, documentação, infraestrutura reproduzível e possibilidade de operação por equipes públicas ou contratadas.

Os custos devem ser calculados a partir de:
- volume de dados e frequência de atualização;
- armazenamento e retenção;
- processamento de consultas;
- exportações simultâneas;
- tráfego de rede;
- monitoramento e suporte;
- requisitos de disponibilidade e segurança.

A arquitetura modular permite começar com infraestrutura pequena e ampliar recursos conforme demanda. O custo não deve depender de cobrança por consulta ao cidadão nem de licenças proprietárias essenciais.

## 20. Conclusão

O CAR Acesso propõe transformar o acesso ao CAR de um modelo centrado em downloads extensos e processamento individual em um modelo de **consultas granulares, filtradas, interoperáveis, rastreáveis e eficientes**.

A proposta responde diretamente aos elementos centrais do Desafio 3:
- amplia e simplifica o acesso;
- disponibiliza informações de maneira mais ágil e transparente;
- reduz a necessidade de downloads integrais;
- oferece APIs e filtros avançados;
- melhora a compreensão dos dados;
- permite análise e extração sob demanda;
- cria mecanismos para reduzir chamadas e tráfego;
- entrega tecnologia funcional e mensurável;
- preserva a governança e a infraestrutura oficial.

**A decisão técnica mais importante:** o produto deve ser concebido como uma camada de serviços de dados integrada ao SICAR, preferencialmente executada junto à infraestrutura governamental. Uma plataforma externa que apenas copie os dados e passe a atendê-los por conta própria pode facilitar a vida de alguns usuários, mas não resolve necessariamente o problema sistêmico de carga do SICAR. A proposta só poderá afirmar redução de carga institucional depois de demonstrar essa redução em ambiente e condições autorizados.

---

## Referências oficiais e técnicas iniciais

1. [Briefing dos Desafios — InovaCAR, Ciclo 1](https://repositorio.enap.gov.br/server/api/core/bitstreams/61b61be7-bdfd-4ab6-b982-3c6661319b30/content) — especialmente Desafio 3, páginas 10–12.
2. [Página oficial do InovaCAR — Enap](https://desafios.enap.gov.br/desafios/inova-car/).
3. [SICAR — Infraestrutura Nacional de Dados](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar).
4. [Catálogo Conecta gov.br — API SICAR Imóvel](https://www.gov.br/conecta/catalogo/apis/sicar-imovel).
5. [Catálogo Conecta gov.br — API SICAR Demonstrativo](https://www.gov.br/conecta/catalogo/apis/api-sicar-demonstrativo).
6. [Catálogo Conecta gov.br — API SICAR Tema](https://www.gov.br/conecta/catalogo/apis/sicar-tema).
7. [Portal Brasileiro de Dados Abertos](https://dados.gov.br/).
8. [Lei nº 13.709/2018 — Lei Geral de Proteção de Dados Pessoais](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm).

**Nota de validação:** as tecnologias e os contratos de API descritos neste documento são propostas. A disponibilidade de endpoints, campos, credenciais, permissões, limites, dados de teste e autorização para replicação/redistribuição ainda precisa ser confirmada. Nenhum teste de integração ou redução de carga é declarado como realizado neste documento.
