# Geração do dataset GWT Verified

Como resumido na Figura X, a construção do dataset **GWT Verified** foi organizada em seis etapas: **(1)** análise de métricas do corpus inicial, **(2)** filtragem de projetos, **(3)** containerização manual e padronização de comandos de execução, **(4)** execução dos projetos e consolidação dos relatórios Cucumber, **(5)** extração estruturada de cenários e artefatos de suporte, e **(6)** criação e verificação de snapshots por cenário. O objetivo desse pipeline não foi apenas transformar um corpus inicial de especificações Given-When-Then em um dataset rastreável, mas, **gerar um dataset de casos de teste BDD que sejam de fato executáveis e que passem em execução reproduzível**, preservando ainda seu vínculo com os step definitions e com o código do sistema sob teste.

Embora o dataset de projetos (coletado na primeira etapa de geração do GWT) registre um universo mais amplo de **4.327 repositórios descobertos**, este pipeline opera efetivamente sobre o subconjunto materializado do dataset GWT, composto por **2.289 entradas de arquivos `.feature`** distribuídas em **756 repositórios únicos**. Em outras palavras, a geração do dataset verificado não parte do universo bruto de descoberta, mas do subconjunto para o qual já existia mapeamento explícito entre repositório, linguagem, caminho normalizado e arquivo `.feature`. Mais importante, o objetivo do pipeline não é maximizar a quantidade de cenários preservados, e sim gerar um novo dataset de entradas com evidência concreta de executabilidade e aprovação pensando em cases de projetos reais que usam BDD.

## 1. Analysis of Metrics

### 1.1 Objetivo analítico

A primeira etapa teve como objetivo caracterizar o corpus inicial sob uma perspectiva de **maturidade de projeto**, **presença de automação**, **consistência entre o dataset e o repositório local** e **dimensão estrutural do código-fonte**. Em termos metodológicos, essa etapa aproxima-se da literatura de mineração de repositórios, na qual a curadoria prévia do corpus é decisiva para reduzir ruído e evitar inferências baseadas em projetos não representativos [4], [5]. No contexto deste trabalho, essas métricas não foram coletadas apenas para fins descritivos: elas serviram como base para identificar quais projetos tinham maior probabilidade de gerar **casos executáveis que pudessem ser efetivamente aprovados**.

No código, essa etapa é implementada principalmente por `src/main.py`, que orquestra quatro fontes de evidência:

1. `GivenWhenThen.json`, para obter os repositórios efetivamente presentes no corpus.
2. GitHub API, para coletar métricas públicas de atividade e popularidade.
3. Análise local de arquivos, para contar `.feature`, arquivos totais, arquivos da linguagem principal e tamanho do repositório.
4. Heurísticas de detecção de CI/CD, baseadas na presença de arquivos e diretórios conhecidos.


Para isso, foi desenvolvido

### 1.2 Métricas coletadas

As métricas coletadas podem ser organizadas em quatro grupos.

**Métricas de repositório via GitHub API**

- estrelas (`stars`)
- forks (`forks`)
- watchers (`watchers`)
- issues abertas (`open_issues`)
- data de criação, atualização, último push e último commit
- total de commits
- total de contribuidores
- total de branches
- total de releases
- branch padrão e status de arquivamento

**Métricas de automação**

- presença ou ausência de CI/CD (`has_cicd`)
- número de ferramentas detectadas (`cicd_count`)
- lista nominal de ferramentas encontradas

**Métricas de especificação BDD**

- quantidade de arquivos `.feature` no corpus (`feature_files_from_dataset`)
- quantidade de arquivos `.feature` encontrados localmente (`total_feature_files`)
- correspondência exata entre ambas as contagens

**Métricas estruturais do repositório**

- total de arquivos
- total de arquivos da linguagem principal
- tamanho bruto do repositório em bytes

### 1.3 Heurísticas implementadas

A detecção de CI/CD em `src/core/cicd_detector.py` é heurística e baseada na presença de artefatos como `.github/workflows`, `.travis.yml`, `.circleci`, `Jenkinsfile`, `.gitlab-ci.yml`, `azure-pipelines.yml`, entre outros. Portanto, ela identifica **evidência configuracional de automação**, e não a execução efetiva de pipelines.

Já a contagem de arquivos em `src/core/local_analyzer.py` ignora diretórios normalmente associados a dependências, build ou cache, como `.git`, `node_modules`, `vendor`, `dist`, `build`, `.gradle`, `target`, `venv` e semelhantes. Essa escolha reduz ruído estrutural e torna a métrica mais próxima do conteúdo mantido pelo projeto.

### 1.4 Resultados quantitativos da etapa

O corpus inicial analisado contém **756 repositórios únicos** e **2.289 entradas de `.feature`**, com a seguinte distribuição por linguagem:

| Linguagem | Repositórios | Entradas `.feature` |
|---|---:|---:|
| Java | 453 | 1.755 |
| Node.js | 221 | 380 |
| Ruby | 82 | 154 |
| **Total** | **756** | **2.289** |

Após a coleta de métricas, os principais resultados agregados foram:

| Métrica | Valor |
|---|---:|
| Repositórios analisados | 756 |
| Consultas GitHub API bem-sucedidas | 750 |
| Repositórios com CI/CD | 245 |
| Repositórios sem CI/CD | 511 |
| Proporção com CI/CD | 32,41% |
| Repositórios com correspondência exata entre `.feature` do corpus e do repositório local | 400 |
| Repositórios com divergência entre as duas contagens | 356 |

A distribuição de CI/CD por linguagem mostra um comportamento desigual:

| Linguagem | Repositórios | Repositórios com CI/CD | Percentual com CI/CD |
|---|---:|---:|---:|
| Node.js | 221 | 108 | 48,87% |
| Ruby | 82 | 25 | 30,49% |
| Java | 453 | 112 | 24,72% |

As ferramentas de automação detectadas com maior frequência foram:

| Ferramenta | Repositórios |
|---|---:|
| GitHub Actions | 185 |
| Travis CI | 35 |
| Jenkins | 19 |
| CircleCI | 10 |
| AppVeyor | 10 |
| Azure Pipelines | 8 |
| GitLab CI | 3 |
| Drone | 2 |
| Semaphore | 1 |

Esse resultado é coerente com a literatura recente sobre integração contínua em plataformas abertas, que identifica a automação de build e teste como um forte marcador de disciplinamento do processo, embora não suficiente, isoladamente, para caracterizar maturidade de engenharia [6], [7].

### 1.5 Interpretação dos resultados

Do ponto de vista metodológico, essa etapa cumpriu duas funções. Primeiro, ela ofereceu uma **visão descritiva do corpus**, revelando forte predominância de Java em número de repositórios e de arquivos `.feature`, mas maior presença relativa de CI/CD em Node.js. Segundo, ela forneceu **variáveis de filtragem** para as próximas etapas, especialmente presença de CI/CD, stars, commits, contribuidores e indícios textuais de projetos toy ou instrucionais.

As **356 divergências** entre a quantidade de `.feature` do corpus e a quantidade encontrada localmente são particularmente relevantes. Elas sugerem que o corpus original e o estado atual dos repositórios não são perfeitamente isomórficos, o que é esperado em mineração de repositórios vivos: arquivos podem ter sido removidos, adicionados, movidos ou gerados posteriormente. Em vez de tratar essa divergência como erro, o pipeline a usa como evidência de que a construção do dataset final precisa ser baseada em **execução concreta e snapshots isolados**, e não apenas em metadados estáticos.

### 1.6 Limitações dessa etapa

Há três limitações importantes que devem ser explicitadas no paper.

1. A detecção de CI/CD é sintática, baseada em arquivos conhecidos, e não valida a corretude nem a atualidade do pipeline.
2. A métrica `total_language_files` é calculada a partir das extensões mais frequentes observadas localmente; portanto, em repositórios muito heterogêneos, ela pode subestimar arquivos da linguagem principal se essa extensão não estiver entre as mais frequentes.
3. Stars, commits e contribuidores são úteis como sinais de maturidade, mas não devem ser interpretados como equivalentes a qualidade de software. Por isso, eles foram usados em conjunto com outros critérios, e não como filtros únicos [4], [5], [8].

## 2. Projects Filter

### 2.1 Racional de filtragem

A segunda etapa teve como objetivo reduzir o corpus para um subconjunto mais promissor do ponto de vista de **executabilidade**, **maturidade mínima** e **relevância para um dataset verificável**. Em vez de assumir que todo repositório com arquivos Gherkin é adequado para compor um benchmark executável, o pipeline adota uma postura conservadora, em linha com trabalhos que alertam para a alta presença de repositórios experimentais, educacionais, espelhos e artefatos pouco representativos no GitHub [4], [5]. Em termos práticos, essa filtragem busca aumentar a chance de que as etapas seguintes produzam não apenas relatórios, mas **casos de teste que realmente executem e terminem aprovados**.

Essa etapa é implementada em `src/filter.py` e produz dois subconjuntos:

- `dataset_1.csv`: filtro operacional principal do pipeline
- `dataset_2.csv`: filtro adicional de maturidade

### 2.2 Filtro de toy projects

O primeiro mecanismo de exclusão é textual. O script converte o nome do repositório para minúsculas e remove entradas cujo nome contém padrões associados a projetos de demonstração, treinamento ou experimentação, incluindo termos como:

- `practice`
- `demo`
- `example`
- `sample`
- `tutorial`
- `learning`
- `study`
- `training`
- `course`
- `test`
- `bdd`
- `poc`
- `boilerplate`
- `skeleton`
- `templates`
- `scaffold`
- `experiment`

Esse critério é intencionalmente conservador. Seu objetivo não é afirmar que todo projeto contendo tais termos é trivial, mas reduzir o risco de incluir repositórios cuja função principal seja didática, exploratória ou de prova de conceito, e não manutenção de software em uso mais estável.

### 2.3 Filtro de CI/CD

Sobre a base depurada por nome, o `dataset_1` aplica o critério:

- `has_cicd == True`

Além disso, o conjunto é ordenado por `feature_files_dataset` em ordem decrescente, priorizando repositórios com maior volume de especificações BDD já catalogadas.

O resultado dessa filtragem foi:

| Dataset | Critérios | Repositórios |
|---|---|---:|
| `dataset_1` | remoção de toy projects + presença de CI/CD | 40 |
| `dataset_2` | filtro anterior + `stars > 10` + `contributors > 2` + `commits > 100` | 11 |

Distribuição por linguagem:

| Linguagem | `dataset_1` | `dataset_2` |
|---|---:|---:|
| Java | 22 | 6 |
| Ruby | 12 | 4 |
| Node.js | 6 | 1 |
| **Total** | **40** | **11** |

### 2.4 Filtro de maturidade

O `dataset_2` funciona como uma filtragem mais rigorosa de maturidade. Os limiares implementados são estritamente:

- `stars > 10`
- `total_contributors > 2`
- `total_commits > 100`
- `has_cicd == True`

É importante notar que o código usa o operador `>` e não `>=`. Portanto, um projeto com exatamente 10 stars, 2 contribuidores ou 100 commits não entra no conjunto.

Esse filtro é metodologicamente útil porque combina:

- um indicador comunitário (`stars`)
- um indicador de colaboração (`contributors`)
- um indicador de histórico de evolução (`commits`)
- um indicador de automação de processo (`CI/CD`)

### 2.5 Papel de `dataset_1` e `dataset_2` no pipeline

Embora os dois conjuntos sejam produzidos, o pipeline que efetivamente leva ao dataset verificado continua a partir de `dataset_1.csv`. Isso é explicitado por `src/template.py`, que recebe como entrada `./reports/dataset_1.csv`. Assim, `dataset_2` funciona como um **subconjunto de maturidade mais estrita para análise comparativa**, enquanto `dataset_1` é o **subconjunto operacional usado na fase de containerização manual**.

Em termos proporcionais, o funil é bastante seletivo:

- `dataset_1` retém **5,29%** dos 756 repositórios analisados.
- `dataset_2` retém **1,46%** dos 756 repositórios analisados.

## 3. Containerization

### 3.1 Motivação

A presença de arquivos `.feature` e até mesmo de CI/CD não garante que um projeto seja imediatamente executável em um ambiente homogêneo. Dependências externas, bancos de dados, browsers, serviços auxiliares, diferenças de versão, suposições de diretório e acoplamento ao ambiente local tornam a reprodução direta instável. Por isso, a terceira etapa consistiu em uma **análise manual de cada repositório selecionado**, seguida da definição de um conjunto padronizado de comandos de execução.

Do ponto de vista de reprodutibilidade computacional, essa escolha é coerente com o uso de containers como mecanismo de isolamento de ambiente, versionamento de dependências e redução de variabilidade de execução [9].

### 3.2 Geração do template inicial

O script `src/template.py` transforma `dataset_1.csv` e `GivenWhenThen.json` em um template JSON com um registro por repositório. Cada registro inicial contém:

- `repository`
- `language`
- `normalized_repo_path`
- `commands` (inicialmente vazio)
- `what_was_done`
- `execution_summary` com valores zerados
- `valid` inicial

Esse template serve como artefato de transição entre a filtragem automática e a curadoria manual.

### 3.3 Curadoria manual em `commands.json`

Após a inspeção manual dos 40 repositórios do `dataset_1`, o template foi enriquecido até produzir `output/commands.json`. Cada entrada consolidada registra:

- o repositório alvo
- a linguagem
- o caminho local normalizado
- a sequência ordenada de comandos necessários para execução
- uma descrição textual do que precisou ser adaptado (`what_was_done`)
- um resumo de execução (`execution_summary`)
- a marcação final `valid`

Esse artefato é metodologicamente central, porque representa a **formalização da executabilidade** do repositório. Em outras palavras, `commands.json` é o ponto em que a hipótese “este projeto contém especificações BDD” passa a ser tratada como uma hipótese operacional mais forte: “este projeto pode ser executado de maneira reprodutível para eventualmente fornecer casos aprovados ao dataset final”.

### 3.4 Padrões observados

Os 40 repositórios do `dataset_1` produziram **40 entradas** em `commands.json`. A distribuição final foi:

| Situação | Repositórios |
|---|---:|
| `valid = true` | 27 |
| `valid = false` | 13 |

Distribuição por linguagem:

| Linguagem | `valid = true` | `valid = false` |
|---|---:|---:|
| Java | 14 | 8 |
| Ruby | 8 | 4 |
| Node.js | 5 | 1 |

Os comandos definidos seguem um padrão bastante estável:

| Número de comandos | Repositórios válidos |
|---|---:|
| 2 comandos | 24 |
| 3 comandos | 3 |

Na prática, a forma predominante foi:

1. comando de limpeza/teardown do ambiente Docker
2. comando de subida e execução dos testes

Esse resultado mostra que a maior parte dos repositórios executáveis pôde ser normalizada em uma interface operacional curta, ainda que a construção dessa interface tenha exigido análise manual.

### 3.5 Significado metodológico da marcação `valid`

O campo `valid` não significa apenas “o projeto possui Docker”. Ele sintetiza um julgamento mais forte: o repositório foi considerado suficientemente reproduzível para seguir adiante no pipeline. Repositórios com comandos incompletos, ambiente instável, ausência de relatório aproveitável ou outras limitações práticas foram mantidos no artefato, mas marcados como inválidos e posteriormente descartados.

## 4. Run Projects => Reports Dataset

### 4.1 Execução padronizada

A quarta etapa consiste em executar os comandos definidos em `commands.json` e transformar a execução em uma base confiável de relatórios Cucumber. Essa fase é suportada por `src/run_cucumber_tests.py`, que:

- executa cada comando no diretório do repositório
- captura `stdout` e `stderr`
- registra códigos de retorno
- aplica timeout por comando
- pode operar em modo apenas-execução ou em modo com análise estatística de performance

Para a geração do dataset verificado, o fluxo relevante é o de **execução reprodutível por repositório**, e não o modo opcional de benchmarking repetido. O papel dessa etapa é estabelecer evidência empírica de que os casos de teste podem ser executados em ambiente controlado, condição necessária para que, nas etapas seguintes, apenas os **casos aprovados** sejam incorporados ao dataset final.

### 4.2 Parsing do output de execução

Mesmo quando o objetivo principal é obter relatórios JSON, o runner também implementa parsing do resumo textual do Cucumber, reconhecendo padrões como:

- número total e status dos cenários
- número total e status dos passos
- duração total
- duração efetiva da execução dos passos

O script considera a distinção entre:

- `execution_succeeded`: houve execução aproveitável ou parsing suficiente
- `overall_success`: todos os comandos retornaram código `0`

Essa distinção é importante porque alguns projetos podem gerar saída útil mesmo quando há falhas de teste. Ainda assim, o objetivo do pipeline não é preservar qualquer execução observável, mas restringir o dataset final aos cenários que **passam**. Por isso, nas etapas finais, o critério decisivo deixa de ser apenas “o projeto executa” e passa a ser “o cenário executa e é aprovado”.

### 4.3 Consolidação dos relatórios

Após a execução e adaptações manuais, os caminhos de relatórios Cucumber aproveitáveis foram consolidados em `output/reports.json`. Esse arquivo contém:

- `repository`
- `language`
- `normalized_repo_path`
- `reports_path`

Os números dessa etapa são:

| Artefato | Quantidade |
|---|---:|
| Repositórios em `reports.json` | 28 |
| Caminhos de relatório listados | 29 |

Há um caso especial importante: `rmpestano/cukedoctor` aparece com **dois relatórios** (`cukedoctor-converter/target/sample.json` e `cukedoctor-section-layout/target/section-layout.json`), mas permanece com `valid=false` em `commands.json`. Por isso, apesar de o arquivo de relatórios listar 28 repositórios, a etapa seguinte de fusão (`merge_datasets`) processa **27 repositórios efetivos**.

### 4.4 Interpretação

Essa etapa materializa a transição entre “projeto que aparentemente usa BDD” e “projeto cujo comportamento pôde ser executado e exportado em um formato de relatório reutilizável”. Em termos experimentais, isso reduz fortemente o risco de incluir especificações sintáticas desacopladas do fluxo real de teste.

## 5. Scenario Extraction

### 5.1 Visão geral

A quinta etapa transforma relatórios Cucumber em instâncias candidatas de dataset. Essa transformação é implementada por `src/cucumber_dataset_generator.py` e envolve quatro subproblemas principais:

1. parsear corretamente o relatório JSON do Cucumber
2. resolver o arquivo de step definition correspondente a cada passo
3. recuperar arquivos de código de sistema relacionados
4. reconstruir, para cada cenário, um fragmento `.feature` autocontido e isolável

### 5.2 Parse JSON Report

O parser assume relatórios Cucumber em JSON e percorre cada `feature` e seus `elements`. Nessa etapa:

- elementos do tipo `background` são ignorados como unidade independente
- o campo `uri` do relatório é resolvido para um arquivo `.feature` real no repositório
- caminhos de build ou `classpath:` são mapeados de volta para caminhos-fonte sempre que possível
- arquivos gerados automaticamente do ALKiln (`_alkiln_generated`) são explicitamente ignorados

O parser também trata **Scenario Outlines**. Cada linha da tabela `Examples` é expandida em uma entrada própria, com interpolação dos placeholders `<...>` tanto no nome do cenário quanto no texto dos passos. Isso é essencial porque o dataset final não modela apenas cenários sintáticos, mas **execuções observáveis e individualizadas**, cada uma delas potencialmente elegível a compor o subconjunto de casos executáveis aprovados.

### 5.3 Resolve Step Definition

Para cada passo de um cenário, o pipeline tenta resolver `match.location` para um arquivo-fonte real de step definition. O resolvedor cobre diferentes formatos observados no corpus:

- Ruby: `features/step_definitions/foo_steps.rb:12`
- Node.js/TypeScript: `features/step_definitions/foo.ts:34`
- Java em formato path:line
- Java em formato fully qualified name, como `com.example.steps.MySteps.method(String)`

No caso de Java, quando a localização vem como FQN, o código:

1. extrai a classe
2. reconstrói o caminho por pacote
3. procura a classe em diretórios-fonte usuais
4. faz fallback por busca do basename no repositório

Essa etapa é importante porque conecta o cenário executado à implementação concreta do comportamento.

### 5.4 Extract System Code

Uma vez resolvidos os arquivos de step definitions, o gerador tenta recuperar também o **código de sistema** referenciado por eles. Esse processo é estático e depende da linguagem:

- em Node.js, procura `require(...)` e `import ... from ...` com caminhos relativos
- em Ruby, procura `require`, `require_relative` e também constantes CamelCase compatíveis com convenções de autoload
- em Java, resolve imports de pacotes locais e ignora prefixes conhecidos de bibliotecas externas

O objetivo não é construir um grafo de dependências completo, mas anexar ao dataset um subconjunto de arquivos do sistema que seja imediatamente útil para tarefas de compreensão de comportamento e grounded reasoning sobre o cenário.

### 5.5 Extract Scenario

Para cada cenário, o pipeline reconstrói um fragmento `.feature` autocontido contendo:

1. o cabeçalho `Feature:` e sua descrição
2. o bloco `Background`, quando existente
3. apenas o cenário-alvo

No caso de `Scenario Outline`, o fragmento final mantém apenas a linha de exemplo selecionada, o que evita ambiguidade e garante que cada instância do dataset corresponda a uma execução específica.

Além disso, o pipeline descarta cenários que não preservam contexto mínimo de comportamento. Em termos práticos, cenários sem passos significativos de Gherkin ou sem contexto observável de `Given`/`When` são ignorados, pois não oferecem uma unidade útil de entrada para um dataset cujo foco é representar **casos de teste executáveis, interpretáveis e aprováveis**.

### 5.6 Deduplicação e limpeza semântica

Antes da escrita final, as entradas são deduplicadas por uma chave formada por:

- repositório
- caminho final do arquivo `.feature`
- hash SHA-1 do conteúdo do cenário isolado

Essa estratégia evita que o mesmo snapshot lógico apareça mais de uma vez quando múltiplos relatórios ou múltiplos caminhos convergem para o mesmo conteúdo final.

### 5.7 Resultados quantitativos da extração

Executando a extração sobre os **27 repositórios efetivamente processados**, o pipeline produziu:

| Etapa | Node.js | Java | Ruby | Total |
|---|---:|---:|---:|---:|
| Cenários extraídos (`filter=all`) | 242 | 197 | 379 | 818 |
| Casos executáveis aprovados antes da verificação por snapshot (`filter=passed`) | 189 | 175 | 372 | 736 |

As taxas de aprovação antes da verificação por snapshot foram:

| Linguagem | Aprovação pré-snapshot |
|---|---:|
| Ruby | 98,15% |
| Java | 88,83% |
| Node.js | 78,10% |

Esses números sugerem que, no subconjunto executável curado, os projetos Ruby apresentaram maior estabilidade de **casos aprovados**, enquanto Node.js concentrou maior proporção de falhas ou cenários não aprovados. Mais importante, eles mostram que a etapa de extração já incorpora explicitamente a noção de sucesso observável, porque o dataset final não é gerado a partir de `filter=all`, mas do subconjunto `filter=passed`.

## 6. Create Snapshots => GWT Verified Dataset

### 6.1 Motivação

Mesmo após a extração de cenários aprovados, ainda existe um problema metodológico relevante: o relatório Cucumber original refere-se ao repositório completo, não a uma unidade isolada mínima. A sexta etapa resolve esse problema criando um **snapshot por cenário**, isto é, uma cópia do repositório contendo apenas o `.feature` alvo, os step definitions e o código associado preservados no snapshot. O propósito dessa etapa é garantir que o dataset final seja composto por **casos que não apenas passaram no repositório original, mas que permanecem válidos quando isolados como unidade executável independente**.

### 6.2 Mecânica de criação do snapshot

Para cada entrada:

1. o repositório é copiado para um cache local (`original/`)
2. um diretório de snapshot é criado em `snapshots/<repo>/<slug>/`
3. diretórios indesejados como `node_modules` são removidos
4. `.git` é removido, exceto para uma pequena allowlist de repositórios especiais
5. todos os arquivos `.feature` do snapshot são apagados
6. apenas o arquivo `.feature` do cenário-alvo é reescrito com o conteúdo isolado
7. os caminhos dos step definitions e dos arquivos de sistema são atualizados para caminhos absolutos dentro do snapshot

Quando o cenário depende de múltiplos arquivos de step definition, o pipeline pode consolidá-los em **um único arquivo sintético por snapshot**, preservando apenas os membros realmente necessários para o cenário isolado. Isso reduz interferência de passos não utilizados e simplifica a reexecução do caso fora do contexto completo do repositório.

Essa consolidação exige cuidados específicos por linguagem. Em Java e outras linguagens da JVM, por exemplo, a classe sintética resultante precisa reconciliar imports homônimos vindos de arquivos diferentes; por isso, o merge de step definitions resolve conflitos de nomes simples e desambigua referências quando necessário, evitando falhas de compilação artificiais introduzidas pelo próprio isolamento do snapshot.

O nome do snapshot é determinístico, gerado a partir do nome do cenário, do caminho do `.feature` e do conteúdo textual do cenário. Isso evita colisões e preserva reprodutibilidade.

### 6.3 Verificação por relatório local do snapshot

O dataset final usa `snapshot_report_mode=require`, isto é, o cenário só pode ser mantido se houver um relatório local do snapshot considerado confiável. Em termos de critério de inclusão, isso significa que cada entrada do GWT Verified precisa satisfazer duas condições cumulativas: **(i)** ser um caso aprovado no fluxo de extração e **(ii)** continuar aprovado quando revalidado no snapshot isolado. O status do snapshot é aceito como fonte de verdade apenas quando:

1. o relatório está no mesmo caminho relativo usado na execução original
2. o relatório é mais recente que o `.feature` isolado do snapshot
3. o relatório descreve exatamente o número de cenários presentes naquele `.feature` isolado
4. o cenário do relatório coincide com o cenário esperado

Essa validação é particularmente forte, porque evita aceitar como “verificado” um cenário cujo status dependa do contexto de outros cenários ou de um relatório desatualizado. Assim, o dataset final se afasta de uma noção apenas documental de “cenário existente” e se aproxima de uma noção experimental mais rigorosa de **caso executável aprovado em isolamento**.

### 6.4 Exclusões manuais documentadas

Além da verificação automática, o pipeline aplica `config/excluded_snapshot_cases.json`, que documenta **5 exclusões manuais** de snapshots conhecidos como inválidos, instáveis ou semanticamente inadequados para compor o subconjunto de aprovados. Essas exclusões atingem:

- 1 cenário de `SuffolkLITLab/ALKiln`
- 2 cenários de `AgileVentures/WebsiteOne`
- 1 cenário de `briandunn/flatware`
- 1 cenário de `TheKiddos/faith`

Do ponto de vista quantitativo, a diferença entre os **736 cenários aprovados antes da etapa de verificação final** e as **731 instâncias finais** coincide exatamente com essas 5 exclusões documentadas. Portanto, a redução final observada nos artefatos do repositório é consistente com a combinação de aprovação por snapshot e curadoria manual residual.

### 6.5 Resultado final

O dataset **GWT Verified** contém **731 snapshots verificados de casos executáveis aprovados**, distribuídos da seguinte forma:

| Linguagem | Repositórios | Snapshots | Participação |
|---|---:|---:|---:|
| Ruby | 8 | 369 | 50,48% |
| Node.js | 5 | 188 | 25,72% |
| Java | 14 | 174 | 23,80% |
| **Total** | **27** | **731** | **100%** |

Essa distribuição confirma o valor final reportado no pipeline:

- **731 snapshots**
- **188 Node.js**
- **174 Java**
- **369 Ruby**

Além disso, o dataset final contém:

| Métrica adicional | Valor |
|---|---:|
| Repositórios únicos | 27 |
| Arquivos `.feature` únicos no dataset final | 219 |
| Média de step definition files por snapshot | 1,56 |
| Mediana de step definition files por snapshot | 1 |
| Média de system code files por snapshot | 5,67 |
| Mediana de system code files por snapshot | 6 |
| Média de linhas do fragmento `.feature` por snapshot | 21,68 |
| Mediana de linhas do fragmento `.feature` por snapshot | 19 |

### 6.6 Estrutura da instância final

Cada linha do JSONL final preserva os artefatos necessários para análise e reprodução do cenário:

- identificador do repositório no cache local
- caminho do repositório
- linguagem
- caminho do arquivo `.feature` isolado
- conteúdo textual do cenário
- nome do cenário
- step definitions files
- system code files
- comandos de execução
- caminho do snapshot

Com isso, o **GWT Verified** não é apenas um catálogo de cenários aprovados, mas um dataset orientado a reexecução, rastreabilidade e grounded analysis, cujo foco é representar **casos de teste BDD que efetivamente passam**.

## Síntese metodológica

Em síntese, o pipeline implementado neste repositório transforma um corpus inicial de **2.289 entradas `.feature` em 756 repositórios** em um dataset final de **731 snapshots verificados em 27 repositórios**. O resultado central desse processo é um dataset de **casos de teste BDD executáveis e aprovados**, e não apenas uma coleção de cenários extraídos de repositórios públicos. O processo combina:

- mineração de métricas e sinais de maturidade
- filtragem conservadora de projetos
- containerização manual e formalização dos comandos de execução
- execução real e consolidação de relatórios Cucumber
- extração semântica de cenários, step definitions e código do sistema
- verificação final por snapshot isolado

Esse desenho metodológico busca equilibrar **escala**, **executabilidade**, **rastreabilidade** e **controle de ruído**, evitando que o dataset final seja apenas uma coleção de arquivos Gherkin desacoplados de sua implementação real. Em particular, ele privilegia um subconjunto menor, porém mais confiável, no qual cada instância corresponde a um **caso efetivamente executável e aprovado**.

## Referências

1. North, D. (2006). *Introducing BDD*. Dan North & Associates. Disponível em: <https://dannorth.net/blog/introducing-bdd>
2. Solís, C., & Wang, X. (2011). *A Study of the Characteristics of Behaviour Driven Development*. 37th EUROMICRO Conference on Software Engineering and Advanced Applications, 383-387. DOI: <https://doi.org/10.1109/SEAA.2011.76>
3. Binamungu, L. P., & Maro, S. (2023). *Behaviour driven development: A systematic mapping study*. Journal of Systems and Software, 203, 111749. DOI: <https://doi.org/10.1016/j.jss.2023.111749>
4. Munaiah, N., Kroh, S., Cabrey, C., & Nagappan, M. (2017). *Curating GitHub for engineered software projects*. Empirical Software Engineering, 22(6), 3219-3253. DOI: <https://doi.org/10.1007/s10664-017-9512-6>
5. Kalliamvakou, E., Gousios, G., Blincoe, K., Singer, L., German, D. M., & Damian, D. (2014). *The Promises and Perils of Mining GitHub*. Proceedings of the 11th Working Conference on Mining Software Repositories. DOI: <https://doi.org/10.1145/2597073.2597074>
6. Hilton, M., Tunnell, T., Huang, K., Marinov, D., & Dig, D. (2016). *Usage, Costs, and Benefits of Continuous Integration in Open-Source Projects*. Proceedings of the 31st IEEE/ACM International Conference on Automated Software Engineering. DOI: <https://doi.org/10.1145/2970276.2970358>
7. Vasilescu, B., Yu, Y., Wang, H., Devanbu, P., & Filkov, V. (2015). *Quality and productivity outcomes relating to continuous integration in GitHub*. Proceedings of the 2015 10th Joint Meeting on Foundations of Software Engineering, 805-816. DOI: <https://doi.org/10.1145/2786805.2786850>
8. Borges, H. S., & Valente, M. T. (2018). *What’s in a GitHub Star? Understanding Repository Starring Practices in a Social Coding Platform*. Journal of Systems and Software, 146, 112-129. DOI: <https://doi.org/10.1016/j.jss.2018.09.016>
9. Boettiger, C. (2015). *An introduction to Docker for reproducible research, with examples from the R environment*. ACM SIGOPS Operating Systems Review, 49(1), 71-79. DOI: <https://doi.org/10.1145/2723872.2723882>

@misc{north2006bdd,
  author    = {North, Dan},
  title     = {Introducing {BDD}},
  year      = {2006},
  publisher = {Dan North \& Associates},
  url       = {https://dannorth.net/blog/introducing-bdd}
}

@inproceedings{solis2011bdd,
  author    = {Sol{\'i}s, Carlos and Wang, Xiaofeng},
  title     = {A Study of the Characteristics of Behaviour Driven Development},
  booktitle = {37th EUROMICRO Conference on Software Engineering and Advanced Applications},
  year      = {2011},
  pages     = {383--387},
  doi       = {10.1109/SEAA.2011.76}
}

@article{binamungu2023bdd,
  author    = {Binamungu, Leonard Peter and Maro, Shem},
  title     = {Behaviour driven development: A systematic mapping study},
  journal   = {Journal of Systems and Software},
  volume    = {203},
  pages     = {111749},
  year      = {2023},
  doi       = {10.1016/j.jss.2023.111749}
}

@article{munaiah2017curating,
  author    = {Munaiah, Nuthan and Kroh, Steven and Cabrey, Craig and Nagappan, Meiyappan},
  title     = {Curating {GitHub} for engineered software projects},
  journal   = {Empirical Software Engineering},
  volume    = {22},
  number    = {6},
  pages     = {3219--3253},
  year      = {2017},
  doi       = {10.1007/s10664-017-9512-6}
}

@inproceedings{kalliamvakou2014promises,
  author    = {Kalliamvakou, Eirini and Gousios, Georgios and Blincoe, Kelly and Singer, Leif and German, Daniel M. and Damian, Daniela},
  title     = {The Promises and Perils of Mining {GitHub}},
  booktitle = {Proceedings of the 11th Working Conference on Mining Software Repositories},
  year      = {2014},
  doi       = {10.1145/2597073.2597074}
}

@inproceedings{hilton2016ci,
  author    = {Hilton, Michael and Tunnell, Timothy and Huang, Kai and Marinov, Darko and Dig, Danny},
  title     = {Usage, Costs, and Benefits of Continuous Integration in Open-Source Projects},
  booktitle = {Proceedings of the 31st IEEE/ACM International Conference on Automated Software Engineering},
  year      = {2016},
  doi       = {10.1145/2970276.2970358}
}

@inproceedings{vasilescu2015quality,
  author    = {Vasilescu, Bogdan and Yu, Yue and Wang, Huaimin and Devanbu, Premkumar and Filkov, Vladimir},
  title     = {Quality and productivity outcomes relating to continuous integration in {GitHub}},
  booktitle = {Proceedings of the 2015 10th Joint Meeting on Foundations of Software Engineering},
  pages     = {805--816},
  year      = {2015},
  doi       = {10.1145/2786805.2786850}
}

@article{borges2018github,
  author    = {Borges, Hudson S. and Valente, Marco Tulio},
  title     = {What's in a {GitHub} Star? {Understanding} Repository Starring Practices in a Social Coding Platform},
  journal   = {Journal of Systems and Software},
  volume    = {146},
  pages     = {112--129},
  year      = {2018},
  doi       = {10.1016/j.jss.2018.09.016}
}

@article{boettiger2015docker,
  author    = {Boettiger, Carl},
  title     = {An introduction to {Docker} for reproducible research, with examples from the {R} environment},
  journal   = {ACM SIGOPS Operating Systems Review},
  volume    = {49},
  number    = {1},
  pages     = {71--79},
  year      = {2015},
  doi       = {10.1145/2723872.2723882}
}