# Matriz comparativa dos três desafios

## Objetivo

Comparar os desafios com base no edital e no trabalho técnico necessário. Esta matriz é inicial: não substitui a leitura integral do briefing e do Manual do Participante.

## Formulação oficial resumida

1. **Desafio 1:** aumentar a efetividade da retificação do CAR, apoiando o pequeno produtor rural e tornando o processo mais ágil e acessível.
2. **Desafio 2:** atualizar com rapidez e acurácia o mapeamento de uso e cobertura do solo em todos os estados, melhorando a atualização dos cadastros e a qualidade das análises.
3. **Desafio 3:** ampliar e simplificar o acesso aos dados do CAR, com informação mais abrangente, agilidade, transparência, interface intuitiva, alta disponibilidade, requisitos burocráticos mínimos e baixo processamento operacional.

Fonte primária: [Edital nº 299/2026](https://repositorio.enap.gov.br/server/api/core/bitstreams/4ff759b6-0cfb-42b5-8d6e-caca04c64ff5/content), seção 2.2; [página oficial do desafio](https://desafios.enap.gov.br/desafios/inova-car/).

## Comparação técnica inicial

| Dimensão | Desafio 1 — Retificação | Desafio 2 — Uso/cobertura do solo | Desafio 3 — Acesso a dados |
|---|---|---|---|
| Problema central | Apoiar atualização correta do cadastro | Produzir/atualizar mapeamento territorial | Tornar dados do CAR mais acessíveis e utilizáveis |
| Usuários a investigar | Pequenos produtores, técnicos, órgãos gestores | Analistas ambientais, gestores, equipes geoespaciais | Cidadãos, pesquisadores, órgãos públicos, desenvolvedores e usuários dos dados |
| Núcleo técnico provável | UX acessível, fluxos guiados, validação documental, integração com SICAR | Sensoriamento remoto, classificação, geoprocessamento, validação de mapas | Engenharia de dados, APIs, busca, mapas, visualização, cache e observabilidade |
| Risco crítico | Orientação incorreta ou fluxo incompatível com regras oficiais | Erro de classificação e escala territorial | Confundir dado público com dado irrestrito; limites de API e qualidade/atualidade |
| Dependências a verificar | Regras e permissões para retificação; integrações oficiais | Imagens, séries temporais, métodos de referência e validação | Contratos de API, autenticação, autorização, catálogo e termos de uso |
| Evidência de protótipo | Jornada de retificação demonstrável e validada | Resultado geoespacial comparável a referência | Consulta real, rastreável e reproduzível com desempenho medido |

## Hipótese de trabalho

O Desafio 3 será investigado primeiro, pois permite iniciar por documentação de APIs, catálogo de dados e testes de consulta. Essa ordem é uma decisão de pesquisa, não uma conclusão de que o desafio é mais simples ou de que a solução já está definida.

## Perguntas que precisam ser respondidas

### Desafio 1
- Qual etapa específica da retificação apresenta maior atrito?
- Quais informações e documentos são exigidos em cada situação?
- Quais operações podem ser feitas por terceiros e quais exigem autenticação/titularidade?
- Como evitar que a solução seja interpretada como substituta de análise oficial?

### Desafio 2
- Quais classes de uso e cobertura e quais resoluções temporais/espaciais são necessárias?
- Quais bases de referência e imagens podem ser usadas legalmente?
- Como será medida a acurácia e como lidar com incerteza?
- Como cobrir todos os estados sem custo operacional proibitivo?

### Desafio 3
- Quais dados estão disponíveis em APIs e quais apenas em arquivos ou consultas públicas?
- Quais operações exigem credenciais, convênio, autorização ou finalidade específica?
- Há limites de requisição, cotas, SLA, paginação ou restrições de redistribuição?
- Que lacuna de acesso permanece mesmo com a consulta pública e os serviços já existentes?
- Como reduzir carga operacional no SICAR em vez de transferi-la para uma infraestrutura paralela?

## Critérios para decisão

A decisão final deverá ser documentada após:
1. leitura integral dos documentos do programa;
2. entrevistas ou evidências de necessidades dos usuários;
3. inventário e testes das fontes oficiais;
4. estimativa de escopo, prazo, equipe e custos;
5. identificação de riscos jurídicos, técnicos e operacionais;
6. comparação explícita com soluções existentes.

Não atribuir notas ou declarar vencedor antes de obter evidências equivalentes para os três desafios.
