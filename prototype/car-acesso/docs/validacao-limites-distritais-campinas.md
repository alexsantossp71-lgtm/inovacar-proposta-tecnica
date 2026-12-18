# Validação de limites distritais de Campinas

## Objetivo

Identificar uma camada pública municipal adequada para comparar os limites distritais de Campinas com a malha estatística do IBGE 2022. Até a conclusão da validação técnica e da revisão da origem jurídica, o sistema **não pode usar nomes de distritos como filtros espaciais de imóveis CAR**.

## Fonte municipal prioritária

A Prefeitura mantém o serviço oficial **Metadados Espaciais**, administrado pela Secretaria Municipal de Planejamento e Desenvolvimento Urbano:

- Serviço municipal: https://portal-adm.campinas.sp.gov.br/servico/consultar-metadados-espaciais
- Catálogo geoespacial: https://campinas.sp.gov.br/sites/metadadosgeoespaciais

A descrição oficial informa que o catálogo permite consultar camadas do banco territorial municipal, metadados técnicos, datas, projeção, origem e método de construção. Informa também que algumas camadas podem ser baixadas em SHP, mas que a disponibilização é gradual. A consulta é pública, gratuita e não exige login.

**Camada candidata a localizar no catálogo:** “Administrações Regionais e distritos” (denominação encontrada em documentação técnica pública histórica). A referência histórica serve apenas para localizar a camada; não prova que o arquivo atual esteja publicado, atualizado ou juridicamente apto.

## Evidências e limites

- O Plano Municipal de Educação Ambiental de Campinas descreve regiões administrativas e registra a fonte municipal usada em 2016. É evidência contextual, não substitui metadados atuais nem legislação.
- A coleção de mapas municipais do IBGE 2022 inclui divisão intramunicipal estatística (distritos/subdistritos), mas não deve ser automaticamente equiparada a uma camada municipal legal vigente.
- O próprio catálogo municipal alerta que as camadas podem ter origens diversas e estar em tratamento.
- Não solicitar arquivos por e-mail, SEI ou protocolo. O projeto deve utilizar somente arquivos e serviços públicos que possam ser acessados diretamente, sem credenciais ou pedidos de dados.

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
- Fonte municipal de limites distritais: **candidata, ainda não baixada nem validada neste projeto**.
- Filtros por bairro: não inferir bairros a partir de UTB/UTR, IBGE ou regiões administrativas.

Quando uma camada municipal pública direta for identificada, a próxima entrega será registrar sua proveniência, importar em ambiente de teste, executar a comparação e publicar relatório com as divergências. A ativação de filtro continuará bloqueada até a verificação jurídica e técnica.
