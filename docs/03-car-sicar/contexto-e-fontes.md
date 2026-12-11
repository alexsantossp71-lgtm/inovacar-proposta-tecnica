# Contexto do CAR e do SICAR

## Definições de trabalho

O Cadastro Ambiental Rural (CAR) é um registro público eletrônico nacional e obrigatório para imóveis rurais. Reúne informações ambientais declaradas sobre imóveis rurais, incluindo áreas de preservação permanente, Reserva Legal, áreas de uso restrito, remanescentes de vegetação nativa e áreas consolidadas.

O Sistema Nacional de Cadastro Ambiental Rural (SICAR) mantém e integra informações do CAR, apoia processos de análise e oferece integrações com sistemas externos.

Fonte institucional: [SICAR — Infraestrutura Nacional de Dados](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar).

## Fontes e serviços identificados

| Fonte | Conteúdo/uso indicado | Status |
|---|---|---|
| [Consulta pública do CAR](https://consulta.car.gov.br/) | Consulta pública disponibilizada pelo sistema | Localizada; testar fluxos e limites |
| [SICAR — página institucional](https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar) | Descrição, bases legais, APIs e dados abertos | Consultada em 11/12/2026 |
| [API SICAR Imóvel](https://www.gov.br/conecta/catalogo/apis/sicar-imovel) | Informações do imóvel | Catálogo localizado; contrato e acesso pendentes |
| [API SICAR Demonstrativo](https://www.gov.br/conecta/catalogo/apis/api-sicar-demonstrativo) | Demonstrativo da situação das informações declaradas | Catálogo localizado; contrato e acesso pendentes |
| [API SICAR Tema](https://www.gov.br/conecta/catalogo/apis/sicar-tema) | Informações sobre temas do imóvel rural | Catálogo localizado; contrato e acesso pendentes |
| [API Consulta SICAR CPF/CNPJ](https://www.gov.br/conecta/catalogo/apis/consulta-sicar-cpf-cnpj) | Consulta identificada por CPF/CNPJ | Catálogo localizado; exige análise de finalidade, autorização e proteção de dados |
| [Dados abertos do CAR](https://dados.gov.br/) | Conjuntos de dados e metadados | Localizar conjunto, versão, cobertura e licença |

## Bases legais iniciais

- Lei nº 12.651/2012 — Código Florestal.
- Decreto nº 7.830/2012 — Sistema de Cadastro Ambiental Rural.
- Decreto nº 8.235/2014 — normas complementares aos Programas de Regularização Ambiental.
- Instrução Normativa MMA nº 2/2014 — integração e procedimentos gerais do SICAR.
- Lei nº 13.709/2018 — Lei Geral de Proteção de Dados Pessoais (LGPD), relevante especialmente para dados pessoais e consultas por CPF/CNPJ.

A lista é ponto de partida e não substitui análise jurídica da operação concreta.

## Cautelas técnicas e jurídicas

1. **Dado público não significa acesso irrestrito por qualquer interface.** Verificar termos, autenticação, finalidade e condições de cada serviço.
2. **Não armazenar CPF/CNPJ sem necessidade.** Preferir consultas não identificáveis e minimizar retenção.
3. **Não presumir que API catalogada está liberada para uso anônimo.** Confirmar processo de acesso no Conecta gov.br.
4. **Não assumir que todos os estados têm dados com a mesma atualização, completude ou semântica.**
5. **Distinguir declaração, análise e situação administrativa.** Não apresentar dado declarado como validação oficial.
6. **Registrar data e origem.** Toda informação exibida deve permitir entender quando e de onde foi obtida.

## Questões em aberto

- Quais endpoints e operações estão ativos?
- Qual autenticação é exigida e como obter credenciais?
- Há limites de uso, SLA, paginação ou cotas?
- Quais campos podem ser redistribuídos e sob quais condições?
- Qual a periodicidade de atualização?
- Como tratar inconsistências entre API, arquivos abertos e consulta pública?
- Há ambiente de homologação e dados de teste?
