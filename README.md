# InovaCAR — Pesquisa e proposta técnica

Repositório de trabalho para estudar o edital InovaCAR (Ciclo 1), compreender os problemas do Cadastro Ambiental Rural (CAR) e do SICAR, comparar os três desafios e desenvolver uma proposta sustentada por evidências e um protótipo funcional.

> **Estado do projeto (17/12/2026):** o CAR Acesso possui um protótipo web implantado na Vercel, conectado ao PostgreSQL/PostGIS e com consultas territoriais demonstráveis para Campinas. A versão implantada continua sendo um protótipo técnico: não deve ser tratada como serviço público institucional nem como plataforma pronta para uso amplo. A arquitetura-alvo, com autenticação, autorização, cotas, auditoria, exportações protegidas, observabilidade e homologação, está documentada em `docs/05-proposta-tecnica/arquitetura-alvo-car-acesso-plataforma-online.md`. A implantação do protótipo não comprova integração autenticada ao SICAR, autorização de redistribuição de todos os dados, segurança operacional completa ou redução da carga dos serviços oficiais.

## Objetivo

Construir uma proposta tecnicamente demonstrável, aderente ao edital e fundamentada em documentação oficial, dados verificáveis, testes de integração e validação com usuários e especialistas.

## Direção de produto aprovada

O projeto está direcionado ao **Desafio 3 — ampliar e simplificar o acesso aos dados do CAR**. O produto-alvo é o CAR Acesso como plataforma web on-line: o público acessará o serviço pelo navegador, sem instalar dependências ou baixar bases completas para realizar consultas pontuais. A plataforma deverá filtrar no backend, apresentar prévias e entregar somente os campos e recortes autorizados.

A arquitetura deverá ser integrada às fontes oficiais e, preferencialmente, implantada junto à infraestrutura governamental do SICAR ou em ambiente formalmente autorizado. A implantação pública, o acesso a APIs autenticadas e qualquer alegação de redução da carga do SICAR dependem de autorização, homologação e medição. O protótipo local atual é uma etapa de validação, não o produto final.

## Princípios de trabalho

1. **Evidência antes de decisão:** separar fatos documentados, hipóteses, dúvidas e decisões.
2. **Fontes oficiais primeiro:** edital, briefing, manual, Plataforma Desafios, SICAR, Conecta gov.br e dados.gov.br.
3. **Não presumir acesso:** autenticação, autorização, limites, disponibilidade, licenças e condições de uso das APIs serão verificados.
4. **Não expor dados pessoais:** consultas identificáveis e dados protegidos exigem análise jurídica, finalidade legítima e controles apropriados.
5. **Protótipo executável:** demonstrar fluxos reais com dados e integrações identificados; não confundir telas estáticas com funcionamento.
6. **Rastreabilidade:** registrar origem, data de acesso, versão, limitações e evidências dos testes.
7. **Revisão incremental:** mudanças relevantes documentadas em commits e decisões registradas.

## Estrutura

- `docs/01-edital-e-regulamento/originais/`: índice dos PDFs oficiais, links diretos, licença e controle de integridade (binários ainda pendentes de cópia).
- `docs/01-edital-e-regulamento/`: análises do edital e do Manual, fontes e checklist de conformidade.
- `docs/02-analise-dos-desafios/`: comparação dos três desafios e critérios de decisão.
- `docs/03-car-sicar/`: contexto do CAR/SICAR e inventário de fontes.
- `docs/04-dados-e-apis/`: dados, APIs, acesso, contratos e limitações.
- `docs/05-proposta-tecnica/`: problema, usuários, hipótese de solução e diferenciais.
  - [Proposta técnica — CAR Acesso para o Desafio 3](docs/05-proposta-tecnica/solucao-desafio-3-plataforma-acesso-inteligente.md).
- `docs/06-arquitetura/`: arquitetura, segurança, desempenho e operação.
- `docs/07-validacao/`: plano de testes, evidências e critérios de aceite.
- `planning/`: roadmap, backlog e registro de decisões.
- `prototype/car-acesso/`: protótipo do CAR Acesso (FastAPI, DuckDB local de preparação, adaptador PostgreSQL/PostGIS e migrador retomável para Windows). Consulte o [guia do protótipo](prototype/car-acesso/README.md) e o [manual de migração no Windows](prototype/car-acesso/docs/manual-migracao-windows.md).
- `docs/relatorios/migracao-campinas-postgis.md`: relatório técnico da migração local para PostgreSQL/PostGIS e validação da aplicação.
- [Arquitetura-alvo — plataforma on-line](docs/05-proposta-tecnica/arquitetura-alvo-car-acesso-plataforma-online.md): arquitetura e etapas para evoluir o protótipo em serviço web público.
- `docs/07-validacao/validacao-fonte-publica-car.md`: evidências sobre a nova Consulta Pública do CAR e estratégia de obtenção de amostras oficiais.
- `research/`: diário de pesquisa e evidências técnicas.

## Cronograma oficial identificado

A página oficial da Enap apresenta cronograma atualizado em **08/12/2026**, com inscrições até **22/01/2027**. As datas devem ser acompanhadas na Plataforma Desafios, pois a organização pode publicar atualizações.

Fonte: [Plataforma Desafios — InovaCAR](https://desafios.enap.gov.br/desafios/inova-car/).

## Fontes oficiais de partida

- [Página oficial do InovaCAR — Enap](https://desafios.enap.gov.br/desafios/inova-car/)
- [Registro e documentos do InovaCAR — Repositório Enap](https://repositorio.enap.gov.br/items/74223967-43d5-42a1-8bb5-7f433d1e2c5e/full)
- [Edital nº 299/2026 — PDF](https://repositorio.enap.gov.br/server/api/core/bitstreams/4ff759b6-0cfb-42b5-8d6e-caca04c64ff5/content)
- [SICAR — Infraestrutura Nacional de Dados](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar)
- [Catálogo de APIs governamentais — SICAR Demonstrativo](https://www.gov.br/conecta/catalogo/apis/api-sicar-demonstrativo)
- [Catálogo de APIs governamentais — SICAR Tema](https://www.gov.br/conecta/catalogo/apis/sicar-tema)
- [Consulta pública do CAR](https://consulta.car.gov.br/)

## Próximas etapas

1. Extrair e conferir todos os requisitos do edital, briefing, manual e cronograma atualizado.
2. Comparar os três desafios usando os critérios oficiais e as capacidades técnicas necessárias.
3. Inventariar APIs e conjuntos de dados, incluindo autenticação, documentação, limites, cobertura e termos de uso.
4. Formular o problema específico e validar a lacuna que a solução pretende resolver.
5. Definir arquitetura mínima e construir um protótipo funcional.
6. Testar, documentar resultados e preparar demonstração e pitch dentro dos limites do edital.

## Situação das evidências

Este repositório começa com links oficiais e informações de orientação. A presença de um link no inventário **não significa** que a API foi testada, que o acesso foi concedido ou que seus dados estão liberados para qualquer finalidade. Cada fonte receberá um status de verificação.
