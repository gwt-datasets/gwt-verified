
<img width="2185" height="513" alt="Image" src="https://github.com/user-attachments/assets/77c8bcef-e1ea-4146-a077-f89b615fbaab" />

---

# Pipeline

## 1) Analise of metrics

1. **`analysis-of-metrics/main.py`** → `projects-dataset.json` + `GivenWhenThen` (dataset final) → `output/analysis-of-metrics.json`
   Coleta métricas de cada repositório: GitHub, CI/CD, número de `.feature`, etc.

2. **`scripts/generate_reports.py`** → `analysis-of-metrics.json` + `GivenWhenThen.json` → `reports/summary_report.csv` + ...

---
## 2) Projects Filter

3. **`scripts/projects_filter.py`** → `summary_report.csv` → `reports/filter/dataset_1.csv` (padrões de nome: não-toy, tem CI/CD) + `reports/filter/dataset_2.csv` (maturidade: filtro de nome + stars > 10 + contributors > 2 + commits > 100 + CI/CD)

--

## 3) Containerization

4. **`scripts/template.py`** → `./reports/filter/dataset_1.csv` + `./data/GivenWhenThen.json` → `template.json`

5. **Análise manual dos repositórios** para gerar Docker e rodar os testes Cucumber → `output/commands.json`

---

## 4) Run Projects -  Execução dos testes Cucumber 

**`scripts/run_projects_tests.py`** executa os comandos definidos no arquivo `commands*.json` para cada repositório. O script agora suporta dois modos:

- **execução simples**: apenas roda os comandos e registra sucesso/falha
- **análise completa**: além da execução, coleta métricas Cucumber e estatísticas de performance

### Execução simples

Esse é o modo recomendado quando o objetivo é **só rodar todos os testes dos repositórios com base no `commands`**, sem coletar métricas nem gerar CSV de performance.

```makefile
tests:
    mkdir -p ./logs ./output
    python -B scripts/run_projects_tests.py ./output/commands_teste.json \
        -o ./output/resultados_teste.json \
        --execution-only \
        --log ./logs/results.txt
```

### Parâmetros mais úteis no modo simples

| Parâmetro | Descrição |
|---|---|
| `-o`, `--output` | Arquivo JSON com o resultado por repositório |
| `--execution-only` | Desabilita coleta de métricas Cucumber e análise estatística |
| `--log` | Salva o log completo da execução |
| `--filter-repo` | Executa apenas um repositório específico |
| `--timeout` | Define timeout por comando |
| `--no-prune` | Desabilita a limpeza Docker inicial e entre runs |

### Arquivos de saída no modo simples

| Arquivo | Conteúdo |
|---|---|
| `output/resultados_teste.json` | Status por repositório, runs executadas, return codes e trechos de stdout/stderr |
| `logs/results.txt` | Log completo da execução |

### Análise estatística de performance

Se você quiser repetir as execuções e também classificar repositórios lentos/instáveis, use o alvo separado:

```makefile
tests_analysis:
    mkdir -p ./logs ./output
    python -B scripts/run_projects_tests.py ./output/commands_teste.json \
        -o ./output/resultados_teste.json \
        --runs 3 \
        --cv-threshold 0.5 \
        --csv ./output/performance_analysis.csv \
        --log ./logs/results.txt
```

### Parâmetros adicionais da análise

| Parâmetro | Valor típico | Descrição |
|---|---|---|
| `--runs` | `3` | Número de execuções por repositório para análise estatística |
| `--cv-threshold` | `0.5` | Limiar do coeficiente de variação para classificar instabilidade |
| `--csv` | `./output/performance_analysis.csv` | Exporta a análise estatística por repositório |

No modo de análise, o script continua calculando métricas Cucumber, tempos por run e classificação de performance para identificar repositórios potencialmente problemáticos.


7. **Análise e adaptações** para gerar como saída os reports → `reports.json`
---

## 5) + 6) Scenario Extraction

8. **`cucumber_dataset_generator`** → `reports.json` + `commands.json` → `GivenWhenThenVerified.jsonl`

Observação sobre verificação dos snapshots:

- `config/excluded_snapshot_cases.json` contém exclusões manuais para snapshots já conhecidos como inválidos. Os alvos `make dataset` e `make dataset_verified` aplicam essa lista antes de escrever o JSONL.
- `make dataset` usa o report do snapshot isolado quando ele já existe e está atualizado, mas faz fallback para o report original do repositório quando esse report isolado ainda não foi gerado.

---

## 6.1) Snapshots Validation => (dataset final de entradas)

src/validate-dataset-verified.py

./output/GivenWhenThenVerified.jsonl + reports/manual-analysis => GWT-Verified.jsonl

python3 -B src/validate-dataset-verified.py --input ./output/GivenWhenThenVerified.jsonl --repos-dir reports/manual-analysis --output ./output/GWT-Verified.jsonl