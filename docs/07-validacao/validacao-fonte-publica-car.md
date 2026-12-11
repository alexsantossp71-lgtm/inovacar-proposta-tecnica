# Validação da fonte pública e estratégia de ingestão do CAR

**Data da verificação:** 11/12/2026  
**Status:** fonte pública confirmada; obtenção automatizada e formato do arquivo ainda não verificados.

## 1. Evidência oficial disponível

A Dataprev publicou em 11/05/2026, com atualização em 15/10/2026, uma descrição da nova Consulta Pública do CAR. O comunicado informa que a plataforma:

- permite navegar por informações nacionais, estaduais e municipais;
- permite consultar informações até o nível do imóvel rural;
- disponibiliza demonstrativo e feições ambientais declaradas;
- oferece download de dados filtrados em arquivos geoespaciais, com recorte até município;
- apresenta painéis e indicadores com filtros territoriais e temáticos.

Fontes:

- [Dataprev — Nova plataforma amplia consulta a dados públicos do CAR](https://www.dataprev.gov.br/central-de-conteudos/noticias/nova-plataforma-amplia-consulta-dados-publicos-do-car) (publicado em 11/05/2026; atualizado em 15/10/2026).
- [Consulta Pública do CAR](https://consulta.car.gov.br/).
- [SICAR — catálogo de bases e APIs no Governo Digital](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar).

A página da Consulta Pública é uma aplicação web dinâmica e não expôs, na leitura automatizada realizada nesta etapa, os endereços internos dos downloads, os parâmetros de requisição nem a especificação dos arquivos.

## 2. O que está confirmado e o que ainda não está

| Item | Situação | Consequência para o projeto |
|---|---|---|
| Existência de dados públicos do CAR | Confirmada | Há fonte institucional para validar o produto. |
| Download de dados geoespaciais filtrados | Confirmado pelo comunicado Dataprev | O produto deve priorizar recortes territoriais, não cópia integral nacional. |
| Recorte até município | Confirmado | Município é um recorte inicial adequado para teste. |
| Formato exato (SHP, GeoPackage, GeoJSON, GPKG ou outro) | Não confirmado | Não implementar parser baseado em suposição. |
| URL/contrato técnico do download | Não identificado | Inspeção manual e documentação do fluxo ainda necessárias. |
| Licença e permissão de redistribuição/uso automatizado | Não confirmadas nesta verificação | Não republicar os arquivos nem automatizar coleta antes de validar os termos. |
| Autenticação/CAPTCHA/limites técnicos | Não verificados | Não contornar controles de acesso. |
| Dicionário e esquema completo dos arquivos | Não obtidos | O mapeamento de campos deve aguardar amostra oficial. |

## 3. Estratégia recomendada

O CAR Acesso não deve replicar indiscriminadamente toda a base do SICAR. O fluxo proposto é:

1. Usuário escolhe UF, município, tema ambiental e campos necessários.
2. A aplicação valida os filtros e estima o volume do recorte.
3. Quando houver autorização e interface técnica estável, a camada de aquisição solicita somente o recorte necessário à fonte oficial.
4. O arquivo original é preservado sem alteração e recebe hash SHA-256.
5. Um adaptador de ingestão identifica o formato real e registra origem, data, versão, licença, tamanho, esquema e contagem.
6. Os dados são carregados para DuckDB; geometrias seguem para extensão espacial ou armazenamento geoespacial apropriado.
7. A API expõe apenas os campos e registros necessários, com paginação, limites, logs e trilha de proveniência.
8. Exportações maiores passam a ser assíncronas, com autorização, expiração e controle de acesso.

A consulta pública é a fonte primária para dados abertos. As APIs do Conecta gov.br são uma rota distinta: o catálogo identifica recursos SICAR via Conecta, mas sua existência não concede automaticamente credenciais ou autorização ao projeto.

## 4. Primeira validação prática

A primeira amostra deve ser pequena e reproduzível:

- selecionar um município e uma UF;
- baixar manualmente o recorte pela interface pública, se a plataforma disponibilizar o arquivo sem restrição incompatível;
- guardar o arquivo original fora do Git;
- registrar URL da página, data/hora, filtros aplicados, nome/tamanho do arquivo e hash;
- verificar formato, codificação, CRS, campos e presença de identificadores pessoais;
- não publicar a amostra até concluir a análise dos termos e dos dados pessoais.

Se a interface exigir autenticação, CAPTCHA ou outro controle, a validação deve parar nesse ponto e seguir por canal institucional. Não automatizar nem contornar o controle.

## 5. Mudança técnica realizada no MVP

A exportação CSV da API foi alterada para transmitir os registros em lotes de 2.000 linhas, em vez de materializar todo o resultado em memória antes de iniciar a resposta. O limite de linhas continua sendo aplicado antes do início da transmissão.

Essa melhoria reduz o pico de memória da serialização da resposta, mas não elimina o custo da consulta no DuckDB nem transforma a exportação em processamento assíncrono. A medição com base real ainda é necessária.

Foi incluído teste para a rota POST de exportação com filtros e seleção de campos. Os testes precisam ser executados pelo GitHub Actions no commit atualizado antes de considerar a mudança validada.

## 6. Próximas tarefas técnicas

1. Obter uma amostra pública oficial de município e registrar sua proveniência.
2. Confirmar licença, termos, formato, CRS e dicionário de dados.
3. Implementar adaptador somente para o formato efetivamente observado.
4. Criar testes de ingestão com arquivo sanitizado e estrutura representativa.
5. Implementar consulta espacial (interseção/contém) somente após validar geometrias e CRS.
6. Medir tamanho do arquivo, bytes retornados, tempo de ingestão, latência e memória.
7. Avaliar integração institucional com APIs SICAR/Conecta, sem presumir elegibilidade ou credenciais.
8. Implementar autenticação, autorização, rate limit e auditoria antes de disponibilizar dados em serviço compartilhado.

## 7. Critério para declarar a integração validada

A integração somente será considerada validada quando houver, no repositório:

- amostra de origem oficial obtida por fluxo permitido;
- documentação dos filtros e da data de extração;
- hash e metadados de proveniência;
- esquema e CRS documentados;
- testes automatizados de ingestão e consulta;
- evidência de que os dados pessoais foram excluídos ou protegidos conforme a finalidade e a base legal;
- medição reproduzível de volume e desempenho.

Até lá, o protótipo continua sendo um MVP técnico com dados sintéticos ou arquivos fornecidos sob responsabilidade de quem os disponibiliza.
