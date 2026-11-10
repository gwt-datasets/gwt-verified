# GWT-Verified

This repository provides the scripts to **generate and reproduce GWT-Verified**, a dataset of independent, containerized, and executable Behavior-Driven Development (BDD) snapshots extracted from real-world open-source projects. The current dataset contains **713 snapshots from 27 projects** in Ruby, Node.js/TypeScript, and Java.

The final output is **`output/GWT-Verified.jsonl`**, accompanied by snapshot directories containing the project environment and an isolated Cucumber scenario or Scenario Outline example. Each dataset record includes its execution commands.

This README explains the required inputs, setup, and six construction stages. Project containerization and the preparation of execution evidence include manual work, identified below.

<p align="center">
  <img width="100%" alt="GWT-Verified dataset construction and validation pipeline" src="https://github.com/user-attachments/assets/56854dfc-9999-4e36-8688-5c8052b9b163" />
</p>

*Figure 1. The six-stage pipeline used to construct and validate GWT-Verified.*

## 1. Set up the environment

Requirements:

- Python **3.10+** and the dependencies in `requirements.txt`.
- GNU Make and Git.
- Docker, access to its daemon, and the Compose command required by each curated project.
- A GitHub token for metrics collection.
- Local source-project checkouts and enough disk space for repository copies and per-scenario snapshots.

Run all commands from this repository's root in a Unix-like environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
mkdir -p data output logs reports/filter reports/config reports/manual-analysis
```

Edit `.env`:

```dotenv
GITHUB_TOKEN=your_github_token_here
REPOS_BASE_PATH=/absolute/path/to/project/checkouts
```

Choose a separate directory for repository copies and snapshots:

```bash
export GWT_REPOS_CACHE=/absolute/path/to/gwt-repositories
```

Replace the example paths with your own. The scripts read project locations from `normalized_repo_path` in the input manifests; setting `REPOS_BASE_PATH` alone does not rewrite those paths.

## 2. Prepare the input artifacts

| Artifact | How it is obtained | Used in |
|---|---|---|
| `data/GivenWhenThen.json` | Supply the original GWT feature-file corpus. | Stages 1 and 3 |
| `data/projects-dataset.json` | Supply the repository discovery metadata. | Stage 1 |
| Local project checkouts | Obtain the source revisions used for the dataset and update the manifest paths. | Stages 1–6 |
| `output/commands.json` | Curate from the template generated in Stage 3. | Stages 4–6 |
| `output/reports.json` | List the Cucumber JSON reports collected in Stage 4. | Stages 5–6 |
| `reports/config/excluded_snapshot_cases.json` | Supply the curated manual exclusion rules. | Stages 5–6 |
| `reports/manual-analysis/<repository>/results.json` | Record the snapshot validation outcomes in Stage 6. | Final filtering |

**The working directories `data/`, `output/`, `reports/`, and `logs/` are ignored by Git.** A clone of this pipeline does not include their contents, curated project environments, or snapshot directories. Supply the original artifacts to reproduce the reported dataset, or build your own using the steps below.

`GivenWhenThen.json` must be a JSON array with at least these fields per feature-file entry:

```json
[
  {
    "repository": "owner/project",
    "language": "ruby",
    "normalized_repo_path": "/absolute/path/to/project",
    "feature_file": "features/example.feature"
  }
]
```

`projects-dataset.json` contains discovery metadata under `metadata` and repositories grouped by language under `repositories`. The actual project list analyzed by this pipeline comes from `GivenWhenThen.json`.

To reproduce the published counts, use the same source revisions, container configurations, manifests, reports, and exclusion rules. New checkouts or regenerated reports can change the resulting dataset.

## 3. Generate the dataset

Run the following six stages in order. Makefile targets are independent entry points: they do not automatically run preceding stages or perform the manual work between them.

### Stage 1 — Metrics Analysis

```bash
make analysis_metrics
make generate_reports
```

**Inputs:** the two datasets in `data/`, local project checkouts, and the GitHub token.

**Outputs:** `output/analysis-of-metrics.json` and analysis reports under `reports/`, including `summary_report.csv`, `metrics_report.xlsx`, `cicd_report.csv`, `features_report.csv`, and `statistics_report.txt`.

The scripts collect GitHub activity and popularity metrics, detect CI/CD configuration, count feature and source files, and measure repository size. The summary CSV feeds the next stage. To limit a trial run or skip GitHub queries, adjust the `limit` and `skip_github` arguments to `run_analysis()` in `analysis-of-metrics/main.py`.

### Stage 2 — Projects Selection

```bash
make projects_filter
```

**Input:** `reports/summary_report.csv`.

**Outputs:**

- `reports/filter/dataset_1.csv`: repository-name filtering plus CI/CD presence. This is the main selection used for containerization: **40 projects** in the current artifacts.
- `reports/filter/dataset_2.csv`: the same criteria plus **stars > 10**, **contributors > 2**, and **commits > 100**. This stricter analysis subset contains **11 projects**.

The name patterns and thresholds are defined in `scripts/projects_filter.py`. The main construction workflow continues with `dataset_1.csv`.

### Stage 3 — Projects Containerization

```bash
make template
```

**Inputs:** `reports/filter/dataset_1.csv` and `data/GivenWhenThen.json`.

**Output:** `output/template_commands.json`, with empty command lists and `valid: false`.

**Manual step:** inspect each selected project, prepare or adapt its Docker/Compose environment, and configure Cucumber to write JSON reports. Save the curated entries as a JSON array in `output/commands.json`. Record the ordered execution commands, explain adaptations in `what_was_done`, preserve the template's `execution_summary`, and set `valid: true` for projects retained for execution.

The essential fields of an illustrative curated entry are shown below. Replace the paths, service names, and commands with those of the actual project:

```json
{
  "repository": "owner/project",
  "language": "ruby",
  "normalized_repo_path": "/absolute/path/to/project",
  "commands": [
    "docker compose build",
    "docker compose run --rm cucumber"
  ],
  "what_was_done": "Configured the container environment and Cucumber JSON output.",
  "valid": true
}
```

The template generator does not create Dockerfiles or discover test commands. Container configurations belong to the curated source projects.

### Stage 4 — Projects Execution

Execute the commands for projects marked valid:

```bash
python3 -B scripts/run_projects_tests.py output/commands.json \
  --output output/resultados_teste.json \
  --execution-only \
  --log logs/results.txt \
  --no-prune
```

**Outputs:** per-project execution results, logs, and the Cucumber reports produced by the projects themselves.

The Makefile shortcut is `make run_projects_tests`. **It enables the runner's default global Docker cleanup:** stopping running containers, removing all containers, and running `docker system prune -a --volumes -f`. The explicit command above disables that cleanup with `--no-prune`.

Use `--filter-repo owner/project` to select a repository by substring and `--timeout 10800` to set the per-command timeout in seconds. Optional performance analysis is available by omitting `--execution-only` and adding `--runs 3 --cv-threshold 0.5 --csv output/performance_analysis.csv`.

**Manual step:** consolidate usable report locations into `output/reports.json`. This manifest is separate from `resultados_teste.json` and is not generated by the runner. Report paths are relative to each project root:

```json
[
  {
    "repository": "owner/project",
    "language": "ruby",
    "normalized_repo_path": "/absolute/path/to/project",
    "reports_path": ["reports/cucumber.json"]
  }
]
```

Use matching `repository` identifiers in both manifests. Reports must use the Cucumber JSON feature/element structure expected by the parser.

### Stage 5 — Scenario Extraction

Ensure `reports/config/excluded_snapshot_cases.json` contains the curated exclusion rules. It is a JSON array whose rules require `repository` and `scenario_name`, with optional `feature_file` and `snapshot_slug` selectors. A `reason` can explain an exclusion. For a new corpus with no manual exclusions, use an empty array; reproducing the existing dataset requires its original rules.

```bash
python3 -B scripts/generate_dataset_verified.py \
  --reports output/reports.json \
  --commands output/commands.json \
  --filter passed \
  --exclude-file reports/config/excluded_snapshot_cases.json \
  --snapshot-report-mode prefer \
  --repos-cache-dir "$GWT_REPOS_CACHE" \
  --output output/GivenWhenThenVerified.jsonl
```

**Outputs:** the intermediate JSONL and snapshot directories under `$GWT_REPOS_CACHE/snapshots/`.

The generator extracts passed scenarios, isolates individual Scenario Outline examples, preserves Background context, resolves step definitions and related system code, and deduplicates equivalent entries. It also constructs the snapshots used in Stage 6.

The Makefile shortcut is `make dataset`. **Its recipe currently has a machine-specific cache path.** Update `--repos-cache-dir` in the Makefile before using it, or use the explicit command above.

### Stage 6 — Snapshot Construction and Validation

The generator caches each curated project under `original/<repository>/` and creates an independent copy under `snapshots/<repository>/<scenario-slug>/`. Each snapshot retains the project environment, contains the isolated feature case, and includes a prepared step-definition file where supported.

**Snapshot generation does not execute the tests.** Execute each snapshot's `commands` from its `snapshot_path`, retaining the resulting Cucumber JSON reports at the same relative locations listed in `output/reports.json`.

To run all candidate snapshots through the existing runner, first convert the intermediate JSONL into a command manifest:

```bash
python3 - <<'PY'
import json
from pathlib import Path

jobs = []
with Path("output/GivenWhenThenVerified.jsonl").open(encoding="utf-8") as stream:
    for line in stream:
        if not line.strip():
            continue
        entry = json.loads(line)
        snapshot = Path(entry["snapshot_path"])
        jobs.append({
            "repository": f"{entry['repository']}/{snapshot.name}",
            "language": entry["language"],
            "normalized_repo_path": str(snapshot),
            "commands": entry["commands"],
            "valid": True,
        })

Path("output/snapshot_commands.json").write_text(
    json.dumps(jobs, indent=2), encoding="utf-8"
)
PY

python3 -B scripts/run_projects_tests.py output/snapshot_commands.json \
  --output output/snapshot_execution_results.json \
  --execution-only \
  --log logs/snapshot_results.txt \
  --no-prune
```

Review the execution results and Cucumber reports. Then regenerate the intermediate dataset with **strict snapshot-report checking**:

```bash
python3 -B scripts/generate_dataset_verified.py \
  --reports output/reports.json \
  --commands output/commands.json \
  --filter passed \
  --exclude-file reports/config/excluded_snapshot_cases.json \
  --snapshot-report-mode require \
  --repos-cache-dir "$GWT_REPOS_CACHE" \
  --output output/GivenWhenThenVerified.jsonl
```

The Makefile equivalent is `make dataset_verified`, after adjusting its cache path. Both dataset targets overwrite the intermediate JSONL.

| Report mode | Inclusion behavior |
|---|---|
| `prefer` | Uses a suitable snapshot-local report when available; otherwise falls back to the original project report. Used for initial construction. |
| `require` | Requires suitable snapshot-local execution evidence. Combined with `--filter passed`, both the original case and the isolated snapshot must pass. |
| `off` | Uses only the original project report. |

A suitable snapshot report must match the target feature, be at least as recent as the isolated feature file, and satisfy the generator's scenario-count and scenario-matching checks. Missing or unsuitable reports cause entries to be skipped in `require` mode.

**Manual step:** record validation outcomes in `reports/manual-analysis/<repository>/results.json`, using each snapshot directory's final name as its identifier:

```json
{
  "repository": "owner_project",
  "total": 2,
  "success": ["passing_scenario_01234567"],
  "failed": ["failing_scenario_89abcdef"]
}
```

Apply those failure records to produce the final dataset:

```bash
make validation
```

**Final outputs:**

- `output/GWT-Verified.jsonl` — the final snapshot dataset.
- `reports/failed_snapshot_ids.json` — consolidated failed identifiers.
- `$GWT_REPOS_CACHE/snapshots/` — the executable snapshot directories; the filter does not delete excluded directories.

`snapshots_validation.py` applies the recorded `failed` lists. It does not execute containers or require entries to appear in a `success` list. Prepare complete execution evidence and validation records before using this final filter. In the supplied artifacts, it removes **18 records from 731 candidates**, producing **713 final snapshots**.

## 4. Check the generated dataset

```bash
python3 - <<'PY'
import json
from collections import Counter
from pathlib import Path

with Path("output/GWT-Verified.jsonl").open(encoding="utf-8") as stream:
    entries = [json.loads(line) for line in stream if line.strip()]

print("Snapshots:", len(entries))
print("Projects:", len({entry["repository"] for entry in entries}))
print("Languages:", dict(Counter(entry["language"] for entry in entries)))
PY
```

For the current dataset, the expected totals are **713 snapshots**, **27 projects**, and **368 Ruby / 177 Node.js / 168 Java** snapshots. These totals check the artifact size; execution evidence comes from Stage 6.

If the intermediate dataset and validation records are already available, `make validation` can reproduce the final JSONL without rerunning Stages 1–5.

## Repository structure

```text
gwt-verified/
├── analysis-of-metrics/
│   ├── main.py                         # Stage 1: analysis orchestration
│   └── core/
│       ├── dataset_loader.py
│       ├── github_analyzer.py
│       ├── cicd_detector.py
│       └── local_analyzer.py
├── scripts/
│   ├── generate_reports.py             # Stage 1: analysis reports
│   ├── projects_filter.py              # Stage 2: project selection
│   ├── template.py                     # Stage 3: command template
│   ├── run_projects_tests.py           # Project and snapshot execution
│   ├── generate_dataset_verified.py    # Stages 5–6: extraction and snapshots
│   └── snapshots_validation.py         # Stage 6: final filtering
├── tests/
│   └── test_generate_dataset_verified.py
├── data/                               # Supplied inputs; ignored by Git
│   ├── GivenWhenThen.json
│   └── projects-dataset.json
├── output/                             # Manifests and generated datasets
│   ├── analysis-of-metrics.json
│   ├── template_commands.json
│   ├── commands.json
│   ├── reports.json
│   ├── GivenWhenThenVerified.jsonl
│   └── GWT-Verified.jsonl
├── reports/                            # Analysis and validation artifacts
│   ├── summary_report.csv
│   ├── filter/
│   │   ├── dataset_1.csv
│   │   └── dataset_2.csv
│   ├── config/excluded_snapshot_cases.json
│   ├── manual-analysis/<repository>/results.json
│   └── failed_snapshot_ids.json
├── logs/
├── .env.example
├── Makefile
├── requirements.txt
├── LICENSE
└── README.md
```

The tree includes supplied and generated files. Snapshot storage is separate:

```text
<repos-cache-dir>/
├── original/<repository>/
└── snapshots/<repository>/<scenario-slug>/
```

## Reading and reusing snapshots

Each JSONL record contains the following fields:

| Fields | Contents |
|---|---|
| `repository`, `language` | Local repository/cache identifier and project language. |
| `repo_path`, `snapshot_path` | Cached source-project location and executable snapshot directory. |
| `feature_file`, `feature_content`, `scenario_name` | Relative feature path, isolated Gherkin content, and scenario name. |
| `step_definitions_files`, `step_definition_matches` | Source definitions and per-step mappings. |
| `system_code_files` | Related system-code files and contents. |
| `snapshot_step_definition_file` | Prepared snapshot step-definition file, or `null` when unavailable. |
| `commands` | Ordered shell commands to execute from `snapshot_path`. |

Keep the JSONL, snapshot directories, execution reports, and validation results together. The serialized records do not include a `status` field; status is used internally during filtering. When relocating artifacts, update `repo_path`, `snapshot_path`, and nested `abs_path` values while preserving relative file layouts. Also check any absolute paths embedded in project commands or container configurations.

## Troubleshooting

| Symptom | Check |
|---|---|
| Missing input file or project directory | Supply the required artifacts and correct `normalized_repo_path` in each manifest. |
| Project is skipped | Check `valid`, matching repository identifiers, and report availability in both manifests. |
| `make dataset` uses another machine's path | Update its cache argument or use the explicit Python command with `GWT_REPOS_CACHE`. |
| Strict extraction produces few or no entries | Execute the snapshots first and inspect report locations, timestamps, feature matching, and scenario counts. |
| Final filtering removes no failed cases | Check the `failed` arrays in `reports/manual-analysis/*/results.json` and their snapshot identifiers. Missing failure records do not prove success. |
| Results differ from 713 snapshots | Compare source revisions, manifests, container environments, reports, exclusions, and validation records with the original construction artifacts. |

## Pipeline tests

```bash
python3 -B -m unittest discover -s tests -p 'test_*.py'
```

These regression tests cover the dataset generator, including scenario isolation, outlines, path resolution, deduplication, snapshot reports, exclusions, and step definitions. They do not replace container execution and dataset validation.

## References

1. North, D. (2006). [Introducing BDD](https://dannorth.net/blog/introducing-bdd/). Dan North & Associates. Foundational practitioner article.
2. Solís, C., & Wang, X. (2011). [A Study of the Characteristics of Behaviour Driven Development](https://doi.org/10.1109/SEAA.2011.76). *37th EUROMICRO Conference on Software Engineering and Advanced Applications (SEAA)*, 383–387.
3. Binamungu, L. P., & Maro, S. (2023). [Behaviour driven development: A systematic mapping study](https://doi.org/10.1016/j.jss.2023.111749). *Journal of Systems and Software*, 203, 111749.
4. Munaiah, N., Kroh, S., Cabrey, C., & Nagappan, M. (2017). [Curating GitHub for engineered software projects](https://doi.org/10.1007/s10664-017-9512-6). *Empirical Software Engineering*, 22(6), 3219–3253.
5. Kalliamvakou, E., Gousios, G., Blincoe, K., Singer, L., German, D. M., & Damian, D. (2014). [The Promises and Perils of Mining GitHub](https://doi.org/10.1145/2597073.2597074). *11th Working Conference on Mining Software Repositories (MSR)*, 92–101.
6. Hilton, M., Tunnell, T., Huang, K., Marinov, D., & Dig, D. (2016). [Usage, Costs, and Benefits of Continuous Integration in Open-Source Projects](https://doi.org/10.1145/2970276.2970358). *31st IEEE/ACM International Conference on Automated Software Engineering (ASE)*, 426–437.
7. Vasilescu, B., Yu, Y., Wang, H., Devanbu, P., & Filkov, V. (2015). [Quality and productivity outcomes relating to continuous integration in GitHub](https://doi.org/10.1145/2786805.2786850). *10th Joint Meeting on Foundations of Software Engineering (ESEC/FSE)*, 805–816.
8. Borges, H., & Valente, M. T. (2018). [What's in a GitHub Star? Understanding Repository Starring Practices in a Social Coding Platform](https://doi.org/10.1016/j.jss.2018.09.016). *Journal of Systems and Software*, 146, 112–129.
9. Boettiger, C. (2015). [An introduction to Docker for reproducible research](https://doi.org/10.1145/2723872.2723882). *ACM SIGOPS Operating Systems Review*, 49(1), 71–79.

## License

The pipeline code is distributed under the MIT License; see `LICENSE`. Materials copied from upstream projects retain their respective licenses.
