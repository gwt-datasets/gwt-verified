import argparse
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Consolida todos os snapshot ids em failed dentro de repos/*/results.json "
            "e filtra um dataset JSONL usando o nome final de snapshot_path."
        )
    )
    parser.add_argument(
        "--repos-dir",
        type=Path,
        default=Path("reports/manual-analysis"),
        help="Diretorio com subpastas de repositorios contendo results.json.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/GivenWhenThenVerified.jsonl"),
        help="Dataset de entrada em JSONL.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/GWT-Verified.jsonl"),
        help="Caminho do dataset filtrado de saida.",
    )
    parser.add_argument(
        "--failed-output",
        type=Path,
        default=Path("reports/failed_snapshot_ids.json"),
        help="Caminho para salvar a lista consolidada de snapshot ids com erro.",
    )
    return parser.parse_args()


def collect_failed_snapshot_ids(repos_dir: Path) -> tuple[set[str], dict[str, int]]:
    failed_ids: set[str] = set()
    per_repo_counts: dict[str, int] = {}

    for results_path in sorted(repos_dir.glob("*/results.json")):
        with results_path.open(encoding="utf-8") as file:
            data = json.load(file)

        repo_name = results_path.parent.name
        repo_failed_ids = data.get("failed", [])
        if not isinstance(repo_failed_ids, list):
            raise ValueError(f"'failed' invalido em {results_path}")

        repo_failed_ids = [snapshot_id for snapshot_id in repo_failed_ids if snapshot_id]
        per_repo_counts[repo_name] = len(repo_failed_ids)
        failed_ids.update(repo_failed_ids)

    return failed_ids, per_repo_counts


def snapshot_id_from_record(record: dict) -> str | None:
    snapshot_path = record.get("snapshot_path")
    if not isinstance(snapshot_path, str) or not snapshot_path.strip():
        return None
    return Path(snapshot_path.rstrip("/")).name


def filter_dataset(
    input_path: Path,
    output_path: Path,
    failed_ids: set[str],
) -> tuple[int, int]:
    total_records = 0
    removed_records = 0

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with input_path.open(encoding="utf-8") as input_file, output_path.open(
        "w", encoding="utf-8"
    ) as output_file:
        for raw_line in input_file:
            if not raw_line.strip():
                continue

            total_records += 1
            record = json.loads(raw_line)
            snapshot_id = snapshot_id_from_record(record)

            if snapshot_id in failed_ids:
                removed_records += 1
                continue

            output_file.write(json.dumps(record, ensure_ascii=False))
            output_file.write("\n")

    return total_records, removed_records


def write_failed_ids(output_path: Path, failed_ids: set[str]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(sorted(failed_ids), file, ensure_ascii=False, indent=2)
        file.write("\n")


def main() -> None:
    args = parse_args()

    failed_ids, per_repo_counts = collect_failed_snapshot_ids(args.repos_dir)
    total_records, removed_records = filter_dataset(
        input_path=args.input,
        output_path=args.output,
        failed_ids=failed_ids,
    )
    write_failed_ids(args.failed_output, failed_ids)

    repos_with_failures = sum(1 for count in per_repo_counts.values() if count > 0)
    print(f"Repositorios processados: {len(per_repo_counts)}")
    print(f"Repositorios com falhas: {repos_with_failures}")
    print(f"Snapshot ids com erro: {len(failed_ids)}")
    print(f"Registros lidos do dataset: {total_records}")
    print(f"Registros removidos: {removed_records}")
    print(f"Registros mantidos: {total_records - removed_records}")
    print(f"Lista de falhas salva em: {args.failed_output}")
    print(f"Dataset filtrado salvo em: {args.output}")


if __name__ == "__main__":
    main()
