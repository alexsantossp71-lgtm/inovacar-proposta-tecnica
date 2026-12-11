# Princípios e arquitetura-alvo (rascunho)

## Objetivo arquitetural

Construir um protótipo de baixo custo operacional, modular e observável, que consuma apenas fontes autorizadas e minimize impacto sobre os sistemas oficiais.

## Componentes candidatos

1. **Interface web:** busca, filtros, mapas, tabelas e explicação da origem dos dados.
2. **Backend/API própria:** validação de parâmetros, controle de acesso, normalização e respostas consistentes.
3. **Adaptadores de fonte:** conectores isolados para cada API ou conjunto de dados, sem acoplar a interface aos contratos externos.
4. **Cache:** armazenamento temporário e configurável, com política de expiração por tipo de dado e respeito aos termos da fonte.
5. **Banco de metadados:** catálogo das fontes, datas de coleta, versões, qualidade e status dos conectores.
6. **Observabilidade:** métricas de latência, falhas, taxa de cache, volume de chamadas e disponibilidade.
7. **Mapas:** camada cartográfica somente após validar formatos, licença, volume e escala dos dados.

## Fluxo lógico

`Usuário → Interface → Backend → Adaptador da fonte oficial → API/dados oficiais`

Quando permitido e tecnicamente adequado:

`Backend ↔ Cache temporário`

O cache não deve ser tratado como autorização para republicar dados. A retenção e redistribuição dependem dos termos e da natureza dos dados.

## Requisitos não funcionais a medir

- latência p50/p95;
- disponibilidade do protótipo;
- taxa de sucesso por fonte;
- volume de chamadas externas;
- taxa de acerto do cache;
- tempo para renderizar resultados;
- comportamento com fonte indisponível;
- acessibilidade e usabilidade;
- custo mensal estimado.

Não definir metas numéricas arbitrárias antes de conhecer as APIs, volumes e usuários.

## Segurança e privacidade

- princípio do menor privilégio;
- segredos somente no backend e em armazenamento seguro;
- HTTPS em trânsito;
- validação de entrada e proteção contra abuso;
- limitação de taxa por usuário/cliente;
- logs sem tokens, CPF/CNPJ ou dados pessoais desnecessários;
- retenção mínima;
- controle de acesso quando houver dado não público;
- trilha de auditoria para operações sensíveis;
- análise LGPD e avaliação de impacto quando aplicável.

## Decisões ainda pendentes

- linguagem e framework;
- provedor de hospedagem;
- banco de dados;
- tecnologia de mapas;
- estratégia de cache;
- autenticação da aplicação;
- política de backup;
- métricas e alertas.

A seleção tecnológica deve ocorrer depois dos testes das fontes e de uma estimativa realista de custos e limites.
