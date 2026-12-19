# Auditoria de licença e publicação dos dados CAR — 19/12/2026

**Data da verificação:** 19/12/2026  
**Ambiente:** produção, `https://inovacar-proposta-tecnica.vercel.app`  
**Escopo:** fontes CAR cadastradas para o protótipo Campinas/SP.  
**Resultado:** dados públicos e downloads municipais estão institucionalmente descritos; a licença específica e os termos de redistribuição do conjunto efetivamente ingerido continuam sem confirmação.

## 1. Evidências oficiais consultadas

1. [Consulta Pública do CAR](https://consulta.car.gov.br/): a página institucional permite consulta pública e direciona para downloads e painéis.
2. [Sobre a Consulta Pública](https://consulta.car.gov.br/about): descreve a finalidade de transparência e acesso às informações do SICAR, inclusive download estruturado e geosserviços.
3. [Geosserviços da Consulta Pública](https://consulta.car.gov.br/geoservices): apresenta seleção regional para downloads e contém apenas o texto-placeholder “Texto destinado a exibição das informações relacionadas à licença de uso”; não foi encontrada uma licença efetiva nesse conteúdo.
4. [Dataprev — Nova plataforma amplia consulta a dados públicos do CAR](https://www.dataprev.gov.br/central-de-conteudos/noticias/nova-plataforma-amplia-consulta-dados-publicos-do-car): noticia consulta até o nível do imóvel e download de feições ambientais geoespaciais filtradas por município.
5. [Governo Digital — SICAR](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar): descreve o SICAR, suas bases legais, APIs e conjunto de dados abertos.
6. [FAQ oficial — Dados e informações do CAR](https://www.gov.br/car/pt-br/canais_atendimento/perguntas-frequentes/dados-e-informacoes): indica fontes institucionais para consulta e download de informações declaradas.

**Interpretação:** a disponibilidade pública para consulta e download é evidência de transparência e acesso, mas não substitui a identificação da licença aplicável ao arquivo específico, nem comprova automaticamente permissão de redistribuição, espelhamento, uso comercial ou coleta automatizada.

## 2. Verificação técnica da produção

Rotas consultadas em produção em 19/12/2026:

- `GET /api/v1/health`: API respondeu `status=ok`, backend PostGIS.
- `GET /api/v1/semantic/sources`: `source_count=32`, `registered_dataset_count=26`, com 26 registros de conjuntos locais.
- `GET /api/v1/semantic/catalog`: catálogo semântico respondeu normalmente.
- `GET /api/v1/search/source-health?municipality=Campinas`: diagnóstico da fonte IBAMA/CAR respondeu `available`, município Campinas/SP, geometria Polygon e CRS EPSG:4326.
- `GET /api/v1/coverage/map?municipality=Campinas&uf=SP&offset=0&limit=1`: retornou uma feição e informou `matched_count=5410`, `returned_count=1`, `has_more=true`, `complete=false`.

O valor 5.410 é um contador diagnóstico da fonte; não deve ser divulgado como número de imóveis únicos, cobertura integral ou conjunto completo.

### Situação das licenças registradas

A rota `/api/v1/semantic/sources` retornou 26 conjuntos cadastrados. Destes, **25 estão com `source_license = "Pendente de confirmação"`**. Isso inclui os arquivos CSV, GeoPackages e tabelas de dicionário associados ao pacote CAR Campinas.

Nenhum desses 25 registros deve ser reclassificado como CC-BY, CC0, domínio público ou outra licença por inferência. A ausência de um texto de licença no portal consultado também não deve ser interpretada como proibição; significa apenas que a evidência disponível ainda não resolve a questão.

### Campos e dados pessoais

Na inspeção dos nomes de campos expostos no registro dos 26 conjuntos, não foram encontrados campos com nomes explícitos correspondentes a CPF, CNPJ, nome, proprietário, possuidor, e-mail ou telefone. Essa verificação de metadados não prova, por si só, que todo o conteúdo esteja livre de dados pessoais: a amostra e os atributos completos precisam ser revisados antes de novos conjuntos serem publicados.

## 3. Decisões obrigatórias para o produto

1. Manter a licença de cada conjunto como pendente até obter evidência documental específica do conjunto e da versão.
2. Não adicionar licença aberta presumida nos metadados, documentação, interface ou materiais de divulgação.
3. Não disponibilizar links de download dos arquivos originais enquanto a permissão de redistribuição não estiver confirmada.
4. Separar acesso de consulta à fonte oficial de republicação/espelhamento dos dados no InovaCAR.
5. Registrar origem, URL, data de aquisição, versão, hash, formato, CRS, dicionário e condições de uso.
6. Minimizar os atributos retornados e não expor dados pessoais ou dados identificáveis desnecessários.
7. Manter avisos de que os dados CAR são declaratórios e não comprovam propriedade, posse ou regularidade ambiental.

## 4. Próximas ações técnicas

- [ ] Identificar a licença e os termos vinculados ao pacote `dados-car-campinas-v1` efetivamente ingerido.
- [ ] Verificar se os termos permitem armazenamento, processamento, exibição pública e redistribuição dos arquivos/derivados.
- [ ] Fazer inspeção de conteúdo real dos CSV/GPKG e confirmar ausência de atributos pessoais ou sensíveis.
- [ ] Documentar a decisão por dataset_id, sem aplicar uma licença genérica a todo o pacote.
- [ ] Caso a redistribuição não esteja explicitamente autorizada, restringir a aplicação a consultas/derivações permitidas e manter link para a fonte oficial, após validação dos termos.

## 5. Limite desta auditoria

Esta é uma auditoria técnica de evidências públicas e metadados de produção, não um parecer jurídico. Nenhuma licença foi concedida ou inferida por este documento. A integração só deve avançar para redistribuição ampla após resolver a licença e a finalidade de uso dos conjuntos concretos.
