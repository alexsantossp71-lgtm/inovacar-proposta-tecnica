# Validação de limites distritais de Campinas

## Objetivo

Identificar uma camada pública municipal adequada para comparar os limites distritais de Campinas com a malha estatística do IBGE 2022. Até a conclusão da validação técnica e da revisão da origem jurídica, o sistema **não pode usar nomes de distritos como filtros espaciais de imóveis CAR**.

## Fonte municipal oficial localizada

A consulta direta ao catálogo legado da Prefeitura, em `https://informacao-didc.campinas.sp.gov.br/metadados.php`, localizou a entrada **“Distritos”**. O registro identifica:

- Responsável: Secretaria Municipal de Planejamento e Desenvolvimento Urbano — DEPLAN.
- Descrição: polígonos dos seis distritos não centrais de Campinas.
- Origem declarada: camada originalmente desenvolvida em MapInfo pela CSPS/DEPLAN em 1996.
- Histórico declarado: convertida para SHP, reprojetada para SIRGAS 2000 e importada ao banco municipal em 12/06/2014.
- Armazenamento informado: PostgreSQL, servidor Fouquet, banco `gis_municipal`, tabela `deplan.orcamento_participativo`.
- Formato: polígono, SIRGAS 2000 / UTM 23S, UTF-8.
- O catálogo exibe uma opção pública de download SHP denominada “Distritos”.

Isso é evidência oficial de uma camada municipal de distritos e é mais específica que a antiga referência genérica a “Administrações Regionais”. Entretanto, a linhagem disponível aponta para uma base de 1996, convertida/importada em 2014; a página consultada não informa uma data de atualização recente nem demonstra, por si só, vigência legal atual. Portanto, a camada está **localizada, mas ainda não validada para filtro fundiário**.

### Incompatibilidade temporal identificada

Há uma inconsistência material que impede tratar a descrição do catálogo como prova de cobertura atual dos seis distritos:

- O próprio metadado informa que a camada foi importada ao banco municipal em **12/06/2014**.
- Os distritos de **Campo Grande** e **Ouro Verde** foram criados posteriormente pelas Leis municipais nº **15.058/2015** e nº **15.059/2015**, sancionadas em setembro de 2015. A Câmara Municipal publicou notícia institucional sobre a sanção e descreveu as novas divisões e suas divisas.
- Assim, a linhagem registrada no catálogo antecede a criação legal dos dois distritos. A descrição atual do catálogo que lista seis distritos pode estar desatualizada, ter sido complementada posteriormente sem atualização do histórico, ou refletir uma camada diferente da versão importada em 2014. Sem o arquivo e seu histórico de edição, não é possível determinar qual hipótese é correta.

Fontes públicas:
- Câmara Municipal de Campinas, notícia institucional de 11/09/2015 sobre as Leis nº 15.058/2015 e nº 15.059/2015: https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais
- Texto da Lei nº 15.059/2015 (Ouro Verde), disponível em repositório de legislação municipal: https://leis.org/municipais/sp/campinas/lei/lei-ordinaria/2015/15059/lei-ordinaria-n-15059-2015-dispoe-sobre-a-criacao-do-distrito-de-ouro-verde-e-da-outras

**Decisão técnica:** não usar a camada de 2014 para delimitar Campo Grande e Ouro Verde, nem assumir que seus seis polígonos representam a divisão legal atual. Exigir verificação do conteúdo real do SHP, datas de edição e confronto com os memoriais descritivos das duas leis de 2015.

## Fonte municipal prioritária

A Prefeitura mantém o serviço oficial **Metadados Espaciais**, administrado pela Secretaria Municipal de Planejamento e Desenvolvimento Urbano:

- Serviço municipal: https://portal-adm.campinas.sp.gov.br/servico/consultar-metadados-espaciais
- Catálogo geoespacial: https://campinas.sp.gov.br/sites/metadadosgeoespaciais

A descrição oficial informa que o catálogo permite consultar camadas do banco territorial municipal, metadados técnicos, datas, projeção, origem e método de construção. Informa também que algumas camadas podem ser baixadas em SHP, mas que a disponibilização é gradual. A consulta é pública, gratuita e não exige login.

A entrada **“Distritos”** foi localizada no catálogo legado; a entrada “Administrações Regionais” também existe, mas não deve ser usada como substituta automática. O arquivo SHP precisa ser baixado diretamente e inspecionado antes de qualquer integração.

## Evidências e limites

- O Plano Municipal de Educação Ambiental de Campinas descreve regiões administrativas e registra a fonte municipal usada em 2016. É evidência contextual, não substitui metadados atuais nem legislação.
- A coleção de mapas municipais do IBGE 2022 inclui divisão intramunicipal estatística (distritos/subdistritos), mas não deve ser automaticamente equiparada a uma camada municipal legal vigente.
- O próprio catálogo municipal alerta que as camadas podem ter origens diversas e estar em tratamento.
- Não solicitar arquivos por e-mail, SEI ou protocolo. O projeto deve utilizar somente arquivos e serviços públicos que possam ser acessados diretamente, sem credenciais ou pedidos de dados.

## Reconciliação das entradas do catálogo e evidência independente

A inspeção integral do catálogo legado em 18/12/2026 revelou duas entradas que precisam ser tratadas em conjunto:

- **“Administrações Regionais”**: lista os seis distritos e aponta para a tabela PostgreSQL `deplan.orcamento_participativo`, com SHP em SIRGAS 2000 / UTM 23S.
- **“Distritos”**: também lista os seis distritos e aponta para a mesma tabela `deplan.orcamento_participativo`, mas informa que a camada foi originalmente desenvolvida em 1996 e importada em 12/06/2014.

As entradas não constituem duas fontes independentes: ambas apontam para a mesma tabela declarada. O catálogo não esclarece se houve atualização posterior da tabela, se a descrição foi atualizada sem atualização da linhagem ou se o SHP é exportado de uma versão posterior. Portanto, a existência de uma entrada atual que enumera seis nomes não elimina a lacuna temporal identificada.

Uma monografia de 2019 do Instituto de Geociências da Unicamp, que documenta aquisição de cartografia diretamente do portal municipal, também registra a camada “Administrações Regionais e distritos” e mostra o fluxo de download SHP. O trabalho relata limitações de atualização da cartografia básica municipal em seu diagnóstico geral. Essa evidência confirma que a camada era disponibilizada para download naquele período, mas não comprova atualização legal posterior a 2015 nem substitui a inspeção do arquivo atual.

Referências:
- Catálogo oficial, entrada “Administrações Regionais” e “Distritos”: https://informacao-didc.campinas.sp.gov.br/metadados.php
- Bordignon, Isabela Magalhães. *Cartografia e território: análise da disponibilidade e qualidade da cartografia básica existente no município de Campinas (SP)*, Unicamp, 2019: https://www.ige.unicamp.br/geoget/wp-content/uploads/sites/58/2024/06/Bordignon_IsabelaMagalhaes_2019_TCC.pdf

### O que a legislação de 2015 efetivamente define

A Câmara Municipal publicou, em 11/09/2015, a sanção das Leis nº 15.058/2015 (Campo Grande) e nº 15.059/2015 (Ouro Verde). A notícia institucional transcreve as divisas descritas nos atos:

- **Campo Grande × Ouro Verde:** começa no Rio Capivari, na foz do Córrego da Ponte dos Gonçalves, e segue pelo Rio Capivari até o cruzamento com a Rodovia dos Bandeirantes (SP-348).
- **Ouro Verde × Campinas:** parte do cruzamento do Rio Capivari com a SP-348, segue pelo eixo da rodovia em direção a São Paulo até a SP-075 e acompanha esta até o Rio Capivari-Mirim.
- **Campo Grande × Campinas:** parte do divisor dos rios Quilombo-Capivari no cruzamento com a SP-348 e segue pelo eixo da rodovia em direção a Campinas até cruzar o Rio Capivari.

As leis adotam como abrangência geográfica o estudo do Instituto Geográfico e Cartográfico do Estado de São Paulo. A descrição textual de divisas não fornece, por si só, uma geometria completa pronta para uso em SIG; tampouco autoriza desenhar os limites por aproximação. O material técnico do IGC citado nas leis e eventuais anexos/memoriais cartográficos precisam ser localizados e confrontados com o SHP municipal antes de qualquer filtro.

Fonte institucional: Câmara Municipal de Campinas, “Leis de Rafa Zimbaldi são sancionadas e Campo Grande e Ouro Verde agora são distritos”, 11/09/2015:
https://www.campinas.sp.leg.br/comunicacao/noticias/2015/setembro/leis-de-rafa-zimbaldi-sao-sancionadas-e-campo-grande-e-ouro-verde-agora-sao-distritos-oficializacao-deixa-mais-proxima-a-criacao-dos-cartorios-e-do-corpo-de-bombeiros-regionais

**Resultado da reconciliação:** fonte oficial localizada e historicamente documentada; acesso público ao SHP é indicado pelo catálogo, mas a URL de exportação não foi recuperada nesta inspeção. O SHP atual não foi baixado. Nenhuma afirmação sobre completude ou atualização pós-2015 pode ser feita sem o arquivo.

## Critérios para aceitar uma camada municipal

Antes de ativar qualquer filtro por distrito, registrar e verificar:

1. URL pública direta do arquivo ou serviço e data de captura.
2. Metadados do item: órgão responsável, título, descrição, data de referência, linhagem, escala, sistema de referência e status de tratamento.
3. Campos identificadores que permitam associar cada polígono a um dos seis distritos não centrais, sem correspondência por aproximação textual isolada.
4. Geometrias poligonais completas, válidas, sem nulos, com SRID declarado e cobertura territorial esperada.
5. Hash SHA-256 do arquivo e contagem de feições por distrito.
6. Comparação reprodutível com IBGE 2022: área de cada fonte, interseção sobre união (IoU), diferença simétrica e distância de Hausdorff.
7. Revisão da base legal indicada nos metadados ou em legislação municipal vigente. Métricas geométricas, isoladamente, não conferem validade jurídica.

## Ferramenta existente

O módulo `app/compare_district_boundaries.py` já calcula métricas geométricas em EPSG:31983 e retorna `comparison_status=metrics_only_pending_authority_and_legal_review` e `property_filter_approved=false`. Ele exige que a camada municipal seja fornecida explicitamente; não deve ser executado com uma camada presumida ou sem procedência.

Exemplo de execução após obter um arquivo público verificável:

```bash
python -m app.compare_district_boundaries --help
```

Consultar a ajuda do comando para informar camada, campos e mapeamento de códigos efetivamente encontrados. Não inventar códigos nem nomes de campos.

## Estado atual e decisão

- Reconhecimento textual dos distritos: habilitado.
- Exibição das referências UTB/UTR: habilitada como planejamento territorial, não como bairro legal.
- Filtro espacial por distrito: **bloqueado**.
- Fonte municipal de limites distritais: **entrada oficial localizada no catálogo; SHP ainda não baixado nem validado neste projeto**.
- Filtros por bairro: não inferir bairros a partir de UTB/UTR, IBGE ou regiões administrativas.

Quando uma camada municipal pública direta for identificada, a próxima entrega será registrar sua proveniência, importar em ambiente de teste, executar a comparação e publicar relatório com as divergências. A ativação de filtro continuará bloqueada até a verificação jurídica e técnica.
