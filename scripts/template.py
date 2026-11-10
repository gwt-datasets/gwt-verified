import csv
import json
import sys
from pathlib import Path


def build_entry(csv_row: dict, json_map: dict) -> dict:
    repo = csv_row.get("repository", "").strip()

    # Base from JSON dataset (lookup by repository key)
    json_entry = json_map.get(repo, {})

    return {
        "repository": repo,
        "language": csv_row.get("language", "").strip(),
        "normalized_repo_path": json_entry.get("normalized_repo_path", ""),
        "commands": [],
        "what_was_done": "",
        "execution_summary": {
            "scenarios": {
                "total": 0,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
                "pending": 0,
                "undefined": 0,
            },
            "steps": {
                "total": 0,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
                "pending": 0,
                "undefined": 0,
            },
            "execution_time": {"total": ""},
            "status": "SUCCESS",
        },
        "valid": False,
    }


def generate(csv_path: str, json_path: str, output_path: str) -> None:
    # Load JSON dataset indexed by repository name
    with open(json_path, encoding="utf-8") as f:
        json_data: list = json.load(f)
    json_map = {entry["repository"]: entry for entry in json_data}

    # Load CSV and generate one template entry per row
    templates = []
    with open(csv_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            templates.append(build_entry(row, json_map))

    # Write output
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(templates, f, indent=2, ensure_ascii=False)

    print(f"✅ {len(templates)} entries written to {output_path}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: python generate_templates.py <dataset.csv> <dataset.json> <output.json>")
        sys.exit(1)

    generate(sys.argv[1], sys.argv[2], sys.argv[3])