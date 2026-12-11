# CAR Acesso — MVP técnico

Primeira fatia funcional do Desafio 3 do InovaCAR. O protótipo importa um CSV autorizado para DuckDB, registra metadados de origem e permite consultas filtradas por API e exportação CSV limitada.

> **Estado:** protótipo inicial em desenvolvimento. Não está integrado às APIs autenticadas do SICAR, não é serviço oficial e não certifica regularidade ambiental. Não use dados pessoais nem publique resultados sem confirmar licença, finalidade e autorização.

## 1. Requisitos

- Python 3.11 ou superior.
- Acesso a um arquivo CSV cuja origem e condições de uso tenham sido verificadas.

## 2. Instalação local

Na pasta `prototype/car-acesso`:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -e ".[dev]"
```

## 3. Importar um conjunto

```bash
python -m app.ingest caminho/para/conjunto.csv \
  --fonte "Nome oficial da fonte" \
  --url "https://endereco-oficial-do-conjunto" \
  --licenca "Licença verificada" \
  --versao "Identificador ou data da versão"
```

A importação calcula SHA-256 do arquivo, registra tamanho, data de captura, contagem de linhas, colunas, fonte, licença declarada e versão. O banco DuckDB é criado localmente e não é versionado.

A primeira versão aceita CSV/TXT. Shapefile, GeoPackage e GeoJSON ainda não são suportados pelo importador. Não converta arquivos oficiais sem preservar o original e registrar o procedimento.

## 4. Executar

```bash
uvicorn app.main:app --reload
```

- Saúde: http://127.0.0.1:8000/api/v1/health
- Catálogo: http://127.0.0.1:8000/api/v1/catalog
- Documentação interativa: http://127.0.0.1:8000/docs

## 5. Consultar

```bash
curl -X POST http://127.0.0.1:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {"UF": "SP"},
    "fields": ["codigo_imovel", "municipio"],
    "limit": 100,
    "offset": 0
  }'
```

Os nomes de campos são exatamente os encontrados no arquivo importado. O backend rejeita campos desconhecidos e usa parâmetros SQL para valores de filtros.

## 6. Exportar

A rota inicial `GET /api/v1/export.csv` oferece filtros opcionais padronizados `uf`, `municipio` e `situacao`, desde que esses campos existam com esses nomes no conjunto importado. Para esquemas diferentes, use `POST /api/v1/query`; o endpoint de exportação será generalizado na próxima iteração.

A exportação é síncrona, transmitida em lotes de até 2.000 linhas por bloco e limitada por `CAR_ACESSO_MAX_EXPORT_ROWS`. Isso reduz a necessidade de manter todo o CSV serializado em memória, mas ainda não implementa fila assíncrona. Geometria espacial e links temporários protegidos também não fazem parte desta primeira fatia.

## 7. Testes

```bash
pytest
```

Os testes usam uma amostra sintética identificada no próprio teste; ela não representa dados reais do CAR.

## 8. Próxima etapa técnica

1. Obter e validar um arquivo oficial público, sua licença, versão e dicionário.
2. Inspecionar cabeçalho e codificação sem expor dados pessoais.
3. Adaptar o mapeamento de campos reais.
4. Testar consulta seletiva e exportação com o mesmo recorte de referência.
5. Medir bytes, tempo e volume retornado.
6. Implementar ingestão geoespacial (GeoPackage/GeoJSON ou Shapefile) e filtros espaciais.
7. Implementar exportação assíncrona e autenticação antes de qualquer implantação compartilhada.

## 9. Fonte oficial e validação inicial

A Dataprev informou em 2026 que a Consulta Pública do CAR permite downloads de dados geoespaciais filtrados até o nível municipal. O formato exato, os parâmetros técnicos, a licença e as condições para automação ainda precisam ser verificados com uma amostra real. A página é uma aplicação dinâmica e não expôs esses detalhes na inspeção automatizada inicial.

Consulte o registro de evidências em [`docs/07-validacao/validacao-fonte-publica-car.md`](../../../docs/07-validacao/validacao-fonte-publica-car.md).

## 10. Links oficiais

- Consulta Pública do CAR: https://consulta.car.gov.br/
- Página institucional SICAR e catálogo de conjuntos/APIs: https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar
- Dados abertos: https://dados.gov.br/

A consulta pública informa disponibilização de downloads e indicadores. O método concreto de obtenção, os formatos, eventuais controles de acesso, licença e possibilidade de ingestão automatizada precisam ser verificados antes de automatizar coleta. Não contornar CAPTCHA ou qualquer controle do serviço.
