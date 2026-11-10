# Análise de Repositórios BDD - Given When Then

Este projeto analisa repositórios que utilizam BDD (Behavior-Driven Development) com foco em arquivos `.feature` do Cucumber/Gherkin.

## 📋 Funcionalidades

O projeto realiza análise completa de repositórios incluindo:

### 🔍 Análise via GitHub API
- ⭐ Stars, forks, watchers
- 📝 Total de commits e último commit
- 👥 Contribuidores
- 🌿 Total de branches
- 🏷️ Releases
- 📅 Datas de criação, atualização e último push
- 📊 Linguagem principal

### 🔧 Detecção de CI/CD
Detecta automaticamente configurações de CI/CD:
- GitHub Actions
- Travis CI
- Circle CI
- Jenkins
- GitLab CI
- Azure Pipelines
- Bitbucket Pipelines
- AppVeyor
- Drone
- E outros...

### 📄 Análise de Arquivos .feature
- Contagem de arquivos `.feature` por repositório
- Comparação entre dataset e arquivos locais
- Total de arquivos `.feature` encontrados

### 📁 Análise de Arquivos do Projeto
- Contagem total de arquivos
- Total de arquivos da linguagem principal (.rb, .js/.ts, .java, etc)
- Tamanho total do repositório em bytes

## 🚀 Instalação

### 1. Clone o repositório

```bash
git clone <seu-repositorio>
cd <diretorio-do-projeto>
```

### 2. Crie um ambiente virtual (recomendado)

```bash
python -m venv venv

# Linux/Mac
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

**Dependências principais:**
- `pandas` - Manipulação de dados
- `PyGithub` - API do GitHub
- `python-dotenv` - Variáveis de ambiente
- `tqdm` - Barra de progresso
- `openpyxl` - Geração de planilhas Excel (opcional)

```bash
# Instalação completa (com Excel)
pip install -r requirements.txt

# Ou instalar openpyxl separadamente
pip install openpyxl
```

### 4. Configure as variáveis de ambiente

Copie o arquivo `.env.example` para `.env`:

```bash
cp .env.example .env
```

Edite o arquivo `.env` e configure:

```env
# Token do GitHub (obrigatório)
GITHUB_TOKEN=seu_token_aqui

# Caminho base dos repositórios clonados (opcional)
REPOS_BASE_PATH=/caminho/para/repositorios
```

**Como obter um token do GitHub:**
1. Acesse https://github.com/settings/tokens
2. Clique em "Generate new token (classic)"
3. Dê um nome descritivo (ex: "BDD Analysis")
4. Selecione as permissões: `repo` (read)
5. Clique em "Generate token"
6. Copie o token e cole no arquivo `.env`

## 📊 Datasets Necessários

O projeto precisa de dois arquivos JSON:

### 1. `GivenWhenThen.json`
Coloque em `data/GivenWhenThen.json`

```json
[
  {
    "repository": "owner/repo-name",
    "language": "ruby",
    "normalized_repo_path": "/path/to/repo",
    "feature_file": "features/example.feature"
  }
]
```

### 2. `projects-dataset.json`
Coloque em `data/projects-dataset.json`

```json
{
  "timestamp": "2025-10-26T23:57:28.492255",
  "metadata": {
    "total_unique_repositories": 4327
  },
  "repositories": {
    "nodejs": [
      {
        "name": "owner/repo-name",
        "url": "https://github.com/owner/repo-name",
        "stars": 9649
      }
    ]
  }
}
```

## 🎯 Uso

### Análise Completa

```bash
# Executar análise de todos os repositórios
python src/main.py

# Ou usar o Makefile
make run
```

### Análise com Limite de Repositórios (para testes)

Edite o arquivo `src/main.py` e modifique a linha:

```python
pipeline.run_analysis(
    limit=10,  # Analisa apenas 10 repositórios
    skip_github=False
)
```

### Análise Sem GitHub API (somente local)

```python
pipeline.run_analysis(
    limit=None,
    skip_github=True  # Pula consultas à API do GitHub
)
```

### Gerar Relatórios

Após executar a análise principal:

```bash
# Com dataset GivenWhenThen (gera datasets filtrados)
python src/generate_reports.py output/analysis-of-metrics.json data/GivenWhenThen.json

# Sem dataset GivenWhenThen (sem datasets filtrados)
python src/generate_reports.py output/analysis-of-metrics.json

# Ou usar o Makefile
make reports
```

## 📁 Estrutura do Projeto

```
.
├── src/
│   ├── main.py                    # Script principal
│   ├── generate_reports.py        # Geração de relatórios
│   └── core/
│       ├── dataset_loader.py      # Carregamento dos datasets
│       ├── github_analyzer.py     # Análise via GitHub API
│       ├── cicd_detector.py       # Detecção de CI/CD
│       └── local_analyzer.py      # Análise local de repositórios
├── data/
│   ├── GivenWhenThen.json        # Dataset de features (você fornece)
│   └── projects-dataset.json   # Dataset de projetos (você fornece)
├── output/
│   └── analysis-of-metrics.json     # Resultado da análise (gerado)
├── reports/                       # Relatórios gerados
│   ├── summary_report.csv
│   ├── metrics_report.xlsx
│   ├── cicd_report.csv
│   ├── features_report.csv
│   ├── statistics_report.txt
│   └── GivenWhenThen_*.json      # Datasets filtrados
├── requirements.txt               # Dependências Python
├── .env.example                   # Exemplo de configuração
├── .env                           # Configuração (você cria)
├── Makefile                       # Comandos úteis
└── README.md                      # Esta documentação
```

## 📤 Relatórios Gerados

### 1. `summary_report.csv`
Sumário geral de todos os repositórios analisados.

**Colunas:**
| Coluna | Descrição | Exemplo |
|--------|-----------|---------|
| `repository` | Nome completo do repositório | `cucumber/cucumber-js` |
| `language` | Linguagem principal | `nodejs`, `ruby`, `java` |
| `stars` | Número de estrelas no GitHub | `5123` |
| `forks` | Número de forks | `892` |
| `total_commits` | Total de commits | `3456` |
| `total_contributors` | Total de contribuidores | `87` |
| `total_releases` | Total de releases publicadas | `42` |
| `has_cicd` | Tem CI/CD configurado | `True` / `False` |
| `cicd_tools_count` | Quantidade de ferramentas CI/CD | `2` |
| `cicd_tools` | Ferramentas CI/CD detectadas | `github_actions, travis_ci` |
| `feature_files_dataset` | Arquivos .feature no dataset | `15` |
| `total_feature_files` | Arquivos .feature encontrados localmente | `18` |
| `total_files` | Total de arquivos no repositório | `1234` |
| `total_language_files` | Arquivos da linguagem principal (.rb, .js, .java) | `456` |
| `repository_size_bytes` | Tamanho do repositório em bytes | `52428800` |
| `repository_size_mb` | Tamanho do repositório em MB | `50.0` |
| `created_at` | Data de criação | `2015-03-15T10:30:00Z` |
| `last_commit_date` | Data do último commit | `2025-01-20T14:22:00Z` |
| `api_success` | Se a consulta API teve sucesso | `True` / `False` |

---

### 2. `metrics_report.xlsx` 📊
Planilha Excel com **9 abas** para análise interativa (ordenável e filtrável).

#### **Aba 1: Todos os Repositórios**
Dados completos de todos os repositórios analisados.

**Colunas:**
| Coluna | Descrição |
|--------|-----------|
| `repository` | Nome completo do repositório |
| `language` | Linguagem principal |
| `stars` | Estrelas no GitHub |
| `forks` | Forks no GitHub |
| `watchers` | Watchers no GitHub |
| `open_issues` | Issues abertas |
| `total_commits` | Total de commits |
| `total_contributors` | Total de contribuidores |
| `total_branches` | Total de branches |
| `total_releases` | Total de releases |
| `has_cicd` | Tem CI/CD (`True`/`False`) |
| `cicd_tools_count` | Quantidade de ferramentas CI/CD |
| `cicd_tools` | Lista de ferramentas (separadas por vírgula) |
| `feature_files_dataset` | Features no dataset |
| `total_feature_files` | Features encontradas localmente |
| `feature_files_match` | Se dataset e local coincidem |
| `total_files` | Total de arquivos |
| `total_language_files` | Arquivos da linguagem principal |
| `repository_size_bytes` | Tamanho em bytes |
| `repository_size_mb` | Tamanho em megabytes |
| `repository_size_gb` | Tamanho em gigabytes |
| `created_at` | Data de criação |
| `updated_at` | Data de atualização |
| `pushed_at` | Data do último push |
| `last_commit_date` | Data do último commit |
| `archived` | Se está arquivado |
| `api_success` | Sucesso na consulta API |

#### **Aba 2: Top 50 Stars**
Top 50 repositórios mais populares (ordenados por estrelas).

**Colunas:**
- `repository`, `language`, `stars`, `forks`, `total_commits`, `has_cicd`, `cicd_tools`

#### **Aba 3: Top 50 Commits**
Top 50 repositórios mais ativos (ordenados por commits).

**Colunas:**
- `repository`, `language`, `total_commits`, `total_contributors`, `stars`, `has_cicd`

#### **Aba 4: Com CI-CD**
Apenas repositórios que possuem CI/CD configurado (ordenados por stars).

**Colunas:** Todas as colunas da Aba 1

#### **Aba 5: Sem CI-CD**
Apenas repositórios sem CI/CD (ordenados por stars).

**Colunas:** Todas as colunas da Aba 1

#### **Aba 6: Por Linguagem**
Estatísticas agregadas por linguagem de programação.

**Colunas:**
| Coluna | Descrição |
|--------|-----------|
| `language` | Linguagem (índice) |
| `total_repos` | Total de repositórios |
| `total_stars` | Soma de todas as stars |
| `avg_stars` | Média de stars por repo |
| `max_stars` | Máximo de stars |
| `total_forks` | Soma de todos os forks |
| `avg_forks` | Média de forks |
| `total_commits` | Soma de todos os commits |
| `avg_commits` | Média de commits |
| `repos_with_cicd` | Quantidade com CI/CD |
| `total_files` | Total de arquivos |
| `total_language_files` | Total de arquivos da linguagem |
| `total_size_mb` | Tamanho total em MB |
| `cicd_percentage` | Percentual com CI/CD (%) |

#### **Aba 7: Features**
Análise de arquivos `.feature` do Cucumber/Gherkin.

**Colunas:**
| Coluna | Descrição |
|--------|-----------|
| `repository` | Nome do repositório |
| `language` | Linguagem |
| `feature_files_dataset` | Features no dataset original |
| `total_feature_files` | Features encontradas localmente |
| `feature_files_match` | Se os números coincidem |
| `has_cicd` | Se tem CI/CD |
| `difference` | Diferença (local - dataset) |

#### **Aba 8: Ferramentas CI-CD**
Detalhamento de quais ferramentas CI/CD cada repositório usa.

**Colunas:**
| Coluna | Descrição |
|--------|-----------|
| `repository` | Nome do repositório |
| `language` | Linguagem |
| `tool` | Ferramenta CI/CD (ex: `github_actions`, `travis_ci`) |
| `stars` | Estrelas do repositório |

#### **Aba 9: Estatísticas Gerais**
Resumo executivo com métricas gerais.

**Colunas:**
| Métrica | Valor |
|---------|-------|
| Total de Repositórios | `432` |
| Repositórios com CI/CD | `287` |
| Repositórios sem CI/CD | `145` |
| Percentual com CI/CD | `66.43%` |
| Total de Stars | `125348` |
| Total de Forks | `34521` |
| Total de Commits | `456789` |
| Total de Feature Files (Dataset) | `3421` |
| Total de Feature Files (Local) | `3456` |
| Média de Stars | `290.15` |
| Média de Commits | `1057.38` |
| Tamanho Total (GB) | `125.43` |

---

### 3. `cicd_report.csv`
Relatório detalhado de arquivos/diretórios CI/CD encontrados.

**Colunas:**
| Coluna | Descrição | Exemplo |
|--------|-----------|---------|
| `repository` | Nome do repositório | `cucumber/cucumber-ruby` |
| `language` | Linguagem | `ruby` |
| `cicd_tool` | Ferramenta CI/CD | `github_actions` |
| `cicd_path` | Caminho do arquivo/diretório | `.github/workflows` |
| `cicd_type` | Tipo (`file` ou `directory`) | `directory` |
| `workflow_files` | Arquivos dentro (se for diretório) | `ci.yml, deploy.yml` |

---

### 4. `features_report.csv`
Relatório focado em arquivos `.feature`.

**Colunas:**
| Coluna | Descrição | Exemplo |
|--------|-----------|---------|
| `repository` | Nome do repositório | `cucumber/cucumber-js` |
| `language` | Linguagem | `nodejs` |
| `feature_files_dataset` | Features no dataset | `12` |
| `total_feature_files` | Features encontradas localmente | `12` |
| `match` | Se os números coincidem | `True` / `False` |

---

### 5. `statistics_report.txt`
Relatório textual com estatísticas detalhadas e rankings.

**Seções:**
1. **Informações da Análise**
   - Data/hora de início e fim
   - Duração total
   - Total de repositórios analisados

2. **Distribuição por Linguagem**
   - Quantidade de repositórios por linguagem

3. **Estatísticas de CI/CD**
   - Total com/sem CI/CD
   - Percentual com CI/CD

4. **CI/CD por Linguagem**
   - Para cada linguagem:
     - Total de repos
     - Quantos têm CI/CD
     - Quantos não têm
     - Percentual com CI/CD

5. **Ferramentas CI/CD Mais Usadas**
   - Ranking de ferramentas

6. **Estatísticas de Arquivos .feature**
   - Total no dataset vs local
   - Correspondências e divergências
   - Médias

7. **Estatísticas de Arquivos**
   - Total de arquivos
   - Média por repositório

8. **Estatísticas de Tamanho**
   - Tamanho total em GB
   - Tamanho médio

9. **Top 10 Repositórios por Estrelas**

10. **Top 10 Repositórios por Commits**

---

### 6. Datasets Filtrados (`GivenWhenThen_*.json`)

#### `GivenWhenThen_with_cicd.json`
Dataset original filtrado com apenas repositórios que **têm CI/CD**.

#### `GivenWhenThen_without_cicd.json`
Dataset original filtrado com apenas repositórios que **não têm CI/CD**.

#### `GivenWhenThen_popular_with_cicd.json`
Repositórios com CI/CD e **mais de 100 stars**.

#### `GivenWhenThen_github_actions.json`
Repositórios que usam especificamente **GitHub Actions**.

**Formato dos datasets filtrados:**
```json
[
  {
    "repository": "owner/repo-name",
    "language": "ruby",
    "normalized_repo_path": "/path/to/repo",
    "feature_file": "features/example.feature"
  }
]
```

---

## 🎯 Exemplos de Uso dos Relatórios

### 📊 Analisar no Excel
1. Abra `metrics_report.xlsx`
2. Use as **abas** para diferentes visões
3. **Ordene** clicando nos cabeçalhos
4. **Filtre** usando filtros do Excel
5. Crie **tabelas dinâmicas** para análises customizadas

### 📈 Análises Recomendadas

**1. Qual linguagem tem mais adoção de CI/CD?**
- Use a aba **"Por Linguagem"**
- Ordene por `cicd_percentage`

**2. Quais são os repositórios mais populares com CI/CD?**
- Use a aba **"Com CI-CD"**
- Já está ordenado por `stars`

**3. Qual ferramenta CI/CD é mais usada?**
- Use a aba **"Ferramentas CI-CD"**
- Crie tabela dinâmica: `tool` vs contagem

**4. Repositórios com divergência de features?**
- Use a aba **"Features"**
- Filtre onde `feature_files_match = False`

**5. Correlação entre stars e uso de CI/CD?**
- Use a aba **"Todos os Repositórios"**
- Compare `stars` vs `has_cicd`

---

## ⚙️ Configurações Avançadas

### Ignorar Diretórios na Análise

Edite `src/core/local_analyzer.py` e modifique a lista `IGNORED_DIRS`:

```python
IGNORED_DIRS = {
    '.git', '__pycache__', 'node_modules', 
    'venv', 'build', 'dist'
    # Adicione mais conforme necessário
}
```

### Adicionar Novos Detectores de CI/CD

Edite `src/core/cicd_detector.py` e adicione ao dicionário `CICD_INDICATORS`:

```python
CICD_INDICATORS = {
    'nova_ferramenta': [
        'config-file.yml',
        '.config-dir',
    ],
}
```

### Adicionar Novas Linguagens

Edite `src/main.py` e adicione ao dicionário `LANGUAGE_EXTENSIONS`:

```python
LANGUAGE_EXTENSIONS = {
    'ruby': ['.rb'],
    'nodejs': ['.js', '.ts'],
    'java': ['.java'],
    'sua_linguagem': ['.ext1', '.ext2'],
}
```

---

## 🔒 Rate Limits da API do GitHub

A API do GitHub tem limites:
- **Autenticado**: 5.000 requisições/hora
- **Não autenticado**: 60 requisições/hora

O script:
- ✅ Verifica o rate limit automaticamente
- ✅ Aguarda se necessário
- ✅ Adiciona pausas entre requisições

Para grandes análises (>1000 repos), considere:
1. Executar em lotes menores (`limit=100`)
2. Usar `skip_github=True` para análise local primeiro
3. Executar análise GitHub separadamente

---

## 🐛 Troubleshooting

### Erro: "GITHUB_TOKEN não configurado"
- Certifique-se de ter criado o arquivo `.env`
- Verifique se o token está correto
- Token deve ter permissão `repo` (read)

### Erro: "Arquivo não encontrado"
- Verifique se `GivenWhenThen.json` está em `data/`
- Verifique se `projects-dataset.json` está em `data/`

### Erro: "Rate limit exceeded"
- Aguarde o reset (horário mostrado no erro)
- Use `skip_github=True` para análise local
- Reduza o número de repositórios com `limit=N`

### Aviso: "openpyxl não está instalado"
```bash
pip install openpyxl
```
- Se não instalar, o Excel não será gerado (mas CSV sim)

### Repositório não encontrado localmente
- Verifique se o caminho em `normalized_repo_path` está correto
- Verifique se configurou `REPOS_BASE_PATH` no `.env`
- Certifique-se de que os repositórios foram clonados

---

## 📈 Exemplo de Uso Completo

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Configurar token
echo "GITHUB_TOKEN=seu_token_aqui" > .env
echo "REPOS_BASE_PATH=/caminho/para/repos" >> .env

# 3. Executar análise (teste com 5 repos)
# Edite src/main.py: limit=5
python src/main.py

# 4. Gerar relatórios
python src/generate_reports.py output/analysis-of-metrics.json data/GivenWhenThen.json

# 5. Ver resultados
cat reports/statistics_report.txt
open reports/metrics_report.xlsx  # Mac
xdg-open reports/metrics_report.xlsx  # Linux
start reports/metrics_report.xlsx  # Windows
```

---

## 🤝 Contribuindo

Sugestões de melhorias:

1. **Análise de Qualidade de Código**
   - Integração com SonarQube
   - Análise de cobertura de testes

2. **Métricas Avançadas**
   - Frequência de commits
   - Tempo médio entre releases
   - Taxa de issues fechadas

3. **Visualizações**
   - Gráficos com matplotlib/plotly
   - Dashboard interativo

4. **Exportação**
   - Gráficos em PDF
   - Dashboard HTML

---

## 📝 Licença

MIT License - Sinta-se livre para usar e modificar este projeto.
