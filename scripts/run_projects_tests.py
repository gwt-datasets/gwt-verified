#!/usr/bin/env python3
"""
Executa testes Cucumber via Docker a partir de um dataset JSON.

Pode operar em dois modos:
  - execução simples: apenas roda os comandos e registra sucesso/falha
  - análise completa: também coleta métricas Cucumber e estatísticas de performance

Na análise completa, utiliza:
  - Tukey IQR Fencing (Tukey, 1977) para detecção de outliers
  - Coeficiente de Variação (CV) para estabilidade
  - Modified Z-Score (Iglewicz & Hoaglin, 1993) como método robusto alternativo
  - Classificação em: normal / lento_instavel / lento_estrutural
"""

import json
import subprocess
import re
import sys
import argparse
import statistics
import csv
from datetime import datetime
from pathlib import Path
import logging


# ─────────────────────────────────────────────
# Parsing do output Cucumber
# ─────────────────────────────────────────────

ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

CUCUMBER_SCENARIO_RE = re.compile(
    r"(?:(\d+)\s+)?scenarios?\s*\(([^)]+)\)", re.IGNORECASE
)
CUCUMBER_STEPS_RE = re.compile(
    r"(?:(\d+)\s+)?steps?\s*\(([^)]+)\)", re.IGNORECASE
)
CUKEDOCTOR_SCENARIO_RE = re.compile(
    r"✓\s+Scenarios:\s+(\d+)/(\d+)", re.IGNORECASE
)
CUKEDOCTOR_STEPS_RE = re.compile(
    r"✓\s+Steps:\s+(\d+)/(\d+)", re.IGNORECASE
)
CUCUMBER_TIME_RE = re.compile(
    r"(\d+m[\d.]+s)\s*(?:\(executing steps:\s*([\d.]+m[\d.]+s)\))?"
)
CUCUMBER_STATUS_ITEM_RE = re.compile(r"(\d+)\s+([\w]+)")

SUMMARY_BLOCK_RE = re.compile(
    r"CUCUMBER TEST SUMMARY|SUMMARY CONSOLIDADO GERAL|Resumo Cucumber",
    re.IGNORECASE,
)


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


def parse_status_breakdown(raw: str) -> dict:
    result = {}
    for m in CUCUMBER_STATUS_ITEM_RE.finditer(raw):
        count, status = int(m.group(1)), m.group(2)
        result[status] = count
    return result


def merge_metrics(base: dict, new: dict) -> dict:
    merged = dict(base)
    for k, v in new.items():
        merged[k] = merged.get(k, 0) + v
    return merged


def _strip_prefix(line: str) -> str:
    return re.sub(r"^[^\|]+\|\s*", "", line).strip()


def _collapse_multiline(lines: list) -> list:
    result = []
    i = 0
    while i < len(lines):
        clean = _strip_prefix(lines[i])

        if re.fullmatch(r"\d+", clean) and i + 1 < len(lines):
            nxt = _strip_prefix(lines[i + 1])
            if re.match(r"(scenarios?|steps?)\s*\(", nxt, re.IGNORECASE):
                lines[i + 1] = clean + " " + lines[i + 1]
                i += 1
                continue

        if re.search(r"(scenarios?|steps?)\s*\(", clean, re.IGNORECASE) and ")" not in clean:
            parts = [clean]
            i += 1
            while i < len(lines):
                nxt = _strip_prefix(lines[i])
                parts.append(nxt)
                i += 1
                if ")" in nxt:
                    break
            result.append(" ".join(parts))
            continue

        result.append(lines[i])
        i += 1
    return result


def parse_cucumber_output(output: str) -> dict:
    output = strip_ansi(output)

    metrics = {
        "scenarios": {},
        "steps": {},
        "duration": None,
        "executing_steps_duration": None,
        "raw_summary": [],
        "blocks_found": 0,
    }

    lines = output.splitlines()

    summary_start = None
    for i, line in enumerate(lines):
        if SUMMARY_BLOCK_RE.search(_strip_prefix(line)):
            summary_start = i

    if summary_start is not None:
        lines = lines[summary_start:]

    lines = _collapse_multiline(lines)

    for line in lines:
        clean = _strip_prefix(line)

        m = CUCUMBER_SCENARIO_RE.search(clean)
        if m:
            breakdown = parse_status_breakdown(m.group(2))
            if breakdown:
                count = int(m.group(1)) if m.group(1) else sum(breakdown.values())
                breakdown["total"] = count
                metrics["scenarios"] = merge_metrics(metrics["scenarios"], breakdown)
                metrics["raw_summary"].append(clean)
                metrics["blocks_found"] += 1
            continue

        m = CUKEDOCTOR_SCENARIO_RE.search(clean)
        if m:
            passed, total = int(m.group(1)), int(m.group(2))
            breakdown = {"passed": passed, "total": total}
            metrics["scenarios"] = merge_metrics(metrics["scenarios"], breakdown)
            metrics["raw_summary"].append(clean)
            metrics["blocks_found"] += 1
            continue

        m = CUCUMBER_STEPS_RE.search(clean)
        if m:
            breakdown = parse_status_breakdown(m.group(2))
            if breakdown:
                count = int(m.group(1)) if m.group(1) else sum(breakdown.values())
                breakdown["total"] = count
                metrics["steps"] = merge_metrics(metrics["steps"], breakdown)
                metrics["raw_summary"].append(clean)
            continue

        m = CUKEDOCTOR_STEPS_RE.search(clean)
        if m:
            passed, total = int(m.group(1)), int(m.group(2))
            breakdown = {"passed": passed, "total": total}
            metrics["steps"] = merge_metrics(metrics["steps"], breakdown)
            metrics["raw_summary"].append(clean)
            continue

        m = CUCUMBER_TIME_RE.search(clean)
        if m and re.match(r"^\d+m", clean):
            dur = m.group(1)
            exec_dur = m.group(2)
            if metrics["duration"] is None:
                metrics["duration"] = dur
                metrics["executing_steps_duration"] = exec_dur
            else:
                metrics["duration"] += f" + {dur}"
                if exec_dur:
                    edur = metrics["executing_steps_duration"] or ""
                    metrics["executing_steps_duration"] = f"{edur} + {exec_dur}"
            metrics["raw_summary"].append(clean)

    return metrics


# ─────────────────────────────────────────────
# Utilitário de tempo
# ─────────────────────────────────────────────

def elapsed_seconds(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds()


# ─────────────────────────────────────────────
# Execução de comandos
# ─────────────────────────────────────────────

def run_command(cmd: str, cwd: str, timeout: int = 600) -> dict:
    log.info(f"  ▶ {cmd}")
    stdout_lines = []
    stderr_lines = []

    try:
        proc = subprocess.Popen(
            cmd,
            shell=True,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        deadline = datetime.now().timestamp() + timeout
        for line in proc.stdout:
            stdout_lines.append(line)
            clean = strip_ansi(line).rstrip()
            log.debug(f"    {clean}")

            if datetime.now().timestamp() > deadline:
                proc.kill()
                stderr_lines.append("TIMEOUT")
                log.warning("  ⚠️  Timeout atingido, processo encerrado.")
                break

        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            log.warning("  ⚠️  Processo não encerrou após wait, forçando kill.")

        return {
            "returncode": proc.returncode,
            "stdout": "".join(stdout_lines),
            "stderr": "".join(stderr_lines),
        }
    except Exception as e:
        return {"returncode": -1, "stdout": "".join(stdout_lines), "stderr": str(e)}


def setup_logger(log_path: str) -> logging.Logger:
    logger = logging.getLogger("cucumber_runner")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(logging.DEBUG)
    sh.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


log: logging.Logger = None


def docker_prune():
    log.info("\n  🧹 Iniciando limpeza Docker completa...")

    running = subprocess.run("docker ps -q", shell=True, capture_output=True, text=True)
    container_ids = running.stdout.strip()
    if container_ids:
        log.info(f"  🛑 Parando containers ativos: {container_ids.replace(chr(10), ' ')}")
        subprocess.run("docker stop $(docker ps -q)", shell=True, capture_output=True, text=True)
    else:
        log.info("  ℹ️  Nenhum container ativo para parar.")

    all_containers = subprocess.run("docker ps -aq", shell=True, capture_output=True, text=True)
    if all_containers.stdout.strip():
        log.info("  🗑️  Removendo todos os containers...")
        subprocess.run("docker rm -f $(docker ps -aq)", shell=True, capture_output=True, text=True)

    log.info("  🧽 Executando docker system prune -a --volumes -f ...")
    result = subprocess.run(
        "docker system prune -a --volumes -f",
        shell=True, capture_output=True, text=True
    )
    if result.returncode != 0:
        log.warning(f"  ⚠️  Prune retornou erro: {result.stderr.strip()}")
    else:
        log.info("  ✅ Limpeza Docker concluída.")
        if result.stdout.strip():
            log.info(f"  📦 {result.stdout.strip()}")


# ─────────────────────────────────────────────
# Execução de uma run (única passagem)
# ─────────────────────────────────────────────

def run_once(
    entry: dict,
    run_index: int,
    timeout: int = 600,
    collect_cucumber_metrics: bool = True,
) -> dict:
    """
    Executa todos os comandos de um entry e retorna o resultado da run,
    incluindo o tempo total de execução em segundos (wall-clock time).
    """
    repo = entry.get("repository", "unknown")
    cwd = entry.get("normalized_repo_path", ".")
    commands = entry.get("commands", [])

    run_start = datetime.now()
    log.info(f"\n  ── Run #{run_index + 1} iniciada: {run_start.isoformat()} ──")

    combined_output = ""
    overall_returncode = 0
    commands_results = []

    for cmd in commands:
        cmd_result = run_command(cmd, cwd, timeout=timeout)
        combined_output += cmd_result["stdout"] + cmd_result["stderr"]
        commands_results.append({
            "command": cmd,
            "returncode": cmd_result["returncode"],
            "stdout": cmd_result["stdout"][-3000:],
            "stderr": cmd_result["stderr"][-3000:],
        })
        if cmd_result["returncode"] not in (0, 1):
            overall_returncode = cmd_result["returncode"]
        elif cmd_result["returncode"] == 1 and overall_returncode == 0:
            overall_returncode = 1

    run_end = datetime.now()
    wall_clock_s = elapsed_seconds(run_start, run_end)

    metrics = parse_cucumber_output(combined_output) if collect_cucumber_metrics else None
    metrics_found = bool(
        metrics and (
            metrics.get("scenarios")
            or metrics.get("steps")
            or metrics.get("duration")
        )
    )
    rc_ok = all(r["returncode"] in (0, 1) for r in commands_results)
    tests_passed = bool(commands_results) and all(
        r["returncode"] == 0 for r in commands_results
    )

    return {
        "run_index": run_index,
        "started_at": run_start.isoformat(),
        "finished_at": run_end.isoformat(),
        "wall_clock_seconds": round(wall_clock_s, 3),
        "returncode": overall_returncode,
        "execution_succeeded": metrics_found or rc_ok,
        "overall_success": tests_passed,
        "cucumber_metrics": metrics,
        "commands_results": commands_results,
    }


# ─────────────────────────────────────────────
# Análise estatística de performance
# ─────────────────────────────────────────────
#
# Fundamentos na literatura:
#
#   [1] Tukey, J.W. (1977). Exploratory Data Analysis.
#       Addison-Wesley. — IQR fencing: outlier = Q3 + 1.5 * IQR
#
#   [2] Iglewicz, B. & Hoaglin, D.C. (1993).
#       How to Detect and Handle Outliers. ASQC Press.
#       — Modified Z-Score: M_i = 0.6745 * (x_i - median) / MAD
#         Threshold recomendado: |M_i| > 3.5
#
#   [3] Jain, R. (1991). The Art of Computer Systems Performance Analysis.
#       Wiley. — Uso de mediana e CV para benchmarking robusto.
#
#   [4] Bezerra, F. et al. (2013). Rigorous Benchmarking in Reasonable Time.
#       ICPE 2013. — Repetições múltiplas e métricas robustas.
# ─────────────────────────────────────────────

def _quantile(sorted_data: list, q: float) -> float:
    """Interpolação linear de quantis (método 7 do R / numpy default)."""
    n = len(sorted_data)
    if n == 0:
        return float("nan")
    if n == 1:
        return float(sorted_data[0])
    idx = q * (n - 1)
    lo = int(idx)
    hi = lo + 1
    frac = idx - lo
    if hi >= n:
        return float(sorted_data[-1])
    return sorted_data[lo] * (1 - frac) + sorted_data[hi] * frac


def compute_performance_stats(times: list[float]) -> dict:
    """
    Computa estatísticas de performance para uma lista de tempos (segundos).

    Retorna:
        mean, median, std, cv, min, max,
        q1, q3, iqr,
        iqr_upper_fence   — Tukey [1]
        mad                — Desvio absoluto mediano
        modified_z_scores  — Modified Z-Score para cada observação [2]
        is_outlier_iqr     — bool: mediana > iqr_upper_fence
        is_outlier_mzscore — bool: algum |M_i| > 3.5
    """
    if not times:
        return {}

    n = len(times)
    sorted_t = sorted(times)

    mean   = statistics.mean(times)
    median = statistics.median(times)
    std    = statistics.stdev(times) if n > 1 else 0.0
    cv     = std / mean if mean > 0 else 0.0

    q1 = _quantile(sorted_t, 0.25)
    q3 = _quantile(sorted_t, 0.75)
    iqr = q3 - q1

    # Tukey IQR fencing [1]
    iqr_upper_fence = q3 + 1.5 * iqr

    # MAD e Modified Z-Score [2]
    deviations = [abs(t - median) for t in times]
    mad = statistics.median(deviations) if deviations else 0.0
    # Fator de consistência 0.6745 para distribuição normal
    mz_scores = (
        [0.6745 * (t - median) / mad for t in times]
        if mad > 0
        else [0.0] * n
    )

    is_outlier_iqr     = median > iqr_upper_fence
    is_outlier_mzscore = any(abs(z) > 3.5 for z in mz_scores)

    return {
        "n": n,
        "mean_s": round(mean, 3),
        "median_s": round(median, 3),
        "std_s": round(std, 3),
        "cv": round(cv, 4),
        "min_s": round(min(times), 3),
        "max_s": round(max(times), 3),
        "q1_s": round(q1, 3),
        "q3_s": round(q3, 3),
        "iqr_s": round(iqr, 3),
        "iqr_upper_fence_s": round(iqr_upper_fence, 3),
        "mad_s": round(mad, 3),
        "modified_z_scores": [round(z, 4) for z in mz_scores],
        "is_outlier_iqr": is_outlier_iqr,
        "is_outlier_mzscore": is_outlier_mzscore,
    }


# Thresholds expostos como constantes para fácil ajuste via CLI
CV_THRESHOLD_DEFAULT     = 0.3   # Jain [3]: CV > 0.3 → instável
MZSCORE_THRESHOLD        = 3.5   # Iglewicz & Hoaglin [2]


def classify_repository(stats: dict, cv_threshold: float = CV_THRESHOLD_DEFAULT) -> dict:
    """
    Classifica o repositório com base nas métricas estatísticas.

    Categorias (amparo na literatura):
      normal            — dentro do esperado
      lento_instavel    — outlier IQR/MZ-Score + CV alto  → problema ambiental
      lento_estrutural  — outlier IQR/MZ-Score + CV baixo → problema intrínseco do repo

    Critério de remoção (conservative):
      median > iqr_upper_fence  AND  cv < cv_threshold
      → consistentemente lento, não causado por variação ambiental

    Referência:
      Tukey [1], Jain [3]
    """
    if not stats:
        return {"category": "sem_dados", "remove_candidate": False, "reason": "Nenhuma run válida"}

    is_slow    = stats["is_outlier_iqr"] or stats["is_outlier_mzscore"]
    is_unstable = stats["cv"] > cv_threshold

    if not is_slow:
        category = "normal"
        remove_candidate = False
        reason = "Tempo dentro do limite IQR; CV aceitável."
    elif is_slow and is_unstable:
        category = "lento_instavel"
        remove_candidate = False
        reason = (
            f"Tempo acima do fence IQR ({stats['iqr_upper_fence_s']:.1f}s) "
            f"mas CV={stats['cv']:.3f} > {cv_threshold} → variabilidade alta "
            "sugere problema ambiental, não estrutural."
        )
    else:
        category = "lento_estrutural"
        remove_candidate = True
        reason = (
            f"Tempo acima do fence IQR ({stats['iqr_upper_fence_s']:.1f}s) "
            f"e CV={stats['cv']:.3f} ≤ {cv_threshold} → lentidão consistente, "
            "candidato a remoção do dataset."
        )

    return {
        "category": category,
        "remove_candidate": remove_candidate,
        "reason": reason,
    }


# ─────────────────────────────────────────────
# Processamento principal (múltiplas runs)
# ─────────────────────────────────────────────

def process_entry(
    entry: dict,
    timeout: int = 600,
    runs: int = 1,
    cv_threshold: float = CV_THRESHOLD_DEFAULT,
    no_prune: bool = False,
    collect_cucumber_metrics: bool = True,
    analyze_performance: bool = True,
) -> dict:
    repo = entry.get("repository", "unknown")
    cwd = entry.get("normalized_repo_path", ".")
    valid = entry.get("valid", True)
    commands = entry.get("commands", [])

    result = {
        "repository": repo,
        "language": entry.get("language"),
        "valid": valid,
        "skipped_execution": not valid,
        "started_at": datetime.now().isoformat(),
        "runs": [],
        "cucumber_metrics": None,
        "execution_succeeded": False,
        "overall_success": False,
        "error": None,
        # campos de análise de performance (preenchidos ao final)
        "performance_stats": None,
        "performance_classification": None,
    }

    if not valid:
        log.info(f"\n⏭️  Pulando {repo} (valid=false)")
        return result

    if not Path(cwd).exists():
        result["error"] = f"Diretório não encontrado: {cwd}"
        log.error(f"\n❌ {repo}: {result['error']}")
        return result

    if not commands:
        result["error"] = "Nenhum comando encontrado para execução"
        log.error(f"\n❌ {repo}: {result['error']}")
        return result

    log.info(f"\n{'='*60}")
    log.info(f"🚀 Repositório: {repo}  [{entry.get('language','')}]  ({runs} run(s))")
    log.info(f"   Diretório  : {cwd}")
    log.info(f"{'='*60}")

    valid_times: list[float] = []
    last_metrics = None
    any_succeeded = False
    all_runs_successful = True

    for run_idx in range(runs):
        run_result = run_once(
            entry,
            run_idx,
            timeout=timeout,
            collect_cucumber_metrics=collect_cucumber_metrics,
        )
        result["runs"].append(run_result)

        if run_result["execution_succeeded"]:
            valid_times.append(run_result["wall_clock_seconds"])
            any_succeeded = True
            last_metrics = run_result["cucumber_metrics"]

        if not run_result["overall_success"]:
            all_runs_successful = False

        # Prune entre runs (exceto na última)
        if not no_prune and run_idx < runs - 1:
            docker_prune()

    result["cucumber_metrics"] = last_metrics
    result["execution_succeeded"] = any_succeeded
    result["overall_success"] = bool(result["runs"]) and all_runs_successful
    result["finished_at"] = datetime.now().isoformat()

    # ── Análise de performance ────────────────────────────────────────
    if analyze_performance and valid_times:
        stats = compute_performance_stats(valid_times)
        classification = classify_repository(stats, cv_threshold)
        result["performance_stats"] = stats
        result["performance_classification"] = classification

        log.info(f"\n  📊 Performance ({runs} run(s) válidas: {len(valid_times)})")
        log.info(f"     Tempos         : {[round(t,1) for t in valid_times]} s")
        log.info(f"     Mediana        : {stats['median_s']} s")
        log.info(f"     Desvio padrão  : {stats['std_s']} s")
        log.info(f"     CV             : {stats['cv']:.4f}")
        log.info(f"     Fence IQR      : {stats['iqr_upper_fence_s']} s")
        log.info(f"     MAD            : {stats['mad_s']} s")
        log.info(f"     Categoria      : {classification['category'].upper()}")
        log.info(f"     Remover?       : {'⚠️  SIM' if classification['remove_candidate'] else '✅ Não'}")
        log.info(f"     Razão          : {classification['reason']}")
    elif analyze_performance:
        log.warning("  ⚠️  Nenhuma run válida — análise de performance não disponível.")
    else:
        executed_runs = sum(1 for run in result["runs"] if run["execution_succeeded"])
        log.info(f"\n  🧪 Execução simples:")
        log.info(f"     Runs executadas: {executed_runs}/{runs}")
        log.info(
            f"     Resultado      : {'✅ Todos os comandos retornaram 0' if result['overall_success'] else '⚠️  Houve falhas de teste/comando'}"
        )

    # Resumo Cucumber da última run
    if collect_cucumber_metrics and last_metrics:
        sc = last_metrics.get("scenarios", {})
        st = last_metrics.get("steps", {})
        blocks = last_metrics.get("blocks_found", 1)
        suffix = f" (acumulado de {blocks} bloco(s))" if blocks > 1 else ""
        log.info(f"\n  🥒 Cucumber (última run){suffix}:")
        log.info(f"     Scenarios : {sc}")
        log.info(f"     Steps     : {st}")
        log.info(f"     Duração   : {last_metrics.get('duration')}")
    elif collect_cucumber_metrics and any_succeeded:
        log.warning("  ⚠️  Nenhuma métrica Cucumber encontrada no output.")
    else:
        if not any_succeeded:
            log.warning("  ❌  Execução falhou antes de rodar os testes (returncode ≠ 0/1).")

    return result


# ─────────────────────────────────────────────
# Relatório de performance consolidado
# ─────────────────────────────────────────────

def _compute_global_fence(all_results: list[dict]) -> float:
    """
    Calcula o fence IQR global usando as medianas de cada repo válido.
    Usado para reclassificar repos em contexto global (cross-repo).
    Tukey [1].
    """
    medians = [
        r["performance_stats"]["median_s"]
        for r in all_results
        if r.get("performance_stats")
    ]
    if len(medians) < 4:
        return float("inf")

    sorted_m = sorted(medians)
    q1 = _quantile(sorted_m, 0.25)
    q3 = _quantile(sorted_m, 0.75)
    iqr = q3 - q1
    return q3 + 1.5 * iqr


def print_performance_report(all_results: list[dict], cv_threshold: float) -> None:
    """Imprime tabela de performance e identifica ofensores globais."""

    valid_results = [r for r in all_results if r.get("performance_stats")]
    if not valid_results:
        log.info("\n  ℹ️  Nenhum dado de performance disponível para análise global.")
        return

    global_fence = _compute_global_fence(all_results)

    log.info(f"\n{'='*70}")
    log.info("📊 RELATÓRIO DE PERFORMANCE — ANÁLISE GLOBAL")
    log.info(f"   Método: Tukey IQR Fencing + Modified Z-Score + CV")
    log.info(f"   Fence IQR global (cross-repo): {global_fence:.1f} s")
    log.info(f"   CV threshold para instabilidade: {cv_threshold}")
    log.info(f"{'='*70}")
    log.info(
        f"  {'Repositório':<35} {'Median(s)':>9} {'CV':>7} {'Categoria':<20} {'Remover?':>8}"
    )
    log.info(f"  {'-'*35} {'-'*9} {'-'*7} {'-'*20} {'-'*8}")

    # Ordena por mediana decrescente
    sorted_results = sorted(
        valid_results,
        key=lambda r: r["performance_stats"]["median_s"],
        reverse=True,
    )

    for r in sorted_results:
        stats = r["performance_stats"]
        clf   = r["performance_classification"]
        name  = r["repository"][:35]
        median = stats["median_s"]
        cv     = stats["cv"]
        cat    = clf["category"]
        rem    = "⚠️  SIM" if clf["remove_candidate"] else "não"

        # Destaque para ofensores globais (acima do fence cross-repo)
        global_flag = " 🔴" if median > global_fence else ""
        log.info(
            f"  {name:<35} {median:>9.1f} {cv:>7.3f} {cat:<20} {rem:>8}{global_flag}"
        )

    # Sumário de ofensores
    offenders = [
        r for r in valid_results
        if r["performance_classification"]["remove_candidate"]
    ]
    globally_slow = [
        r for r in valid_results
        if r["performance_stats"]["median_s"] > global_fence
        and not r["performance_classification"]["remove_candidate"]
    ]

    log.info(f"\n  🔴 Candidatos a remoção (lento_estrutural): {len(offenders)}")
    for r in offenders:
        log.info(f"       • {r['repository']} — {r['performance_classification']['reason']}")

    if globally_slow:
        log.info(f"\n  🟡 Lentos globalmente mas instáveis (lento_instavel): {len(globally_slow)}")
        for r in globally_slow:
            log.info(f"       • {r['repository']} — {r['performance_classification']['reason']}")


def save_performance_csv(all_results: list[dict], csv_path: str) -> None:
    """Exporta análise de performance para CSV."""
    rows = []
    for r in all_results:
        stats = r.get("performance_stats") or {}
        clf   = r.get("performance_classification") or {}
        rows.append({
            "repository":          r["repository"],
            "language":            r.get("language", ""),
            "n_runs":              stats.get("n", 0),
            "median_s":            stats.get("median_s", ""),
            "mean_s":              stats.get("mean_s", ""),
            "std_s":               stats.get("std_s", ""),
            "cv":                  stats.get("cv", ""),
            "min_s":               stats.get("min_s", ""),
            "max_s":               stats.get("max_s", ""),
            "q1_s":                stats.get("q1_s", ""),
            "q3_s":                stats.get("q3_s", ""),
            "iqr_s":               stats.get("iqr_s", ""),
            "iqr_upper_fence_s":   stats.get("iqr_upper_fence_s", ""),
            "mad_s":               stats.get("mad_s", ""),
            "is_outlier_iqr":      stats.get("is_outlier_iqr", ""),
            "is_outlier_mzscore":  stats.get("is_outlier_mzscore", ""),
            "category":            clf.get("category", "sem_dados"),
            "remove_candidate":    clf.get("remove_candidate", False),
            "reason":              clf.get("reason", ""),
            "execution_succeeded": r.get("execution_succeeded", False),
            "overall_success":     r.get("overall_success", False),
            "skipped":             r.get("skipped_execution", False),
            "error":               r.get("error", ""),
        })

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [])
        writer.writeheader()
        writer.writerows(rows)

    log.info(f"\n  📄 CSV de performance salvo em: {csv_path}")


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────

def main():
    global log

    parser = argparse.ArgumentParser(
        description=(
            "Executa testes Cucumber via Docker a partir de um dataset JSON.\n"
            "Opcionalmente coleta métricas Cucumber e análise estatística de performance."
        )
    )
    parser.add_argument("dataset", help="Caminho para o arquivo JSON do dataset")
    parser.add_argument(
        "--output", "-o", default="results.json",
        help="Arquivo JSON de saída (default: results.json)"
    )
    parser.add_argument(
        "--log", "-l", default=None,
        help="Arquivo de log .txt (default: logs/results_<timestamp>.txt)"
    )
    parser.add_argument(
        "--timeout", "-t", type=int, default=10800,
        help="Timeout por comando em segundos (default: 10800 = 3 horas)"
    )
    parser.add_argument(
        "--runs", "-n", type=int, default=1,
        help=(
            "Número de execuções por repositório (default: 1). "
            "Use ≥ 3 quando quiser análise estatística robusta [Jain 1991]."
        )
    )
    parser.add_argument(
        "--cv-threshold", type=float, default=CV_THRESHOLD_DEFAULT,
        help=(
            f"Threshold de CV para classificar instabilidade (default: {CV_THRESHOLD_DEFAULT}). "
            "CV > threshold → instável [Jain 1991]."
        )
    )
    parser.add_argument(
        "--no-prune", action="store_true",
        help="Não executa docker system prune no início nem entre repositórios/runs"
    )
    parser.add_argument(
        "--filter-repo", "-r", default=None,
        help="Executa apenas o repositório com esse nome (substring match)"
    )
    parser.add_argument(
        "--csv", default=None,
        help="Exporta análise de performance para este arquivo CSV"
    )
    parser.add_argument(
        "--execution-only", action="store_true",
        help=(
            "Apenas executa os comandos do dataset. "
            "Não coleta métricas Cucumber nem gera análise de performance."
        )
    )
    args = parser.parse_args()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = args.log or f"./logs/results_{timestamp}.txt"
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    log = setup_logger(log_path)
    log.info(f"📝 Log salvo em: {log_path}")
    log.info(
        "   Modo          : somente execução"
        if args.execution_only
        else "   Modo          : execução + métricas/performance"
    )
    log.info(f"   Runs por repo: {args.runs}")
    if not args.execution_only:
        log.info(f"   CV threshold : {args.cv_threshold}")

    with open(args.dataset, "r") as f:
        raw = json.load(f)

    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict) and "repositories" in raw:
        entries = raw["repositories"]
    else:
        entries = [raw]

    if args.filter_repo:
        entries = [e for e in entries if args.filter_repo in e.get("repository", "")]
        log.info(f"🔍 Filtrando por '{args.filter_repo}': {len(entries)} entrada(s)")

    if not args.no_prune:
        log.info("\n🔧 Limpeza inicial do ambiente Docker antes de começar...")
        docker_prune()
    else:
        log.info("\n⏭️  Limpeza Docker desabilitada por `--no-prune`.")

    all_results = []

    for entry in entries:
        result = process_entry(
            entry,
            timeout=args.timeout,
            runs=args.runs,
            cv_threshold=args.cv_threshold,
            no_prune=args.no_prune,
            collect_cucumber_metrics=not args.execution_only,
            analyze_performance=not args.execution_only,
        )
        all_results.append(result)

        if not args.no_prune and entry.get("valid", True) and not result.get("skipped_execution"):
            docker_prune()

    csv_path = None
    if not args.execution_only:
        # ── Relatório de performance global ──────────────────────────
        print_performance_report(all_results, args.cv_threshold)

        # ── Exporta CSV de performance ───────────────────────────────
        csv_path = args.csv or f"./logs/performance_{timestamp}.csv"
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        save_performance_csv(all_results, csv_path)
    elif args.csv:
        log.warning("  ⚠️  `--csv` ignorado em modo `--execution-only`.")

    # ── Salva JSON completo ───────────────────────────────────────────
    output_path = args.output
    with open(output_path, "w") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)

    # ── Resumo final ──────────────────────────────────────────────────
    log.info(f"\n{'='*60}")
    log.info("📋 RESUMO FINAL")
    log.info(f"{'='*60}")
    total   = len(all_results)
    skipped = sum(1 for r in all_results if r["skipped_execution"])
    errors  = sum(1 for r in all_results if r.get("error"))

    all_passed    = sum(1 for r in all_results if r["overall_success"])
    with_failures = sum(
        1 for r in all_results
        if r.get("execution_succeeded") and not r["overall_success"] and not r["skipped_execution"]
    )
    exec_failed = sum(
        1 for r in all_results
        if not r.get("execution_succeeded") and not r["skipped_execution"] and not r.get("error")
    )

    log.info(f"  Total                         : {total}")
    log.info(f"  ✅ Todos passaram             : {all_passed}")
    log.info(f"  ⚠️  Testes com falhas          : {with_failures}")
    log.info(f"  ❌ Falha de execução           : {exec_failed}")
    log.info(f"  ⏭️  Pulados                    : {skipped}")
    log.info(f"  💥 Erros                       : {errors}")

    if not args.execution_only:
        structural = sum(
            1 for r in all_results
            if (r.get("performance_classification") or {}).get("category") == "lento_estrutural"
        )
        unstable = sum(
            1 for r in all_results
            if (r.get("performance_classification") or {}).get("category") == "lento_instavel"
        )
        log.info(f"  🔴 Lento estrutural (remover)  : {structural}")
        log.info(f"  🟡 Lento instável (monitorar)  : {unstable}")

    log.info(f"\n  💾 JSON salvo em   : {output_path}")
    if csv_path:
        log.info(f"  📄 CSV salvo em    : {csv_path}")
    log.info(f"  📝 Log salvo em    : {log_path}")


if __name__ == "__main__":
    main()
