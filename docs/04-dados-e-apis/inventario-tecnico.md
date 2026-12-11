# Inventário técnico de dados e APIs

## Objetivo

Documentar as fontes candidatas para a solução, com evidências verificáveis sobre disponibilidade, acesso, conteúdo, qualidade, atualização e condições de uso.

## APIs catalogadas

### SICAR — Imóvel
- Catálogo: https://www.gov.br/conecta/catalogo/apis/sicar-imovel
- Hipótese de uso: consulta de dados cadastrais e atributos do imóvel.
- Situação: catálogo identificado; ainda não há evidência de chamada executada neste projeto.

### SICAR — Demonstrativo
- Catálogo: https://www.gov.br/conecta/catalogo/apis/api-sicar-demonstrativo
- Endpoint documentado no catálogo consultado: `GET https://apigateway.conectagov.estaleiro.serpro.gov.br/api-sicar-demonstrativo/v1/{codigoImovel}`.
- Descrição do catálogo: informações do demonstrativo da situação das informações declaradas no CAR, incluindo APP, áreas de uso restrito e Reserva Legal.
- Campos descritos no catálogo incluem situação do imóvel, código SICAR, etapa do cadastro, área total, módulos fiscais, datas de cadastro/atualização e código/município.
- Situação: documentação localizada; autenticação, autorização, limites e resposta real ainda não testados.

### SICAR — Tema
- Catálogo: https://www.gov.br/conecta/catalogo/apis/sicar-tema
- Hipótese de uso: consulta de informações temáticas do imóvel rural.
- Situação: catálogo identificado; operações e payloads precisam ser extraídos e testados.

### Consulta SICAR — CPF/CNPJ
- Catálogo: https://www.gov.br/conecta/catalogo/apis/consulta-sicar-cpf-cnpj
- Risco: envolve identificadores pessoais ou empresariais e requer análise específica de finalidade, base legal, autenticação, autorização, segurança e retenção.
- Diretriz: não usar no protótipo inicial até comprovar necessidade e condições legítimas de acesso.

## Dados abertos

Portal: https://dados.gov.br/

A página institucional do SICAR informa a existência de dados abertos relacionados a imóveis por município e UF, sobreposições e temas ambientais. Ainda é necessário identificar os conjuntos específicos, metadados, formatos, licenças, datas de atualização e cobertura.

## Ficha obrigatória para cada fonte

| Campo | O que registrar |
|---|---|
| Identificação | Nome, órgão responsável, URL e contato |
| Tipo | API REST, arquivo, serviço de mapa, página ou catálogo |
| Autenticação | Anônima, chave, OAuth, certificado, convênio ou outra |
| Autorização | Perfis, finalidade e processo de solicitação |
| Operações | Métodos, caminhos, parâmetros e respostas |
| Dados | Campos, tipos, domínios, granularidade e identificadores |
| Cobertura | Geográfica, temporal e temática |
| Atualização | Frequência declarada e observada |
| Limites | Rate limit, cotas, tamanho, timeout e paginação |
| Disponibilidade | SLA publicado ou medição própria |
| Licença | Uso, redistribuição, atribuição e restrições |
| Segurança | Dados pessoais, classificação, retenção e controles |
| Evidências | Data, request sanitizado, response, status e hash |

## Plano de testes de integração

1. Obter documentação integral e instruções de acesso.
2. Verificar se há ambiente de homologação.
3. Solicitar credenciais pelos canais oficiais, se necessário.
4. Fazer requisições de leitura com dados de teste ou identificadores autorizados.
5. Registrar status HTTP, latência, tamanho, estrutura, erros e cabeçalhos relevantes, sem armazenar segredos.
6. Testar paginação, parâmetros inválidos, ausência de resultados, indisponibilidade e limites.
7. Comparar amostras com consulta pública ou dados abertos, respeitando as regras de uso.
8. Documentar divergências e não assumir equivalência semântica.

## Regras de segurança para os testes

- Nunca versionar tokens, chaves, certificados ou credenciais.
- Não inserir CPF/CNPJ real em logs, Issues ou exemplos públicos.
- Sanitizar URLs e payloads antes de publicar evidências.
- Não automatizar consultas em massa sem autorização e sem conhecer limites.
- Não contornar autenticação, CAPTCHA, controles de acesso ou políticas de uso.
- Usar variáveis de ambiente e segredos do ambiente de execução para credenciais autorizadas.
