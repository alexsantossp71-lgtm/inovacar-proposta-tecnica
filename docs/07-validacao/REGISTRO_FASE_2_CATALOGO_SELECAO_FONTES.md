# Registro de implementação — Fase 2: catálogo e seleção automática de fontes

**Status:** primeira entrega implementada em branch, aguardando integração das PRs anteriores  
**Data:** 15/12/2026  
**PR:** [#10 — Implementa catálogo e seleção automática conservadora de fontes](https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/pull/10)  
**Dependências:** PR #9 (plano estruturado) e PR #7 (paginação e integridade do BI)

## 1. O que foi entregue

A primeira fatia da Fase 2 cria um catálogo único para duas classes de fonte:

1. **Adaptadores remotos configurados**
   - IBAMA CAR_NACIONAL via ArcGIS Feature Service, selecionado como fonte primária de perímetros.
   - SICAR público via WFS, selecionado como fallback condicional e restrito à UF de São Paulo.
2. **Conjuntos já registrados no PostGIS**
   - Metadados do conjunto, campos disponíveis, quantidade de registros, tipo de geometria, SRID/EPSG, versão, captura, licença, URL, arquivo e hash quando presentes.
   - Tema candidato extraído dos identificadores/nomes dos arquivos; cobertura municipal exige metadado territorial explícito e validado.
   - Capacidades derivadas da presença efetiva de campos e geometria.

O catálogo é disponibilizado em `GET /api/v1/semantic/sources`. A resposta distingue adaptadores configurados de conjuntos carregados no banco.

## 2. Política de seleção

O plano estruturado de pesquisa agora recebe um bloco `source_selection` com:

- fonte primária de perímetros;
- fallback condicional;
- camadas locais de enriquecimento compatíveis;
- camadas candidatas para critérios bloqueados;
- justificativa de cada decisão;
- critérios que continuam impedidos;
- estado de execução e lista separada de fontes tentadas, respondidas e com falha.

A seleção segue regras conservadoras:

- IBAMA ArcGIS é a fonte primária de perímetros.
- A UF é resolvida pelo serviço oficial do IBGE antes da consulta.
- SICAR WFS só é acionado quando a UF resolvida é SP e a fonte primária falha, ou não devolve geometria sem uma contagem oficial igual a zero.
- Uma resposta do IBAMA com contagem confirmada igual a zero é tratada como resultado vazio válido; não dispara fallback.
- Camadas locais só são usadas no enriquecimento quando possuem geometria, código CAR, município e cobertura municipal candidata compatível com o município pesquisado.
- Metadado de cobertura ausente ou não validado não libera camadas locais para enriquecimento municipal.

## 3. O que ainda fica bloqueado

A descoberta de uma camada temática não significa que o critério já pode ser calculado. Exemplos:

- Hidrografia pode ser listada como camada candidata, mas a distância entre perímetro CAR e rede hidrográfica não é executada sem método espacial, unidade e limiar validados.
- Vegetação nativa pode ser listada como camada candidata, mas percentuais por imóvel exigem método de interseção e denominador definidos.
- Área total do imóvel em hectares continua bloqueada enquanto a unidade original não estiver confirmada ou não houver cálculo geométrico independente validado.
- Bairros e distritos permanecem bloqueados sem polígonos oficiais de limites.

## 4. Proveniência e confiabilidade

A API registra separadamente:

- fontes selecionadas para a consulta;
- fontes cuja chamada foi iniciada;
- fontes que retornaram uma resposta;
- fontes cuja tentativa falhou;
- conjuntos locais efetivamente consultados;
- total de registros reportado por cada camada temática;
- linhas e geometrias efetivamente carregadas por camada;
- estado de completude, interrupção, truncamento e limite operacional;
- erros ocorridos durante a consulta.

A interface apresenta essa distinção. Não deve chamar uma fonte de “consultada” apenas por ela constar como candidata.

Uma camada marcada como `registered` significa que seus metadados estão cadastrados. Um adaptador marcado como `configured` significa que existe código para consultá-lo. Nenhum desses estados comprova disponibilidade em tempo real, atualização, cobertura integral ou validação em todas as localidades.

## 5. Validações automatizadas adicionadas

- Registro dos adaptadores IBAMA e SICAR e suas condições de uso.
- Inferência conservadora de tema e município por nome de arquivo.
- Seleção por município, incluindo primário, fallback e camadas de enriquecimento.
- Bloqueio de distrito sem limite oficial e de hidrográfica sem método.
- Endpoint do catálogo com adaptadores e camadas registradas.
- Execução respeitando as fontes selecionadas.
- Rastreio de tentativas, respostas e falhas.
- Fallback após contagem ausente e resposta vazia, com proveniência e denominador substituídos pelos dados efetivamente retornados pelo WFS.
- Preservação de resultado vazio quando a fonte primária confirma zero registros.
- Paginação das camadas temáticas locais em páginas de até 500 registros, com limite agregado de 10.000 linhas temáticas por pesquisa.
- Identificação de camadas temáticas completas, parciais, truncadas, não consultadas por limite e interrompidas por erro.
- Teste de paginação com 501 registros em duas chamadas e teste de falha na segunda página, mantendo a fonte explicitamente parcial.

A CI do commit `10d874b5ae275bac66766abdde3dbfdb68290453` passou em Python 3.12 e 3.13. Mudanças documentais posteriores devem preservar a referência ao commit efetivamente testado.

## 6. Próximas entregas da Fase 2

1. Ampliar adaptadores para fontes oficiais ambientais e administrativas que tenham URL, licença, cobertura, escala e semântica verificadas.
2. Normalizar os metadados de cobertura com limites oficiais, não apenas convenções de nomes de arquivos.
3. Implementar cache com versão, data de referência e política de expiração por fonte.
4. Definir timeouts, repetição controlada e circuit breaker por adaptador.
5. Preservar proveniência por atributo e por feição, incluindo data de referência e transformações geométricas.
6. Criar monitoramento de disponibilidade e latência por fonte e UF.
7. Acrescentar testes de integração com respostas versionadas das fontes reais e validação ponta a ponta da pesquisa.

**Conclusão:** esta entrega estabelece o primeiro mecanismo operacional de seleção automática, mas ainda não representa um orquestrador geral para todas as fontes territoriais. A expansão só deve ocorrer quando cada nova fonte tiver cobertura, atributos, semântica e método de uso documentados e testados.


## 7. Cadastro explícito de cobertura territorial

A inferência automática de município por nome de arquivo ou ID de conjunto foi removida. O nome `SP_Campinas_APP.gpkg`, por exemplo, não prova que a camada represente todo o município nem que seus limites tenham sido conferidos.

A ingestão aceita `--coverage-json caminho.json`. O objeto é armazenado com os metadados do conjunto e segue o esquema `1.0.0`:

```json
{
  "schema_version": "1.0.0",
  "scope": "municipality",
  "completeness": "complete",
  "municipality": {"name": "Campinas", "uf": "SP", "ibge_code": "3509502"},
  "boundary": {
    "provider": "IBGE",
    "source_id": "ibge_intramunicipal_boundaries_2022_sp",
    "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
    "reference_year": 2022
  },
  "validation": {
    "status": "validated",
    "method": "spatial_overlay_review",
    "validated_at": "AAAA-MM-DD",
    "reviewed_by": "identificador-da-equipe-responsavel"
  }
}
```

O exemplo define o formato; não afirma que a validação dos dados atualmente carregados já tenha sido executada. Só é aceito como cobertura municipal quando há identificação IBGE, limite oficial identificável por URL e versão, completude declarada, método de revisão reconhecido, data e responsável. Metadados ausentes, incompletos ou não validados permanecem como `missing` ou `provided_but_unverified` e não liberam a camada para enriquecimento ou inferência automática.

Exemplo de ingestão:

```powershell
python -m app.ingest .\\dados\\camada.gpkg --fonte "Fonte oficial" --url "https://exemplo.gov.br/metadados" --licenca "Conforme origem" --versao "2022" --coverage-json .\\metadados\\campinas.json
```

### Referência oficial intramunicipal catalogada

O IBGE publica a Malha de Distritos, Subdistritos e Bairros do Censo 2022; o diretório oficial de downloads de distritos em São Paulo contém GeoPackage. Essa fonte está cadastrada como `published_not_ingested`: ainda não está carregada nem habilitada como recorte espacial.

- Downloads GeoPackage — distritos de SP: https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/
- Consulta de metadados espaciais da Prefeitura de Campinas: https://portal-adm.campinas.sp.gov.br/servico/consultar-metadados-espaciais
- Catálogo municipal de metadados: https://campinas.sp.gov.br/sites/metadadosgeoespaciais

A malha do Censo 2022 é uma referência oficial da base territorial estatística, não uma autorização para presumir que todo bairro, subprefeitura ou região administrativa tenha o mesmo polígono. Antes de habilitar Sousas, Joaquim Egídio ou Barão Geraldo, é necessário importar o produto, identificar códigos/feições, confrontar a divisão administrativa e a legislação municipal vigente, registrar a referência e testar as geometrias. A Prefeitura informa que os metadados permitem verificar origem, datas, projeção e construção das camadas e que a disponibilização para download é gradual; cada camada precisa ser inspecionada individualmente.

### Efeito funcional

- Pesquisa com município digitado continua possível sem metadados locais de cobertura.
- Pesquisa sem localidade só assume um município quando exatamente uma cobertura explícita, completa e validada está registrada.
- O mapa sem município deixa de deduzir escopo pelo nome do arquivo; sem cobertura validada, retorna HTTP 409 e exige localidade informada.
- Camadas locais para enriquecimento exigem cobertura validada, geometria, código CAR e município compatível.
- Dados carregados não são apagados nem regravados; deixam apenas de receber uma afirmação territorial não comprovada.
