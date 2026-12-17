# MapBiomas Coleção 11 — consulta municipal via Base dos Dados

## Fonte alternativa

A Base dos Dados disponibiliza a tabela pública `basedosdados.br_mapbiomas_estatisticas.cobertura_municipio_classe`, com estatísticas de área (ha) por município, bioma, classe e ano. O registro consultado identifica a Coleção 11 (1985–2025), o código IBGE municipal como texto (`id_municipio`), a área como `area` em hectares e o particionamento por `ano`.

- Página do conjunto: https://basedosdados.org/dataset/ac963ae2-b7a4-4505-8537-fc146ee4f4c7
- Tabela BigQuery: `basedosdados.br_mapbiomas_estatisticas.cobertura_municipio_classe`
- Município de Campinas: `id_municipio = '3509502'`
- Série declarada: 1985–2025.
- Distribuição indicada pela Base dos Dados: CC BY 4.0, com atribuição ao Projeto MapBiomas.

A tabela tem aproximadamente 369,94 MB. A Base dos Dados informa que consultas por SQL/Python/R são gratuitas; o download integral pela interface, por seu tamanho, é restrito aos planos pagos. O BigQuery Sandbox oferece cota gratuita, mas exige um projeto Google Cloud e autenticação de usuário; não exige cartão de pagamento conforme a documentação da Base dos Dados.

## Consulta recomendada

Selecionar apenas as colunas necessárias e filtrar o município e o campo particionado `ano` para limitar leitura:

```sql
SELECT
  ano, bioma, id_classe, nivel_1, nivel_2, nivel_3, nivel_4,
  SUM(area) AS area_ha,
  COUNT(*) AS source_rows
FROM `basedosdados.br_mapbiomas_estatisticas.cobertura_municipio_classe`
WHERE id_municipio = '3509502'
  AND ano BETWEEN 1985 AND 2025
GROUP BY ano, bioma, id_classe, nivel_1, nivel_2, nivel_3, nivel_4
ORDER BY ano, bioma, id_classe;
```

## Exportador implementado

Executar a partir de `prototype/car-acesso`:

```powershell
pip install -e ".[data,dev]"
$env:GOOGLE_CLOUD_PROJECT = "SEU_ID_DE_PROJETO"
gcloud auth application-default login
python scripts/exportar_mapbiomas_basedosdados.py
```

Ou passar `--project-id`. O script:
1. faz dry-run e verifica o volume estimado antes de consultar;
2. limita o custo máximo de leitura a 2 GB;
3. consulta apenas Campinas e somente as colunas necessárias;
4. agrupa por ano, bioma e classe, sem somar níveis hierárquicos entre si;
5. rejeita área negativa, linhas vazias e série sem dados de 2025;
6. gera CSV, SHA-256 e manifesto de proveniência;
7. mantém `ingestion_status=not_ingested` e não escreve no PostGIS/Supabase.

## Ressalva de atualidade

A página da tabela apresenta Coleção 11 e série até 2025, mas também exibe um campo de última atualização da Base dos Dados com data antiga (21/11/2022). Por isso, o exportador exige ao menos um registro de 2025. Se a tabela não contiver 2025, a exportação será rejeitada e a fonte não deve alimentar o BI até a divergência ser esclarecida.

## Limites semânticos

- A área é a área de pixels classificados no raster de 30 m recortados por município/bioma; não é área legal do município ou de imóvel.
- Campinas pode ser representada por mais de um bioma; para totais municipais, somar as linhas dos biomas uma vez, após agrupar pela classe/ano.
- Os códigos de classe e seus níveis hierárquicos devem ser interpretados com o dicionário da Coleção 11.
- A estatística municipal não permite inferir cobertura dentro de um imóvel CAR específico.
- A carga em produção exige validação do CSV, manifesto, dicionário e política de atualização em uma etapa separada.

## Referências técnicas

- Base dos Dados — conjunto MapBiomas Estatísticas: https://basedosdados.org/dataset/ac963ae2-b7a4-4505-8537-fc146ee4f4c7
- Documentação BigQuery: https://basedosdados.org/docs/access_data_bq
- Documentação de pacotes: https://basedosdados.org/docs/access_data_packages
- FAQ sobre acesso gratuito e limites: https://basedosdados.org/faq
- MapBiomas — estatísticas oficiais: https://brasil.mapbiomas.org/downloads/estatisticas/
