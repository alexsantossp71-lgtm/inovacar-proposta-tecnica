# Auditoria da camada pública APP do CAR — Campinas

**Data da auditoria:** 16/12/2026  
**Versão do conjunto:** `dados-car-campinas-v1`  
**Política:** somente fonte pública diretamente acessível; nenhuma solicitação externa foi feita.

## 1. Fonte e arquivo

- Consulta pública oficial do CAR: https://consulta.car.gov.br/
- FAQ oficial do CAR sobre consulta e download de dados declarados: https://www.gov.br/car/pt-br/canais_atendimento/perguntas-frequentes/dados-e-informacoes
- Release técnico utilizado: https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1
- Arquivo: `SP_Campinas_APP.gpkg`
- Tamanho: 32.395.264 bytes.
- SHA-256: `3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9`
- Tabela de feições: `APP`.
- Tabela de dicionário: `DICIONARIO`.
- Tipo de geometria declarado pelo GeoPackage: `MULTIPOLYGON`.

A FAQ oficial do CAR identifica as APPs entre os dados declarados disponíveis para consulta e download no SICAR. Isso não transforma as declarações em certificação de regularidade ambiental.

## 2. Inspeção direta do GeoPackage

A inspeção foi feita no arquivo publicado, sem depender somente dos metadados registrados no banco do InovaCAR.

| Verificação | Resultado |
|---|---:|
| Feições na tabela APP | 8.861 |
| Códigos CAR distintos | 1.615 |
| Município informado | Campinas em 8.861 registros |
| Códigos CAR nulos/vazios | 0 |
| Valores distintos de `nom_tema` | 20 |
| Geometrias | MULTIPOLYGON |
| CRS da tabela/cabeçalho GeoPackage | EPSG:4326 |
| Área temática `num_area` preenchida | 8.861 registros |

Os 8.861 registros não são 8.861 imóveis. O conjunto contém 1.615 códigos CAR distintos, com várias feições temáticas associadas a um mesmo código.

### 2.1 Campos e dicionário da própria fonte

O conteúdo da tabela `DICIONARIO` descreve:

- `cod_imovel`: número de inscrição no Cadastro Ambiental Rural.
- `cod_estado`: unidade da Federação em que se localiza o cadastro.
- `municipio`: município em que se localiza o cadastro.
- `nom_tema`: nome do tema que compõe o cadastro.
- `des_condic`: condição do cadastro no fluxo de análise pelo órgão competente.
- `ind_status`: situação do cadastro no CAR — AT, PE, SU ou CA.
- `num_area`: área do tema em hectares.
- `the_geom`: geometria declarada do tema, tipo multipolygon no dicionário.

A unidade hectares está documentada para a **área da feição temática** `num_area`. Isso não valida o campo de área do perímetro do imóvel e não autoriza somar áreas de APP sem verificar sobreposições e duplicidades espaciais.

### 2.2 Categorias temáticas

A tabela contém 20 valores distintos de `nom_tema`, incluindo categorias de APP de rios, nascentes, lagos e lagoas, reservatórios, topos de morro, declividade, veredas, restingas, manguezais e banhados, além de categorias “a recompor”.

O sistema deve preservar o texto de origem de cada categoria. Não deve transformar todas as categorias em uma única conclusão de conformidade ou de passivo ambiental.

### 2.3 Situação e condição declaradas

A tabela contém 8.725 registros com situação AT, 135 com PE e 1 com SU. A condição declarada apresenta diferentes estados do fluxo de análise, como “Aguardando análise”, “Em análise”, “Analisado, aguardando atendimento a notificação” e descrições de conformidade/regularização.

Esses campos são transcrições do cadastro. Não equivalem a decisão atual do órgão ambiental, validação independente ou certidão de regularidade do imóvel.

## 3. Divergência de referência espacial

Foi identificada uma divergência interna no arquivo:

- `gpkg_contents` e `gpkg_geometry_columns` declaram EPSG:4326.
- O cabeçalho GeoPackage das geometrias também registra SRID 4326.
- A tabela `DICIONARIO` declara SRID 4674 para `the_geom`.

A divergência deve permanecer registrada. O importador deve respeitar o CRS declarado na estrutura GeoPackage para a leitura, mas qualquer operação de distância, área geodésica/projetada, sobreposição ou interseção com outras bases exige uma validação específica de CRS e coordenadas. Este PR não implementa essas operações.

## 4. Método de pesquisa habilitado

A busca “imóveis com APP declarada em Campinas” usa um método de associação por identificador:

1. Consulta a camada APP pelo atributo `municipio = Campinas`.
2. Executa no PostGIS um índice agregado por `cod_imovel`, contando feições e preservando os nomes temáticos distintos sem serializar as geometrias.
3. Confere a quantidade total de registros e de códigos CAR distintos; se o índice for truncado ou incompleto, interrompe a pesquisa.
4. Consulta os perímetros CAR na fonte pública de perímetros.
5. Mantém os perímetros cujo código CAR aparece na camada APP.
6. Mostra os perímetros no mapa e mantém as categorias APP no perfil. As geometrias APP são carregadas sob demanda quando o usuário seleciona um imóvel.

O método não usa interseção geométrica para decidir se a APP está dentro do perímetro. A relação é pelo código CAR declarado nas duas fontes.

### 4.1 Regra de falha segura

Se o índice agregado da camada APP não confirmar a leitura integral do conjunto, o sistema interrompe a pesquisa específica e não apresenta os imóveis restantes como “sem APP”. O resultado deve informar:

- total de feições APP consultadas;
- quantidade de códigos CAR distintos na camada;
- quantidade de códigos CAR que também possuem perímetro na fonte consultada;
- quantidade de códigos APP sem perímetro correspondente;
- completude da consulta temática e da consulta de perímetros.

A ausência de correspondência entre fontes é uma lacuna de integração, não prova de inexistência de APP.

## 5. O que o resultado significa — e o que não significa

**Significa:** existe pelo menos um registro/feição na camada temática APP do CAR associado ao mesmo código CAR do perímetro retornado.

**Não significa:**

- que toda APP legal do imóvel esteja mapeada;
- que a geometria tenha sido validada em campo ou pelo órgão ambiental;
- que a APP esteja regular, conservada, recomposta ou degradada;
- que o imóvel esteja regular ambiental ou fundiariamente;
- que a ausência de registro na camada signifique ausência de APP;
- que o CAR comprove propriedade ou posse.

## 6. Métricas que permanecem bloqueadas

Embora o dicionário documente `num_area` em hectares para cada feição temática, não se deve somar automaticamente os valores das feições APP por imóvel ou por município. Sobreposições, feições relacionadas e critérios de geometria precisam ser avaliados antes de produzir área total única.

Permanecem bloqueados:

- área total de APP por imóvel calculada por soma simples;
- percentual de APP sobre a área do imóvel;
- distância de APP/hidrografia ao limite do imóvel;
- classificação de conformidade ou passivo;
- conclusão de ausência de APP;
- qualquer resultado que dependa de cruzamento espacial até resolver a divergência de CRS e validar as geometrias.

## 7. Licença e redistribuição

O catálogo técnico do projeto ainda registra a licença de redistribuição como “Pendente de confirmação”. A fonte é publicamente consultável, mas acesso público não deve ser confundido com licença irrestrita de redistribuição. A pendência deve permanecer visível na proveniência até que os termos publicados da fonte sejam identificados diretamente.

## 8. Referências

- Consulta Pública CAR: https://consulta.car.gov.br/
- FAQ oficial CAR — Dados e informações: https://www.gov.br/car/pt-br/canais_atendimento/perguntas-frequentes/dados-e-informacoes
- Release do GeoPackage: https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1
- Metadados públicos da camada e auditoria do banco: endpoint `/api/v1/semantic/sources` da aplicação CAR Acesso.
