.PHONY: analysis_metrics generate_reports projects_filter template tests dataset dataset_verified validation

# 1) analysis of metrics
analysis_metrics:
	python3 -B analysis-of-metrics/main.py

generate_reports:
	python3 -B scripts/generate_reports.py output/analysis-of-metrics.json data/GivenWhenThen.json

# 2) projects filter
projects_filter:
	python3 -B scripts/projects_filter.py

# 3) Template do help projects Containerization
template:
	python3 -B scripts/template.py ./reports/filter/dataset_1.csv ./data/GivenWhenThen.json ./output/template_commands.json

# 4) Run projects
run_projects_tests:
	mkdir -p ./logs ./output
	python -B scripts/run_projects_tests.py ./output/commands.json -o ./output/resultados_teste.json --execution-only --log ./logs/results.txt

# 5) Scenario Extraction & Create Snapshots
dataset:
	python3 -B scripts/generate_dataset_verified.py --reports output/reports.json --commands output/commands.json --filter passed --exclude-file reports/config/excluded_snapshot_cases.json --snapshot-report-mode prefer --repos-cache-dir /home/luciano/Documentos/Github/gwt-llms-research/repositories --output output/GivenWhenThenVerified.jsonl

dataset_verified:
	python3 -B scripts/generate_dataset_verified.py --reports output/reports.json --commands output/commands.json --filter passed --exclude-file reports/config/excluded_snapshot_cases.json --snapshot-report-mode require --repos-cache-dir /home/luciano/Documentos/Github/gwt-llms-research/repositories --output output/GivenWhenThenVerified.jsonl

# 6) Snapshots Validation
validation:
	python3 -B scripts/snapshots_validation.py --input ./output/GivenWhenThenVerified.jsonl --repos-dir reports/manual-analysis --output ./output/GWT-Verified.jsonl