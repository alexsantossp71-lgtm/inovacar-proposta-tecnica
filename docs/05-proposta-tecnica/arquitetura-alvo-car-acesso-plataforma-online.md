# Arquitetura-alvo — CAR Acesso como plataforma on-line

**Projeto:** InovaCAR — Desafio 3  
**Componente:** CAR Acesso  
**Versão:** 1.0 — 12/12/2026  
**Status:** decisão arquitetural aprovada para orientar o desenvolvimento; implantação pública ainda não realizada.

## 1. Decisão de produto

O produto final do CAR Acesso será uma plataforma web acessível pela internet, por navegador, sem exigir que o cidadão, pesquisador, consultor ou técnico instale Python, DuckDB, bibliotecas GIS ou arquivos de dados no próprio computador.

O aplicativo local existente passa a ser classificado como **protótipo funcional e ambiente de desenvolvimento/validação**. Seu código, testes, contratos de API, lógica de filtros, importação, proveniência e tratamento geográfico serão reaproveitados quando adequados. A execução local não será a forma principal de distribuição do produto.

A plataforma permitirá que o usuário selecione critérios, visualize uma prévia dos resultados, escolha campos e solicite consultas ou exportações seletivas. O serviço processará as solicitações no backend e entregará somente os dados autorizados e necessários.

## 2. Objetivos e princípios

1. Acesso pelo navegador, sem instalação local.
2. Consultas seletivas antes de qualquer exportação.
3. Minimização do volume transferido e do processamento desnecessário.
4. Separação entre interface pública, API, processamento, armazenamento e administração.
5. Uso prioritário de padrões abertos e componentes com possibilidade de operação por órgãos públicos.
6. Proveniência e data de referência visíveis em cada conjunto e resultado.
7. Segurança, privacidade, limites de uso e auditoria desde o desenho.
8. Escalabilidade gradual, comprovada por testes e métricas.
9. Não depender de cópia paralela não autorizada dos dados oficiais.
10. Não afirmar integração oficial ou redução da carga do SICAR sem homologação e medição em ambiente autorizado.

## 3. Arquitetura lógica proposta

~~~text
Usuários / Navegadores
        |
        v
DNS + HTTPS + proteção de borda / rate limiting
        |
        v
Frontend Web responsivo
        |
        v
API Gateway / FastAPI
        |
        +--------------------+
        |                    |
        v                    v
Autenticação e perfis     Catálogo / metadados
        |                    |
        +----------+---------+
                   |
                   v
          Serviço de consulta
                   |
        +----------+-----------+
        |          |           |
        v          v           v
 PostgreSQL +   Cache       Fila de tarefas
 PostGIS        controlado  para exportações
        |                      |
        |                      v
        |                Workers de exportação
        |                      |
        +----------------------+
                   |
                   v
       Armazenamento temporário de arquivos
                   |
                   v
       Download autenticado e com expiração

Adaptadores de fonte autorizada
        |
        +---- APIs oficiais do SICAR, quando autorizadas
        +---- Dados abertos oficiais e snapshots licenciados
        +---- Fontes complementares com licença validada

Observabilidade:
logs estruturados + métricas + alertas + trilha de auditoria
~~~

A arquitetura é lógica, não uma declaração de infraestrutura já contratada ou implantada. O desenho físico (nuvem, datacenter governamental, Kubernetes ou máquinas virtuais) será definido após conhecer os requisitos do órgão responsável, os volumes, as cotas e os padrões de segurança.

## 4. Componentes e responsabilidades

### 4.1. Frontend web

Responsabilidades:
- apresentar catálogo e dicionário de dados;
- permitir filtros por atributos e território;
- permitir seleção de campos;
- exibir estimativa de volume quando tecnicamente possível;
- apresentar prévia paginada;
- mostrar fonte, versão, data de referência e limitações;
- solicitar exportações e acompanhar seu estado;
- apresentar mapa apenas quando a camada possuir geometria e referência espacial válidas.

O frontend nunca receberá credenciais das fontes oficiais nem acesso direto ao banco de dados.

### 4.2. API e serviços de aplicação

O FastAPI atual poderá ser evoluído para atender:
- consulta paginada;
- catálogo e metadados;
- validação e normalização dos filtros;
- seleção de campos permitidos;
- consultas espaciais com limites de extensão e complexidade;
- solicitação e acompanhamento de exportações;
- autenticação, autorização e cotas;
- métricas de operação e auditoria.

A API pública deverá ter contratos versionados, documentação OpenAPI, respostas de erro consistentes e limites explícitos. Endpoints administrativos não serão expostos como endpoints públicos.

### 4.3. Banco de dados geográfico

**Destino recomendado para o serviço multiusuário:** PostgreSQL com PostGIS.

Justificativas:
- concorrência transacional e múltiplas conexões;
- índices espaciais GiST;
- consultas SQL com filtros combinados;
- controle de acesso no banco;
- particionamento e réplicas de leitura, quando justificadas;
- ecossistema maduro para operação de serviços web geográficos.

DuckDB será mantido como ferramenta útil para ingestão, validação, exploração analítica, preparação de dados e testes locais. Não será automaticamente tratado como banco transacional multiusuário do portal público.

A migração não deve ser feita por substituição cega. Será necessário comparar tipos, semântica, resultados espaciais, precisão numérica, índices, planos de execução e desempenho.

### 4.4. Cache

O cache poderá começar com cache de aplicação ou PostgreSQL e evoluir para Redis se os testes justificarem.

Cada chave deverá considerar, no mínimo:
- conjunto e versão dos dados;
- filtros normalizados;
- campos solicitados;
- parâmetros espaciais;
- perfil/permissões relevantes;
- versão da API.

Respostas de dados restritos não poderão ser reutilizadas entre perfis sem validação de autorização. O TTL e a invalidação serão definidos por conjunto e política de atualização. A interface informará a data de referência, evitando apresentar cache como dado em tempo real.

### 4.5. Exportações assíncronas

Consultas pequenas poderão responder de forma síncrona e paginada. Exportações grandes deverão seguir fluxo assíncrono:
1. validar usuário, finalidade aplicável, filtros, campos e cotas;
2. estimar volume/custo quando possível;
3. registrar a solicitação;
4. enfileirar o trabalho;
5. processar em worker isolado;
6. gerar arquivo em armazenamento temporário;
7. disponibilizar link protegido;
8. expirar e eliminar o arquivo conforme política;
9. registrar conclusão, falha, tamanho e parâmetros sanitizados.

CSV, GeoJSON, GeoPackage e Parquet são formatos candidatos. A disponibilidade de cada formato dependerá dos dados, dos limites e das condições de redistribuição.

## 5. Fontes de dados e integração com o SICAR

A arquitetura terá adaptadores desacoplados da interface e do motor de consulta.

Ordem de preferência:
1. APIs oficiais do SICAR, em ambiente e com credenciais formalmente autorizados;
2. conjuntos oficiais de dados abertos, com licença, versão e condições de uso verificadas;
3. snapshots de fontes autorizadas, com atualização e proveniência documentadas.

Não presumir que a existência de uma API no catálogo Conecta gov.br autoriza qualquer pessoa a consumi-la. A integração autenticada depende de elegibilidade, credenciais, autorização, cotas e homologação.

Não contornar autenticação, CAPTCHA, controles técnicos ou termos de uso. Não replicar nem redistribuir dados cuja licença ou autorização não permita isso.

A plataforma deve distinguir:
- consulta direta à fonte oficial;
- consulta a snapshot autorizado;
- resultado em cache;
- dado derivado ou agregado pela plataforma.

Essa distinção será visível nos metadados e nas respostas.

## 6. Segurança, privacidade e governança

Antes de qualquer exposição pública:
- classificar os campos em públicos, restritos e pessoais;
- definir base legal, finalidade e necessidade de tratamento;
- implementar autenticação onde necessária e autorização por perfil;
- aplicar princípio do menor privilégio;
- proteger segredos no backend;
- exigir HTTPS;
- limitar taxa, concorrência, paginação, geometria e exportações;
- validar entradas e consultas;
- impedir SQL injection por consultas parametrizadas e listas de campos permitidos;
- registrar eventos de segurança e exportações sem gravar segredos ou dados pessoais desnecessários;
- definir retenção e descarte;
- implementar backup e teste de restauração;
- realizar análise de vulnerabilidades e teste de segurança;
- definir resposta a incidentes e responsáveis operacionais.

A consulta pública não deve expor automaticamente todo campo disponível no conjunto. A classificação e a autorização de cada atributo e operação precisam ser documentadas.

## 7. Escalabilidade e desempenho

A escalabilidade será evolutiva e orientada por medição.

Controles previstos:
- índices B-tree para filtros frequentes;
- índices espaciais GiST;
- estatísticas e planos de execução revisados;
- paginação por cursor para conjuntos grandes, quando apropriado;
- limites de área e complexidade de geometrias;
- limites por usuário, IP e chave de API;
- filas para tarefas demoradas;
- workers escaláveis independentemente da API;
- cache com invalidação;
- armazenamento de arquivos com expiração;
- réplicas de leitura ou particionamento somente após evidência de necessidade.

Não definir capacidade nacional, usuários simultâneos ou SLA sem ensaio de carga representativo e infraestrutura conhecida.

## 8. Observabilidade e indicadores

A operação deverá coletar, no mínimo:
- latência p50, p95 e p99 por endpoint;
- taxa de erro e timeout;
- consultas por conjunto e tipo;
- quantidade de linhas lidas e retornadas, quando mensurável;
- bytes retornados e exportados;
- duração e estado das exportações;
- profundidade e idade da fila;
- uso de CPU, memória, armazenamento e conexões;
- taxa de acerto do cache;
- data de atualização de cada conjunto;
- falhas de adaptadores de fonte.

Os logs deverão ser estruturados e sanitizados. Métricas não devem conter CPF, nomes de titulares, tokens ou payloads pessoais.

Para demonstrar benefício ao Desafio 3, comparar casos equivalentes, mesma versão dos dados e mesmos filtros, medindo bytes transferidos, tempo, chamadas à origem e equivalência dos resultados. Só atribuir redução de carga ao SICAR quando houver instrumentação e ambiente autorizado que permitam medi-la.

## 9. Plano de evolução do protótipo existente

### Etapa 0 — Congelar e preservar a referência
- manter a branch atual do MVP local e seu PR sem mesclar;
- preservar os testes e o conjunto Campinas como fixture de desenvolvimento, respeitando licença;
- marcar explicitamente o app atual como protótipo local;
- não expor a porta local à internet.

### Etapa 1 — Contratos e separação de camadas
- separar rotas, serviços de domínio, repositórios e adaptadores de dados;
- definir contratos de consulta independentes do DuckDB;
- criar testes de contrato para filtros, paginação, seleção de campos e recortes;
- manter DuckDB como adaptador inicial de validação.

### Etapa 2 — PostgreSQL/PostGIS
- definir modelo relacional e geográfico;
- criar migrações versionadas;
- importar uma amostra autorizada de Campinas;
- criar índices e validar SRID/geometrias;
- comparar resultados com o protótipo DuckDB;
- medir planos e latências.

### Etapa 3 — Portal web multiusuário
- adaptar a interface para API remota;
- implementar identidade, perfis, cotas e proteção de rotas;
- introduzir limites e proteção de abuso;
- criar testes de integração e segurança.

### Etapa 4 — Exportação e cache
- fila e workers;
- armazenamento temporário protegido;
- expiração e descarte;
- cache versionado e invalidável;
- testes de concorrência e falha.

### Etapa 5 — Homologação e operação
- obter autorização para fonte/API oficial;
- testar integração em homologação;
- validar licenças e governança;
- executar testes de carga, segurança, backup e restauração;
- definir monitoramento, suporte, SLA e custos;
- implantar em ambiente autorizado.

### Etapa 6 — Piloto público controlado
- publicar inicialmente escopo e conjuntos aprovados;
- estabelecer limites conservadores;
- acompanhar métricas e incidentes;
- ampliar capacidade e cobertura somente com evidência.

## 10. Critérios de aceite da plataforma on-line

A plataforma não será considerada pronta para acesso público amplo até que:
- [ ] frontend funcione por HTTPS em domínio público;
- [ ] nenhum usuário precise instalar dependências;
- [ ] API e banco estejam hospedados em ambiente administrado;
- [ ] banco geográfico suporte concorrência e tenha índices validados;
- [ ] perfis e autorização estejam implementados;
- [ ] campos e conjuntos publicados tenham classificação e autorização;
- [ ] consultas seletivas e paginação estejam testadas;
- [ ] exportações tenham fila, limites, proteção e expiração;
- [ ] logs, métricas, alertas e auditoria estejam ativos;
- [ ] backup e restauração tenham sido testados;
- [ ] testes de carga e segurança tenham sido aprovados;
- [ ] licenças e condições de redistribuição estejam verificadas;
- [ ] política de privacidade, termos de uso e contato operacional estejam publicados;
- [ ] integração SICAR seja descrita exatamente conforme o nível de autorização e homologação obtido;
- [ ] qualquer alegação de redução de carga esteja apoiada por medição reproduzível.

## 11. O que não será feito nesta etapa

- Não publicar diretamente o protótipo local como se fosse serviço seguro.
- Não abrir DuckDB ou portas de desenvolvimento para a internet.
- Não colocar credenciais de API no frontend.
- Não copiar toda a base nacional sem justificativa, autorização e arquitetura de atualização.
- Não afirmar acesso autenticado ao SICAR antes da autorização.
- Não prometer escala nacional ou disponibilidade sem testes.
- Não declarar o sistema pronto para produção apenas porque os testes unitários passaram.

## 12. Decisões pendentes que dependem de informação externa

1. Ambiente de hospedagem permitido pelo órgão ou pelo edital.
2. APIs, dados, campos, credenciais e cotas oficialmente disponíveis.
3. Regras de atualização, armazenamento e redistribuição.
4. Volume e frequência de atualização dos conjuntos.
5. Classificação de acesso e requisitos LGPD.
6. Público, perfis e necessidades de autenticação.
7. Meta de disponibilidade e capacidade.
8. Custos e responsabilidade de operação.

Até que essas respostas existam, PostgreSQL/PostGIS, cache, fila e infraestrutura web são escolhas-alvo para validação, não serviços já provisionados.

## 13. Relação com o MVP local

O MVP existente continua útil para:
- validar a lógica de filtros;
- verificar a qualidade e a proveniência dos dados;
- comparar resultados espaciais;
- desenvolver a experiência de consulta;
- gerar fixtures e testes reproduzíveis;
- servir de referência para a migração.

O MVP local não deve ser confundido com o portal público. O banco DuckDB e a interface atual não devem ser simplesmente expostos na internet. A migração para a arquitetura on-line exige adaptação, testes, segurança e implantação próprios.

## 14. Referências técnicas iniciais

- PostgreSQL: https://www.postgresql.org/docs/
- PostGIS: https://postgis.net/documentation/
- FastAPI: https://fastapi.tiangolo.com/
- OpenAPI: https://www.openapis.org/
- DuckDB: https://duckdb.org/docs/
- Consulta Pública do CAR: https://consulta.car.gov.br/
- Catálogo Conecta gov.br — SICAR: https://www.gov.br/conecta/catalogo/apis
- Lei Geral de Proteção de Dados: https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm

---

**Conclusão:** o CAR Acesso será desenvolvido como serviço web público, mas sua implantação deverá ocorrer em ambiente autorizado e com governança compatível com os dados. O protótipo local é uma etapa de validação e não o produto final.
