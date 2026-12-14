# Escopo geográfico automático do InovaCAR

## Comportamento atual

A primeira tela apresenta a busca e o mapa. A pessoa não precisa escolher um dataset, tabela ou camada. O endpoint `GET /api/v1/coverage/map` identifica o município padrão a partir dos nomes dos arquivos espaciais catalogados e carrega os perímetros CAR publicados pelo IBAMA.

Quando existe exatamente uma cobertura municipal identificável, perguntas sem localidade explícita recebem esse município como escopo implícito. O escopo e a cobertura são exibidos no resumo. O endpoint informa:
- total de registros que a fonte declara encontrar;
- quantidade de geometrias efetivamente carregadas;
- se a paginação retornou o conjunto inteiro;
- limite máximo operacional de 10.000 geometrias.

A paginação usa lotes de 500, carregados progressivamente pelo navegador para evitar respostas GeoJSON excessivamente grandes. Se a fonte informar mais de 10.000 registros, ou a contagem não puder ser obtida, a resposta não afirma completude.

## Limitações que não podem ser mascaradas

- O catálogo local atual é municipal; isso não equivale a cobertura nacional.
- O filtro por hectares continua bloqueado enquanto a unidade de `num_area_imovel` não estiver comprovada por documentação oficial.
- Distância a rios e percentual de vegetação não são executados até que perímetros, método, unidade e período estejam validados.
- Barão Geraldo, Sousas e Joaquim Egídio são reconhecidos como localidades menores, mas a consulta fica bloqueada porque ainda não há limites oficiais desses bairros/distritos cadastrados para recortar geometrias. Não se usa busca textual ou ponto aproximado como substituto de polígono.
- O mapa apresenta perímetros declaratórios do CAR; não comprova titularidade, posse ou regularidade ambiental.

## Evolução para cobertura nacional

A inferência atual aceita somente uma única cobertura municipal no catálogo. Para ativar o padrão Brasil, será necessário registrar explicitamente uma cobertura nacional validada (fontes, UFs, municípios, datas, licenças, completude e atualidade), criar paginação/tiles adequados para visualização nacional e substituir o critério de “único município” por uma política de abrangência nacional. Não basta detectar arquivos de vários estados.

## Próximos requisitos de dados

1. Obter e cadastrar polígonos oficiais de bairros/distritos de Campinas.
2. Confirmar documentalmente a unidade e a semântica de área do perímetro CAR.
3. Implementar estatísticas completas no servidor, separadas das geometrias carregadas no navegador.
4. Validar visualmente a renderização, hover e clique em produção com uma sessão E2E.
