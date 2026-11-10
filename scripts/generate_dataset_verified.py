#!/usr/bin/env python3
"""
Cucumber Dataset Generator
Parses Cucumber JSON reports and generates a structured dataset
with one entry per scenario (or per example row for Scenario Outlines).
"""

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse


_VALID_STEP_KEYWORDS = {"given", "when", "then", "and", "but", "*"}
_FEATURE_BLOCK_BOUNDARY_RE = re.compile(
    r"^(Background:|Rule:|Scenario:|Scenario Outline:|@)"
)
_SNAPSHOT_KEEP_GIT_REPOS = {
    "suffolklitlab_alkiln",
    "arc-e-tect_arc-e-tect_phonebook",
    "arc_e_tect_arc_e_tect_phonebook",
}
_EXCLUDED_COPY_DIR_NAMES = {"node_modules"}
_FEATURE_BUILD_TO_SOURCE_PREFIXES = (
    ("target/test-classes/", "src/test/resources/"),
    ("target/classes/", "src/main/resources/"),
    ("build/resources/test/", "src/test/resources/"),
    ("build/resources/bddTest/", "src/bdd-test/resources/"),
    ("build/resources/bddtest/", "src/bdd-test/resources/"),
    ("build/resources/main/", "src/main/resources/"),
    ("build/resources/integrationTest/", "src/integrationTest/resources/"),
)
_FEATURE_SOURCE_PREFIXES = (
    "src/test/resources/",
    "src/bdd-test/resources/",
    "src/bddTest/resources/",
    "src/main/resources/",
    "src/integration-test/resources/",
    "src/integrationTest/resources/",
    "src/test/features/",
    "src/main/features/",
)
_SCENARIO_HEADER_RE = re.compile(r"^\s*Scenario(?: Outline)?:\s*(.+?)\s*$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def read_file_safe(path: str) -> Optional[str]:
    """Read a file returning None if it doesn't exist or can't be decoded."""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, OSError):
        return None


def should_skip_feature_path(feature_path: str) -> bool:
    """Skip generated ALKiln feature files that should not enter the dataset."""
    if not feature_path:
        return False

    normalized = "/" + feature_path.replace("\\", "/").strip("/").lower() + "/"
    basename = os.path.basename(feature_path.replace("\\", "/")).lower()
    return "/_alkiln_generated/" in normalized or basename.startswith("_alkiln_generated")


def should_skip_feature(uri: str, resolved_path: Optional[str]) -> bool:
    """Check both the report URI and the resolved path against skip rules."""
    return should_skip_feature_path(uri) or should_skip_feature_path(resolved_path or "")


def _is_windows_absolute_path(path: str) -> bool:
    """Return True for Windows-style absolute paths like C:/repo/file.feature."""
    return bool(re.match(r"^[A-Za-z]:[\\/]", path))


def _path_is_within_repo(path: str, repo_root: str) -> bool:
    """Safely check whether `path` is inside `repo_root`."""
    try:
        repo_abs = os.path.abspath(repo_root)
        path_abs = os.path.abspath(path)
        return os.path.commonpath([repo_abs, path_abs]) == repo_abs
    except ValueError:
        return False


def _normalize_rel_feature_path(path: str) -> str:
    """Normalize a relative feature-like path using forward slashes."""
    normalized = os.path.normpath(path).replace("\\", "/")
    if normalized == ".":
        return ""
    return normalized.lstrip("./")


def _feature_path_rank(path: str) -> tuple[int, int, str]:
    """
    Rank feature paths so source trees win over compiled/build outputs.
    Lower rank means better.
    """
    normalized = _normalize_rel_feature_path(path).lower()
    if normalized.startswith("src/test/resources/"):
        return (0, normalized.count("/"), normalized)
    if normalized.startswith("src/bdd-test/resources/"):
        return (1, normalized.count("/"), normalized)
    if normalized.startswith("src/bddtest/resources/"):
        return (2, normalized.count("/"), normalized)
    if normalized.startswith("src/main/resources/"):
        return (3, normalized.count("/"), normalized)
    if normalized.startswith("src/test/java/featurefiles/"):
        return (4, normalized.count("/"), normalized)
    if normalized.startswith("src/test/features/"):
        return (5, normalized.count("/"), normalized)
    if normalized.startswith("src/main/features/"):
        return (6, normalized.count("/"), normalized)
    if normalized.startswith("features/"):
        return (7, normalized.count("/"), normalized)
    if normalized.startswith("src/"):
        return (8, normalized.count("/"), normalized)
    if normalized.startswith("target/test-classes/"):
        return (10, normalized.count("/"), normalized)
    if normalized.startswith("build/resources/test/"):
        return (11, normalized.count("/"), normalized)
    if normalized.startswith("build/resources/bddtest/"):
        return (12, normalized.count("/"), normalized)
    if normalized.startswith("target/classes/"):
        return (13, normalized.count("/"), normalized)
    if normalized.startswith("build/resources/main/"):
        return (14, normalized.count("/"), normalized)
    if normalized.startswith("build/resources/integrationtest/"):
        return (15, normalized.count("/"), normalized)
    return (20, normalized.count("/"), normalized)


def _feature_uri_variants(path: str) -> list[str]:
    """
    Expand a report URI/path into likely repo-relative source locations.

    This helps map `classpath:` and compiled-resource paths back to the source
    `.feature` file that should exist in the snapshot.
    """
    normalized = _normalize_rel_feature_path(path)
    if not normalized:
        return []

    variants: list[str] = []

    def add(candidate: str) -> None:
        candidate_norm = _normalize_rel_feature_path(candidate)
        if candidate_norm and candidate_norm not in variants:
            variants.append(candidate_norm)

    for build_prefix, source_prefix in _FEATURE_BUILD_TO_SOURCE_PREFIXES:
        if normalized.startswith(build_prefix):
            add(source_prefix + normalized[len(build_prefix):])

    if "/" not in normalized or normalized.startswith("features/"):
        for prefix in _FEATURE_SOURCE_PREFIXES:
            add(prefix + normalized)
        basename = os.path.basename(normalized)
        add(f"src/test/java/featureFiles/{basename}")
        add(f"src/test/java/features/{basename}")
    elif normalized.lower().endswith(".feature") and not normalized.startswith(("src/", "target/", "build/")):
        for prefix in _FEATURE_SOURCE_PREFIXES:
            add(prefix + normalized)

    add(normalized)
    return variants


def normalize_feature_uri_path(uri: str) -> str:
    """
    Normalize a Cucumber feature URI into a filesystem-like path.

    Examples:
      - file:src/test/resources/foo.feature -> src/test/resources/foo.feature
      - file:///repo/src/test/resources/foo.feature -> /repo/src/test/resources/foo.feature
      - src/test/resources/foo.feature -> src/test/resources/foo.feature
    """
    if not uri:
        return ""

    candidate = uri.strip()
    if candidate.startswith("file:"):
        parsed = urlparse(candidate)
        candidate = unquote(parsed.path or "")
        if parsed.netloc:
            if re.match(r"^[A-Za-z]:$", parsed.netloc):
                candidate = f"{parsed.netloc}{candidate}"
            elif not candidate:
                candidate = unquote(parsed.netloc)
    elif candidate.startswith("classpath:"):
        candidate = candidate[len("classpath:"):]

    candidate = candidate.replace("\\", "/")
    if candidate.startswith("./"):
        candidate = candidate[2:]
    if not candidate:
        return ""
    return os.path.normpath(candidate)


def canonical_feature_file_path(
    uri: str,
    resolved_path: Optional[str],
    repo_root: str,
) -> str:
    """
    Compute the dataset path to store for a feature file.

    Prefer the report URI when it provides a repo-relative source path. Fall
    back to the resolved on-disk path when the URI is absolute outside the repo
    or otherwise unusable.
    """
    normalized_uri = normalize_feature_uri_path(uri)

    if resolved_path and _path_is_within_repo(resolved_path, repo_root):
        candidate = os.path.relpath(resolved_path, repo_root).replace(os.sep, "/")
        if candidate.lower().endswith(".feature"):
            return candidate

    if normalized_uri:
        if _path_is_within_repo(normalized_uri, repo_root):
            candidate = os.path.relpath(normalized_uri, repo_root).replace(os.sep, "/")
            if candidate.lower().endswith(".feature"):
                return candidate
        if not os.path.isabs(normalized_uri) and not _is_windows_absolute_path(normalized_uri):
            candidate = normalized_uri.replace("\\", "/")
            repo_candidate = os.path.join(repo_root, candidate)
            if os.path.isfile(repo_candidate) and candidate.lower().endswith(".feature"):
                return candidate
            if candidate.lower().endswith(".feature") and not candidate.startswith(("target/", "build/")):
                return candidate

    return normalized_uri.replace("\\", "/") or uri


def extract_step_keywords_from_feature_content(feature_content: Optional[str]) -> list[str]:
    """Return step keywords found in a .feature snippet, ignoring comments/tables."""
    if not feature_content:
        return []

    keywords: list[str] = []
    for raw_line in feature_content.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("@") or stripped.startswith("#"):
            continue
        head = stripped.split(None, 1)[0].rstrip(":").lower()
        if head in _VALID_STEP_KEYWORDS:
            keywords.append(head)
    return keywords


def scenario_has_given_or_when_context(steps: list[dict], feature_content: Optional[str]) -> bool:
    """
    A valid dataset entry must expose at least one Given or When step, either
    directly in the scenario report or via an included Background in the
    feature snippet.
    """
    if any(
        s.get("keyword", "").strip().lower() in {"given", "when"}
        for s in steps
    ):
        return True
    step_keywords = extract_step_keywords_from_feature_content(feature_content)
    return "given" in step_keywords or "when" in step_keywords


def normalize_repository_name(repo_name: str) -> str:
    """Normalize repo identifiers such as owner/repo, local paths, or cache names."""
    candidate = str(repo_name or "").strip().replace("\\", "/").rstrip("/")
    if not candidate:
        return ""
    if candidate.startswith(("/", ".")) or "/repositories/" in candidate:
        candidate = candidate.rsplit("/", 1)[-1]
    return candidate.replace("/", "_").lower()


def _normalize_match_text(text: str) -> str:
    """Collapse whitespace and lowercase values used in matching rules."""
    return re.sub(r"\s+", " ", str(text or "").strip()).lower()


def normalize_feature_match_path(feature_file: str) -> str:
    """Normalize feature file paths for comparisons."""
    return _normalize_rel_feature_path(str(feature_file or ""))


def normalize_snapshot_slug(snapshot_slug: str) -> str:
    """Normalize snapshot slug identifiers for comparisons."""
    return str(snapshot_slug or "").strip().lower()


def _feature_docstring_delimiter(stripped: str) -> Optional[str]:
    """Return the delimiter for a Gherkin docstring line, if present."""
    if stripped.startswith('"""'):
        return '"""'
    if stripped.startswith("```"):
        return "```"
    return None


def count_feature_scenario_blocks(feature_content: Optional[str]) -> int:
    """
    Count top-level Scenario / Scenario Outline declarations inside a feature.

    This intentionally ignores any `Scenario:` text that appears inside
    docstrings, which is common in self-testing formatter features.
    """
    if not feature_content:
        return 0

    count = 0
    active_docstring: Optional[str] = None

    for raw_line in feature_content.splitlines():
        stripped = raw_line.strip()
        if active_docstring:
            if stripped.startswith(active_docstring):
                active_docstring = None
            continue

        delimiter = _feature_docstring_delimiter(stripped)
        if delimiter:
            active_docstring = delimiter
            continue

        if _SCENARIO_HEADER_RE.match(stripped):
            count += 1

    return count


def snapshot_report_status(entry: dict, snapshot_dir: str) -> Optional[str]:
    """
    Return the scenario status from an isolated snapshot-local Cucumber report.

    The report is considered trustworthy only when:
      1. it lives at the same relative report path that produced the entry,
      2. it is newer than the snapshot feature file, and
      3. it describes exactly the number of scenarios present in the isolated
         snapshot feature.
    """
    report_rel = entry.get("_source_report_rel")
    feature_rel = entry.get("feature_file", "")
    scenario_name = entry.get("scenario_name", "")
    feature_content = entry.get("feature_content")

    if not report_rel or not feature_rel or not scenario_name:
        return None

    report_abs = Path(snapshot_dir) / report_rel
    feature_abs = Path(snapshot_dir) / feature_rel

    if not report_abs.exists() or not feature_abs.exists():
        return None

    try:
        if report_abs.stat().st_mtime < feature_abs.stat().st_mtime:
            return None
    except OSError:
        return None

    try:
        report_data = json.loads(report_abs.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(report_data, list):
        return None

    expected_scenarios = count_feature_scenario_blocks(feature_content)
    if expected_scenarios <= 0:
        expected_scenarios = 1

    target_feature = normalize_feature_match_path(feature_rel)
    matching_features = []
    for feature in report_data:
        if not isinstance(feature, dict):
            continue
        feature_uri = feature.get("uri", "")
        resolved_path = resolve_feature_file(feature_uri, snapshot_dir)
        canonical_path = canonical_feature_file_path(feature_uri, resolved_path, snapshot_dir)
        candidate_paths = {
            normalize_feature_match_path(feature_uri),
            normalize_feature_match_path(canonical_path),
        }
        if target_feature in candidate_paths:
            matching_features.append(feature)

    if not matching_features:
        return None

    scenario_elements = [
        element
        for feature in matching_features
        for element in feature.get("elements", [])
        if element.get("type") != "background"
    ]
    if len(scenario_elements) != expected_scenarios:
        return None

    target_name = _normalize_match_text(scenario_name)
    matching_elements = [
        element
        for element in scenario_elements
        if _normalize_match_text(element.get("name", "")) == target_name
    ]
    if not matching_elements and len(scenario_elements) == 1:
        matching_elements = scenario_elements
    if not matching_elements:
        matching_elements = [
            element
            for element in scenario_elements
            if target_name in _normalize_match_text(element.get("name", ""))
            or _normalize_match_text(element.get("name", "")) in target_name
        ]
    if not matching_elements:
        return None

    statuses = {scenario_status(element.get("steps", [])) for element in matching_elements}
    if statuses <= {"passed"}:
        return "passed"
    if "failed" in statuses:
        return "failed"
    return "skipped"


def load_excluded_entries(path: str) -> list[dict]:
    """
    Load manual exclusion rules from JSON.

    Each rule must contain `repository` and `scenario_name`, and may further
    constrain the match with `feature_file` and/or `snapshot_slug`.
    """
    raw_data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = raw_data if isinstance(raw_data, list) else [raw_data]
    normalized_rules: list[dict] = []

    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Invalid exclusion rule at index {index}: expected object.")

        repository = normalize_repository_name(item.get("repository", ""))
        scenario_name = _normalize_match_text(item.get("scenario_name", ""))
        feature_file = normalize_feature_match_path(item.get("feature_file", ""))
        snapshot_slug = normalize_snapshot_slug(item.get("snapshot_slug", ""))

        if not repository or not scenario_name:
            raise ValueError(
                f"Invalid exclusion rule at index {index}: "
                "repository and scenario_name are required."
            )

        normalized_rules.append(
            {
                "repository": repository,
                "scenario_name": scenario_name,
                "feature_file": feature_file,
                "snapshot_slug": snapshot_slug,
                "reason": str(item.get("reason", "")).strip(),
            }
        )

    return normalized_rules


def entry_snapshot_slug(entry: dict) -> str:
    """Build the deterministic snapshot slug for an entry."""
    scenario_name = entry.get("scenario_name", "")
    feature_file = entry.get("feature_file", "")
    feature_content = entry.get("feature_content") or ""
    if not scenario_name or not feature_file:
        return ""
    return normalize_snapshot_slug(_slugify(scenario_name, feature_file, feature_content))


def is_entry_excluded(entry: dict, excluded_entries: list[dict]) -> bool:
    """Check whether a dataset entry matches a manual exclusion rule."""
    if not excluded_entries:
        return False

    repository = normalize_repository_name(entry.get("repository", ""))
    scenario_name = _normalize_match_text(entry.get("scenario_name", ""))
    feature_file = normalize_feature_match_path(entry.get("feature_file", ""))
    snapshot_slug = ""

    for rule in excluded_entries:
        if repository != rule.get("repository") or scenario_name != rule.get("scenario_name"):
            continue
        if rule.get("feature_file") and feature_file != rule.get("feature_file"):
            continue
        if rule.get("snapshot_slug"):
            if not snapshot_slug:
                snapshot_slug = entry_snapshot_slug(entry)
            if snapshot_slug != rule.get("snapshot_slug"):
                continue
        return True

    return False


def should_preserve_git_dir(repo_name: str) -> bool:
    """Some repositories require the copied snapshot to keep its .git directory."""
    return normalize_repository_name(repo_name) in _SNAPSHOT_KEEP_GIT_REPOS


def _ignore_unwanted_entries(_dir: str, names: list[str]) -> list[str]:
    """Skip bulky directories we never want inside cached repos or snapshots."""
    return [name for name in names if name in _EXCLUDED_COPY_DIR_NAMES]


def prune_unwanted_directories(root_dir: str) -> int:
    """
    Remove unwanted directories from an existing tree.
    Useful for cleaning old caches created before ignore rules existed.
    """
    removed = 0
    for dirpath, dirnames, _filenames in os.walk(root_dir, topdown=True):
        for dirname in list(dirnames):
            if dirname not in _EXCLUDED_COPY_DIR_NAMES:
                continue
            target = Path(dirpath) / dirname
            if target.is_symlink() or not target.is_dir():
                target.unlink(missing_ok=True)
            else:
                shutil.rmtree(target)
            dirnames.remove(dirname)
            removed += 1
    return removed


def _is_java_fqn_location(location: str) -> bool:
    """
    Detect Java fully-qualified method locations.
    e.g. "com.example.steps.MySteps.myMethod(java.lang.String)"
    These have no path separator and contain parentheses.
    """
    return "(" in location and "/" not in location and "\\" not in location


def _resolve_java_fqn(location: str, repo_root: str) -> Optional[str]:
    """
    Resolve a Java FQN location to a source file.

    Strategy:
      1. Extract class name (last dotted segment before the method)
         e.g. "com.example.steps.MySteps.myMethod(...)" → "MySteps"
      2. Convert package to path: com/example/steps/MySteps.java
      3. Try to find that path under common source roots
      4. Fallback: walk the repo for any file named MySteps.java
    """
    # Strip method signature: keep everything before the first "("
    fqn = location.split("(")[0]          # com.example.steps.MySteps.myMethod
    parts = fqn.split(".")

    # Find the class name: last part that starts with an uppercase letter
    class_idx = None
    for i, part in enumerate(parts):
        if part and part[0].isupper():
            class_idx = i
            break

    if class_idx is None:
        return None

    class_name   = parts[class_idx]           # MySteps
    package_path = "/".join(parts[:class_idx + 1]) + ".java"  # com/example/steps/MySteps.java

    # Try common Java/Kotlin source roots
    source_roots = [
        "src/test/java",
        "src/test/kotlin",
        "src/main/java",
        "src/main/kotlin",
        "src/java",
        "java",
        "test",
    ]
    for root in source_roots:
        candidate = os.path.join(repo_root, root, package_path)
        if os.path.exists(candidate):
            return candidate

    # Fallback: walk entire repo looking for <ClassName>.java
    filename = class_name + ".java"
    for dirpath, _dirs, files in os.walk(repo_root):
        if filename in files:
            return os.path.join(dirpath, filename)

    # Also try Kotlin
    filename_kt = class_name + ".kt"
    for dirpath, _dirs, files in os.walk(repo_root):
        if filename_kt in files:
            return os.path.join(dirpath, filename_kt)

    return None


def resolve_step_definition_file(match_location: str, repo_root: str) -> Optional[str]:
    """
    Convert a match.location string to an absolute file path.

    Formats seen in practice:
      - "features/step_definitions/foo_steps.rb:12"             (Ruby)
      - "src/test/steps/FooSteps.java:34"                       (Java path:line)
      - "com.example.steps.FooSteps.someMethod(String)"         (Java FQN)
      - "features/step_definitions/fooSteps.ts:56"              (Node.js/TS)
      - "features/step_definitions/fooSteps.js:78"              (Node.js/JS)
      - "/absolute/path/to/steps.ts:90"                         (absolute)
    """
    if not match_location:
        return None

    # ── Java FQN format: "com.package.ClassName.method(args)" ────────────────
    if _is_java_fqn_location(match_location):
        return _resolve_java_fqn(match_location, repo_root)

    # ── Path:line format ──────────────────────────────────────────────────────
    file_part = re.sub(r":\d+$", "", match_location)

    if os.path.isabs(file_part):
        return file_part if os.path.exists(file_part) else None

    candidate = os.path.join(repo_root, file_part)
    if os.path.exists(candidate):
        return candidate

    # Fallback: walk repo looking for the basename
    basename = os.path.basename(file_part)
    for root, _dirs, files in os.walk(repo_root):
        if basename in files:
            return os.path.join(root, basename)

    return None


def resolve_feature_file(uri: str, repo_root: str) -> Optional[str]:
    """Convert a feature URI to an absolute path."""
    normalized_uri = normalize_feature_uri_path(uri)

    if os.path.isabs(normalized_uri) and os.path.exists(normalized_uri):
        return normalized_uri

    if normalized_uri and not _is_windows_absolute_path(normalized_uri):
        for variant in _feature_uri_variants(normalized_uri):
            candidate = os.path.join(repo_root, variant)
            if os.path.isfile(candidate):
                return candidate
        candidate = os.path.join(repo_root, normalized_uri)
        if os.path.isfile(candidate):
            return candidate

    basename = os.path.basename(normalized_uri or uri)
    preferred_suffixes = _feature_uri_variants(normalized_uri)
    matches: list[tuple[tuple[int, int, int, int, str], str]] = []
    for root, _dirs, files in os.walk(repo_root):
        if basename in files:
            candidate = os.path.join(root, basename)
            rel_candidate = os.path.relpath(candidate, repo_root).replace(os.sep, "/")
            base_rank = _feature_path_rank(rel_candidate)
            preferred_index = next(
                (
                    idx
                    for idx, suffix in enumerate(preferred_suffixes)
                    if rel_candidate == suffix or rel_candidate.endswith("/" + suffix)
                ),
                None,
            )
            if preferred_index is not None:
                matches.append((((0, preferred_index) + base_rank), candidate))
                continue
            matches.append((((1, len(preferred_suffixes)) + base_rank), candidate))

    if not matches:
        return None

    matches.sort(key=lambda item: item[0])
    return matches[0][1]


# ---------------------------------------------------------------------------
# Repo cache
# ---------------------------------------------------------------------------

def copy_repos_to_cache(configs: list[dict], cache_dir: str) -> dict[str, str]:
    """
    Copy each unique repository to cache_dir/<repo_name> (once only).

    Returns a mapping: original normalized_repo_path -> cached path.
    Skips repos that already exist in the cache (idempotent).
    """
    os.makedirs(cache_dir, exist_ok=True)
    path_map: dict[str, str] = {}

    seen_repos: set[str] = set()
    for config in configs:
        src = config.get("normalized_repo_path", "")
        if not src or src in seen_repos:
            continue
        seen_repos.add(src)

        repo_name = os.path.basename(src.rstrip("/\\"))
        dest = os.path.join(cache_dir, "original", repo_name)

        if os.path.exists(dest):
            print(f"  [CACHE] '{repo_name}' already cached, skipping copy.")
            removed = prune_unwanted_directories(dest)
            if removed:
                print(f"  [CACHE] Removed {removed} 'node_modules' directorie(s) from cached repo.")
        else:
            if not os.path.exists(src):
                print(f"  [WARN] Source repo not found, cannot cache: {src}", file=sys.stderr)
                path_map[src] = src  # fallback to original
                continue
            print(f"  [CACHE] Copying '{repo_name}' → {dest} ...")
            skipped: list[str] = []

            def _safe_copy(src_file: str, dst_file: str, *, follow_symlinks: bool = True) -> str:
                try:
                    return shutil.copy2(src_file, dst_file, follow_symlinks=follow_symlinks)
                except PermissionError:
                    skipped.append(src_file)
                    return dst_file

            shutil.copytree(
                src,
                dest,
                symlinks=True,
                copy_function=_safe_copy,
                ignore=_ignore_unwanted_entries,
            )

            if skipped:
                print(f"  [WARN] {len(skipped)} file(s) skipped due to permission errors:", file=sys.stderr)
                for f in skipped:
                    print(f"         {f}", file=sys.stderr)
            print(f"  [CACHE] Done.")

        path_map[src] = dest

    return path_map


# ---------------------------------------------------------------------------
# Feature content extraction
# ---------------------------------------------------------------------------

def extract_scenario_content(
    feature_content: str,
    scenario_name: str,
    scenario_line: Optional[int] = None,
    example_row: Optional[dict] = None,
    rendered_scenario_name: Optional[str] = None,
    steps: Optional[list[dict]] = None,
    feature_name: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Optional[str]:
    """
    Extract a self-contained snippet from a .feature file.

    Output structure:
      1. Feature header (Feature: ... + description)
      2. Background block (always included when present, even if empty)
      3. The target scenario only (one scenario per dataset entry)

    Falls back to a reconstructed single-scenario snippet if the original block
    cannot be located safely.
    """
    if not feature_content:
        if steps:
            reconstructed_feature_name = feature_name or "Recovered Feature"
            reconstructed_scenario_name = rendered_scenario_name or scenario_name or "Recovered Scenario"
            parts: list[str] = [f"Feature: {reconstructed_feature_name}", ""]
            if tags:
                parts.append(f"  {' '.join(tags)}")
            parts.append(f"  Scenario: {reconstructed_scenario_name}")
            for step in steps:
                keyword = step.get("keyword", "").strip() or "*"
                name = step.get("name", "")
                parts.append(f"    {keyword} {name}".rstrip())
                for row in step.get("rows", []) or []:
                    cells = [str(cell) for cell in row.get("cells", [])]
                    parts.append("      | " + " | ".join(cells) + " |")
            return "\n".join(parts)
        return feature_content

    lines = feature_content.splitlines()
    n = len(lines)

    def _normalise(text: str) -> str:
        return re.sub(r"\s+", " ", text.strip()).lower()

    def _docstring_delimiter(stripped: str) -> Optional[str]:
        if stripped.startswith('"""'):
            return '"""'
        if stripped.startswith("```"):
            return "```"
        return None

    def _block_end(start: int) -> int:
        """Line index where the block starting at `start` ends (exclusive)."""
        active_docstring: Optional[str] = None
        for i in range(start + 1, n):
            stripped = lines[i].strip()
            if active_docstring:
                if stripped.startswith(active_docstring):
                    active_docstring = None
                continue
            delimiter = _docstring_delimiter(stripped)
            if delimiter:
                active_docstring = delimiter
                continue
            if stripped and _FEATURE_BLOCK_BOUNDARY_RE.match(stripped):
                return i
        return n

    def _tag_start(scenario_line: int) -> int:
        """Walk back to include any @tag lines immediately above the scenario."""
        ts = scenario_line
        while ts > 0 and lines[ts - 1].strip().startswith("@"):
            ts -= 1
        return ts

    def _parse_table_cells(line: str) -> list[str]:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            return []
        return [cell.strip() for cell in stripped.strip("|").split("|")]

    def _example_row_values(row: Optional[dict]) -> list[str]:
        if not row:
            return []
        return [
            str(value)
            for key, value in row.items()
            if not str(key).startswith("__")
        ]

    def _render_reconstructed_scenario() -> Optional[str]:
        if not steps:
            return None

        reconstructed_feature_name = feature_name or "Recovered Feature"
        reconstructed_scenario_name = rendered_scenario_name or scenario_name or "Recovered Scenario"
        parts: list[str] = feature_header_lines[:] if feature_header_lines else [
            f"Feature: {reconstructed_feature_name}"
        ]

        if background_lines:
            while parts and not parts[-1].strip():
                parts.pop()
            parts.append("")
            parts.extend(background_lines)

        while parts and not parts[-1].strip():
            parts.pop()
        parts.append("")

        if tags:
            parts.append(f"  {' '.join(tags)}")
        parts.append(f"  Scenario: {reconstructed_scenario_name}")

        for step in steps:
            keyword = step.get("keyword", "").strip() or "*"
            name = step.get("name", "")
            parts.append(f"    {keyword} {name}".rstrip())

            for row in step.get("rows", []) or []:
                cells = [
                    str(cell)
                    for cell in row.get("cells", [])
                ]
                parts.append("      | " + " | ".join(cells) + " |")

            doc_string = step.get("doc_string") or step.get("docString")
            if isinstance(doc_string, dict):
                doc_value = doc_string.get("value", "")
            else:
                doc_value = doc_string or ""
            if doc_value:
                parts.append('      """')
                parts.extend(f"      {line}" if line else "" for line in doc_value.splitlines())
                parts.append('      """')

        return "\n".join(parts)

    def _select_outline_block(
        tag_start_line: int,
        scenario_start_line: int,
        block_end_line: int,
    ) -> Optional[list[str]]:
        block_lines = lines[tag_start_line:block_end_line]
        first_examples_line = next(
            (i for i in range(scenario_start_line, block_end_line) if re.match(r"\s*Examples:", lines[i])),
            None,
        )
        if first_examples_line is None:
            return block_lines

        selected_row_line = None
        if (
            scenario_line is not None
            and scenario_start_line <= scenario_line - 1 < block_end_line
            and lines[scenario_line - 1].strip().startswith("|")
        ):
            selected_row_line = scenario_line - 1
        else:
            target_values = _example_row_values(example_row)
            if target_values:
                for i in range(first_examples_line + 1, block_end_line):
                    if _parse_table_cells(lines[i]) == target_values:
                        selected_row_line = i
                        break

        if selected_row_line is None:
            return None

        examples_line = next(
            (i for i in range(selected_row_line, first_examples_line - 1, -1) if re.match(r"\s*Examples:", lines[i])),
            None,
        )
        if examples_line is None:
            return None

        examples_start = examples_line
        while examples_start > scenario_start_line and lines[examples_start - 1].strip().startswith("@"):
            examples_start -= 1

        header_line = next(
            (i for i in range(examples_line + 1, selected_row_line) if lines[i].strip().startswith("|")),
            None,
        )
        if header_line is None:
            return None

        selected_block = block_lines[: first_examples_line - tag_start_line]
        while selected_block and not selected_block[-1].strip():
            selected_block.pop()
        selected_block.append("")
        selected_block.extend(lines[examples_start:examples_line + 1])
        selected_block.append(lines[header_line])
        selected_block.append(lines[selected_row_line])
        return selected_block

    # ── 1. Feature header ────────────────────────────────────────────────────
    feature_line = next(
        (i for i, line in enumerate(lines) if re.match(r"\s*Feature:", line)),
        None,
    )
    if feature_line is None:
        feature_header_start = 0
        feature_header_end = _block_end(0) if lines else 0
    else:
        feature_header_start = feature_line
        while feature_header_start > 0:
            previous = lines[feature_header_start - 1].strip()
            if previous.startswith("@") or not previous:
                feature_header_start -= 1
                continue
            break
        feature_header_end = _block_end(feature_line)
    feature_header_lines = lines[feature_header_start:feature_header_end]

    # ── 2. Locate Background block (included always when present, even if empty) ──
    background_lines: list[str] = []
    for i in range(feature_header_end, n):
        if re.match(r"\s*Background:", lines[i]):
            background_lines = lines[i:_block_end(i)]
            break

    # ── 3. Find the target scenario block ────────────────────────────────────
    target = _normalise(scenario_name)
    target_block: Optional[tuple[int, int, int]] = None  # (tag_start, scenario_start, end)
    line_only_block: Optional[tuple[int, int, int]] = None
    name_only_block: Optional[tuple[int, int, int]] = None

    i = feature_header_end
    active_docstring: Optional[str] = None
    while i < n:
        stripped = lines[i].strip()
        if active_docstring:
            if stripped.startswith(active_docstring):
                active_docstring = None
            i += 1
            continue
        delimiter = _docstring_delimiter(stripped)
        if delimiter:
            active_docstring = delimiter
            i += 1
            continue
        if re.match(r"^(Scenario:|Scenario Outline:)", stripped):
            name = re.sub(r"^(Scenario Outline:|Scenario:)\s*", "", stripped)
            name_matches = _normalise(name) in target or target in _normalise(name)
            line_matches = scenario_line is not None and i + 1 <= scenario_line <= _block_end(i)
            if name_matches and line_matches:
                ts = _tag_start(i)
                end = _block_end(i)
                target_block = (ts, i, end)
                break
            if line_matches and line_only_block is None:
                ts = _tag_start(i)
                end = _block_end(i)
                line_only_block = (ts, i, end)
            if name_matches and name_only_block is None:
                ts = _tag_start(i)
                end = _block_end(i)
                name_only_block = (ts, i, end)
            i = _block_end(i)
        else:
            i += 1

    if target_block is None:
        target_block = line_only_block or name_only_block

    if target_block is None:
        return _render_reconstructed_scenario()

    # ── 4. Assemble ──────────────────────────────────────────────────────────
    parts: list[str] = []
    parts.extend(feature_header_lines)

    if background_lines:
        while parts and not parts[-1].strip():
            parts.pop()
        parts.append("")
        parts.extend(background_lines)

    ts, scenario_start, end = target_block
    block = _select_outline_block(ts, scenario_start, end) or lines[ts:end]
    while block and not block[-1].strip():
        block.pop()
    parts.append("")
    parts.extend(block)

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Coverage / system-code extraction
# ---------------------------------------------------------------------------

def extract_system_code_files(
    step_def_files: list[str],
    repo_root: str,
    language: str,
) -> list[dict]:
    """
    Statically analyse imports/requires in step definition files
    to find production (system) code files.
    """
    visited: set[str] = set()
    result: list[dict] = []

    for sdf in step_def_files:
        if not sdf:
            continue
        content = read_file_safe(sdf)
        if not content:
            continue
        imports = _extract_imports(content, sdf, repo_root, language)
        for imp_path in imports:
            if imp_path in visited:
                continue
            visited.add(imp_path)
            imp_content = read_file_safe(imp_path)
            if imp_content:
                result.append({
                    "name": os.path.basename(imp_path),
                    "path": os.path.relpath(imp_path, repo_root),
                    "content": imp_content,
                })
    return result


# Packages that belong to well-known external libraries — skip resolving these
# to avoid expensive filesystem walks for files that will never be found.
_EXTERNAL_JAVA_PREFIXES = (
    "java.", "javax.", "jakarta.",
    "org.junit", "org.hamcrest", "org.mockito", "org.assertj",
    "org.springframework", "org.hibernate", "org.slf4j", "org.apache",
    "org.testng", "org.openqa", "org.seleniumhq",
    "io.cucumber", "io.restassured", "io.qameta",
    "com.fasterxml", "com.google", "com.amazonaws", "com.azure",
    "net.minidev", "net.bytebuddy",
    "ch.qos",
)


# Ruby directories that typically contain autoloaded application code
_RUBY_AUTOLOAD_DIRS = (
    "app/models",
    "app/controllers",
    "app/helpers",
    "app/services",
    "app/mailers",
    "app/jobs",
    "app/workers",
    "app/lib",
    "lib",
    "app",
)

# Well-known Ruby/Rails constants that are part of stdlib or gems — skip these
_RUBY_EXTERNAL_CONSTANTS = frozenset({
    "ActionMailer", "ActionController", "ActionView", "ActionDispatch",
    "ActiveRecord", "ActiveModel", "ActiveSupport", "ActiveJob", "ActiveStorage",
    "ApplicationRecord", "ApplicationController", "ApplicationMailer",
    "Capybara", "Nokogiri", "RSpec", "Cucumber", "FactoryBot", "Faker",
    "Rails", "Rack", "Bundler", "Gem", "RubyVM",
    "String", "Integer", "Float", "Array", "Hash", "Symbol", "Numeric",
    "NilClass", "TrueClass", "FalseClass", "IO", "File", "Dir", "Pathname",
    "Time", "Date", "DateTime", "Range", "Regexp", "Proc", "Method",
    "Struct", "Module", "Class", "Object", "BasicObject", "Kernel",
    "StandardError", "RuntimeError", "Exception", "ArgumentError",
    "TypeError", "NoMethodError", "NameError", "LoadError",
})


def _resolve_ruby_constants(content: str, repo_root: str) -> list[str]:
    """
    Extract CamelCase constants from Ruby step definition content and resolve
    them to source files in the repo (Rails autoload convention).

    Strategy:
      1. Extract all CamelCase identifiers (e.g. Organisation, User, BaseOrganisation)
      2. Skip known external/stdlib constants
      3. Convert CamelCase → snake_case filename (Organisation → organisation.rb)
      4. Search autoload dirs first, then walk entire repo as fallback
    """
    # Match CamelCase identifiers — at least 2 chars, starts with uppercase
    constant_names = set(re.findall(r"\b([A-Z][a-zA-Z0-9]{1,}(?:::[A-Z][a-zA-Z0-9]*)*)\b", content))
    constant_names -= _RUBY_EXTERNAL_CONSTANTS

    results: list[str] = []
    seen: set[str] = set()

    for const in constant_names:
        # Handle namespaced constants: Foo::Bar → foo/bar.rb
        parts = const.split("::")
        snake_parts = [re.sub(r"(?<!^)(?=[A-Z])", "_", p).lower() for p in parts]
        filename = "/".join(snake_parts) + ".rb"
        basename = snake_parts[-1] + ".rb"

        found: Optional[str] = None

        # 1. Try autoload dirs with full path
        for autoload_dir in _RUBY_AUTOLOAD_DIRS:
            candidate = os.path.join(repo_root, autoload_dir, filename)
            if os.path.exists(candidate):
                found = candidate
                break

        # 2. Fallback: walk repo for basename
        if not found:
            for dirpath, _dirs, files in os.walk(repo_root):
                if basename in files:
                    found = os.path.join(dirpath, basename)
                    break

        if found and found not in seen:
            seen.add(found)
            results.append(found)

    return results


def _extract_imports(content: str, source_file: str, repo_root: str, language: str) -> list[str]:
    """Extract local import/require paths from a source file."""
    source_dir = os.path.dirname(source_file)
    candidates: list[str] = []

    if language in ("nodejs", "javascript", "typescript"):
        # Matches require('./x'), require("../x"), require(`./x`),
        # and: import ... from './x' / "../x" / `./x`
        # Captures any relative path starting with ./ or ../
        patterns = [
            r"""require\s*\(\s*['"`](\.{1,2}/[^'"`\s]+)['"`]\s*\)""",
            r"""from\s+['"`](\.{1,2}/[^'"`\s]+)['"`]""",
        ]
    elif language == "ruby":
        patterns = [
            r"""require_relative\s+['"]([^'"]+)['"]""",
            r"""require\s+['"]([^'"]+)['"]""",
        ]
        # Additionally extract Ruby constants (CamelCase identifiers) used in the file.
        # These map to autoloaded model/lib files in Rails-style projects.
        # We handle them separately after the loop via _extract_ruby_constants.
    elif language == "java":
        patterns = [
            r"""import\s+([\w.]+);""",
        ]
    else:
        patterns = []

    for pat in patterns:
        for match in re.finditer(pat, content):
            raw = match.group(1)
            # Skip known external/stdlib packages — they won't exist in the repo
            if language == "java" and any(raw.startswith(p) for p in _EXTERNAL_JAVA_PREFIXES):
                continue
            resolved = _resolve_import(raw, source_dir, repo_root, language)
            if resolved:
                candidates.append(resolved)

    # Ruby autoload: find files for CamelCase constants used in the step definitions
    if language == "ruby":
        for const_path in _resolve_ruby_constants(content, repo_root):
            if const_path not in candidates:
                candidates.append(const_path)

    return candidates


def _resolve_import(raw: str, source_dir: str, repo_root: str, language: str) -> Optional[str]:
    if language == "java":
        rel = raw.replace(".", "/")
        # 1. Try all common source roots explicitly
        source_roots = [
            "src/main/java",
            "src/main/kotlin",
            "src/test/java",
            "src/test/kotlin",
            "src/java",
            "src/kotlin",
            "java",
            "main",
        ]
        for base in source_roots:
            for ext in (".java", ".kt"):
                p = os.path.join(repo_root, base, rel + ext)
                if os.path.exists(p):
                    return p

        # 2. Fallback: walk the repo for <ClassName>.java/.kt
        class_name = raw.split(".")[-1]
        for ext in (".java", ".kt"):
            filename = class_name + ext
            for dirpath, _dirs, files in os.walk(repo_root):
                if filename in files:
                    return os.path.join(dirpath, filename)

        return None

    # JS/TS/Ruby relative imports
    extensions = {
        "nodejs": [".ts", ".js", ".mjs", "/index.ts", "/index.js"],
        "typescript": [".ts", ".js", "/index.ts"],
        "javascript": [".js", ".mjs", "/index.js"],
        "ruby": [".rb", ""],
    }
    exts = extensions.get(language, [""])

    base = os.path.normpath(os.path.join(source_dir, raw))
    if os.path.exists(base):
        return base
    for ext in exts:
        p = base + ext
        if os.path.exists(p):
            return p
    return None

# Scenario Outline interpolation
# ---------------------------------------------------------------------------

def interpolate_outline(text: str, row: dict) -> str:
    """Replace <placeholder> tokens with values from the examples row."""
    for key, value in row.items():
        text = text.replace(f"<{key}>", str(value))
    return text


def extract_examples_rows(element: dict) -> list[dict]:
    """
    Extract rows from a Scenario Outline's Examples table.
    Returns list of {header: value} dicts.
    """
    rows = []
    for example in element.get("examples", []):
        headers = [c.get("value", "") for c in example.get("tableHeader", {}).get("cells", [])]
        for row in example.get("tableBody", []):
            cells = [c.get("value", "") for c in row.get("cells", [])]
            row_data = dict(zip(headers, cells))
            if "line" in row:
                row_data["__line__"] = row.get("line")
            rows.append(row_data)
    return rows


def _step_keyword(step: dict) -> str:
    """Return the normalized visible keyword for a Cucumber step."""
    return str(step.get("keyword", "")).strip() or "*"


def _is_meaningful_step(step: dict) -> bool:
    """True when the report step is a Given/When/Then/And/But/* step."""
    return _step_keyword(step).lower() in _VALID_STEP_KEYWORDS


def _step_definition_entry(
    abs_path: str,
    repo_root: str,
    content: str,
) -> dict:
    """Build the dataset representation for one source step definition file."""
    return {
        "name": os.path.basename(abs_path),
        "path": os.path.relpath(abs_path, repo_root).replace(os.sep, "/"),
        "content": content,
    }


def _collect_step_definition_context(
    step_records: list[dict],
    repo_root: str,
) -> tuple[list[dict], list[dict]]:
    """
    Collect unique step definition files plus a per-step mapping structure.

    `step_records` must contain objects shaped like:
      {"source": "background"|"scenario", "step": <report step dict>}
    """
    step_def_file_map: dict[str, str] = {}
    step_definition_matches: list[dict] = []

    for index, record in enumerate(step_records, start=1):
        step = record.get("step", {}) if isinstance(record, dict) else {}
        source = record.get("source", "scenario") if isinstance(record, dict) else "scenario"
        location = str(step.get("match", {}).get("location", "") or "")
        abs_path = resolve_step_definition_file(location, repo_root) if location else None
        rel_path = ""
        name = ""

        if abs_path:
            rel_path = os.path.relpath(abs_path, repo_root).replace(os.sep, "/")
            name = os.path.basename(abs_path)
            if abs_path not in step_def_file_map:
                content = read_file_safe(abs_path)
                if content is not None:
                    step_def_file_map[abs_path] = content

        step_definition_matches.append(
            {
                "step_order": index,
                "step_source": source,
                "step_keyword": _step_keyword(step),
                "step_text": str(step.get("name", "") or ""),
                "match_location": location,
                "step_definition": (
                    {
                        "name": name,
                        "path": rel_path,
                    }
                    if rel_path
                    else None
                ),
            }
        )

    step_definitions_files = [
        _step_definition_entry(abs_path, repo_root, content)
        for abs_path, content in step_def_file_map.items()
    ]
    return step_definitions_files, step_definition_matches


# ---------------------------------------------------------------------------
# Core processing
# ---------------------------------------------------------------------------

def process_report(
    report_path: str,
    repo_root: str,
    language: str,
    step_def_dirs: Optional[list[str]] = None,
    test_dir_patterns: Optional[list[str]] = None,
) -> list[dict]:
    """
    Parse a single Cucumber JSON report and return a list of dataset entries,
    one per scenario (or one per example row for Scenario Outlines).
    """
    report_data = json.loads(Path(report_path).read_text(encoding="utf-8"))

    dataset: list[dict] = []

    for feature in report_data:
        feature_uri = feature.get("uri", "")
        feature_file_path = resolve_feature_file(feature_uri, repo_root)
        if should_skip_feature(feature_uri, feature_file_path):
            print(f"  [SKIP] Ignoring generated feature file: {feature_uri or feature_file_path}")
            continue
        feature_dataset_path = canonical_feature_file_path(feature_uri, feature_file_path, repo_root)
        feature_content = read_file_safe(feature_file_path) if feature_file_path else None
        feature_name = feature.get("name", feature_uri)
        active_background_steps = []

        for element in feature.get("elements", []):
            el_type = element.get("type", "scenario")
            el_keyword = element.get("keyword", "").strip().lower()
            if el_type == "background":
                active_background_steps = [
                    step
                    for step in element.get("steps", [])
                    if _is_meaningful_step(step)
                ]
                continue

            scenario_name = element.get("name", "")
            scenario_line = element.get("line")
            steps = element.get("steps", [])
            background_steps = list(active_background_steps)

            # Skip scenarios with no meaningful steps (Given/When/Then/And/But)
            _meaningful_steps = [s for s in steps if _is_meaningful_step(s)]
            if not _meaningful_steps:
                continue
            tags = [t.get("name", "") for t in element.get("tags", [])]

            step_records = [
                {"source": "background", "step": step}
                for step in background_steps
            ] + [
                {"source": "scenario", "step": step}
                for step in steps
            ]
            step_def_files_entry, step_definition_matches = _collect_step_definition_context(
                step_records,
                repo_root,
            )

            # System code files: statically follow imports from step definitions
            system_code_files = extract_system_code_files(
                [
                    os.path.join(repo_root, step_def["path"])
                    for step_def in step_def_files_entry
                ],
                repo_root,
                language,
            )

            # Handle Scenario Outline vs regular Scenario
            is_outline = (
                el_type == "scenario_outline"
                or el_keyword == "scenario outline"
                or "<" in scenario_name
            )

            if is_outline:
                rows = extract_examples_rows(element)
                if not rows:
                    # No structured examples found — treat as single scenario
                    rows = [{}]

                for row in rows:
                    row_line = row.get("__line__") if isinstance(row, dict) else None
                    interpolated_name = interpolate_outline(scenario_name, row)
                    interpolated_background_steps = [
                        {
                            **step,
                            "name": interpolate_outline(step.get("name", ""), row),
                        }
                        for step in background_steps
                    ]
                    interpolated_steps = [
                        {
                            **step,
                            "name": interpolate_outline(step.get("name", ""), row),
                        }
                        for step in steps
                    ]
                    scenario_feature_content = extract_scenario_content(
                        feature_content,
                        scenario_name,
                        scenario_line=row_line or scenario_line,
                        example_row=row,
                        rendered_scenario_name=interpolated_name,
                        steps=interpolated_steps,
                        feature_name=feature_name,
                        tags=tags,
                    )
                    if not scenario_has_given_or_when_context(interpolated_steps, scenario_feature_content):
                        print(
                            f"  [SKIP] Scenario without Given/When context: "
                            f"{interpolated_name} ({feature_file_path or feature_uri})"
                        )
                        continue

                    interpolated_step_records = [
                        {"source": "background", "step": step}
                        for step in interpolated_background_steps
                    ] + [
                        {"source": "scenario", "step": step}
                        for step in interpolated_steps
                    ]
                    _, interpolated_step_definition_matches = _collect_step_definition_context(
                        interpolated_step_records,
                        repo_root,
                    )

                    dataset.append(_build_entry(
                        feature_name=feature_name,
                        feature_file_path=feature_dataset_path,
                        feature_content=scenario_feature_content,
                        scenario_name=interpolated_name,
                        scenario_type="scenario_outline_example",
                        tags=tags,
                        steps=interpolated_steps,
                        example_row=row,
                        step_def_files=step_def_files_entry,
                        step_definition_matches=interpolated_step_definition_matches,
                        system_code_files=system_code_files,
                        repository=os.path.basename(repo_root),
                        language=language,
                        repo_path=repo_root,
                    ))
            else:
                scenario_feature_content = extract_scenario_content(
                    feature_content,
                    scenario_name,
                    scenario_line=scenario_line,
                    rendered_scenario_name=scenario_name,
                    steps=steps,
                    feature_name=feature_name,
                    tags=tags,
                )
                if not scenario_has_given_or_when_context(steps, scenario_feature_content):
                    print(
                        f"  [SKIP] Scenario without Given/When context: "
                        f"{scenario_name} ({feature_file_path or feature_uri})"
                    )
                    continue

                dataset.append(_build_entry(
                    feature_name=feature_name,
                    feature_file_path=feature_dataset_path,
                    feature_content=scenario_feature_content,
                    scenario_name=scenario_name,
                    scenario_type="scenario",
                    tags=tags,
                    steps=steps,
                    example_row=None,
                    step_def_files=step_def_files_entry,
                    step_definition_matches=step_definition_matches,
                    system_code_files=system_code_files,
                    repository=os.path.basename(repo_root),
                    language=language,
                    repo_path=repo_root,
                ))

    return dataset


def deduplicate_entries(entries: list[dict]) -> tuple[list[dict], int]:
    """
    Remove duplicate snapshot inputs within the same repository.

    The dataset must not contain two entries for the same repo that generate the
    exact same `.feature` file content at the same final path.
    """
    unique_entries: list[dict] = []
    seen_keys: set[tuple[str, str, str]] = set()
    removed = 0

    for entry in entries:
        feature_file = str(entry.get("feature_file", "")).replace("\\", "/")
        feature_content = (entry.get("feature_content") or "").replace("\r\n", "\n").strip()
        content_hash = hashlib.sha1(feature_content.encode("utf-8")).hexdigest()
        key = (
            entry.get("repository", ""),
            feature_file,
            content_hash,
        )
        if key in seen_keys:
            removed += 1
            continue
        seen_keys.add(key)
        unique_entries.append(entry)

    return unique_entries, removed


def scenario_status(steps: list[dict]) -> str:
    """
    Derive overall scenario status from its steps.
    Returns 'passed', 'failed', or 'skipped'.
    A scenario passes only when ALL steps pass.
    """
    statuses = {s.get("result", {}).get("status", "unknown") for s in steps}
    if "failed" in statuses:
        return "failed"
    if statuses <= {"passed"}:
        return "passed"
    return "skipped"


def _build_entry(
    feature_name: str,
    feature_file_path: str,
    feature_content: Optional[str],
    scenario_name: str,
    scenario_type: str,
    tags: list[str],
    steps: list[dict],
    example_row: Optional[dict],
    step_def_files: list[dict],
    step_definition_matches: list[dict],
    system_code_files: list[dict],
    repository: str,
    language: str,
    repo_path: str = "",
) -> dict:
    """Build a single dataset entry."""
    step_def_files_primary = step_def_files[0] if step_def_files else {}

    return {
        # "status": scenario_status(steps),      # disabled — uncomment to restore
        "_status": scenario_status(steps),  # internal only — used for filtering, not written to output
        "repository": repository,
        "repo_path": repo_path,
        "language": language,
        "feature_file": feature_file_path,
        "feature_content": feature_content,
        "scenario_name": scenario_name,
        # "scenario_type": scenario_type,        # disabled
        # "tags": tags,                          # disabled
        # "steps": [                             # disabled
        #     {
        #         "keyword": s.get("keyword", "").strip(),
        #         "name": s.get("name", ""),
        #         "result": s.get("result", {}).get("status", "unknown"),
        #     }
        #     for s in steps
        #     if s.get("keyword", "").strip().lower() not in ("before", "after")
        # ],
        # "example_row": example_row,            # disabled
        # Primary step definitions file (convenience shortcut)
        # "step_definitions_file": step_def_files_primary.get("path"),       # disabled
        # "step_definitions_content": step_def_files_primary.get("content"),  # disabled
        # All step definition files referenced (in case steps span multiple files)
        "step_definitions_files": step_def_files,
        "step_definition_matches": step_definition_matches,
        "system_code_files": system_code_files,
        "snapshot_step_definition_file": None,
    }


def _normalize_repo_relative_path(path_value: str) -> str:
    """Normalize repo-relative paths using forward slashes."""
    normalized = os.path.normpath(str(path_value or "")).replace("\\", "/")
    if normalized == ".":
        return ""
    return normalized[2:] if normalized.startswith("./") else normalized


def _ensure_relative_reference(path_value: str) -> str:
    """Ensure module-like relative references keep an explicit ./ or ../ prefix."""
    normalized = _normalize_repo_relative_path(path_value)
    if not normalized:
        return "."
    return normalized if normalized.startswith((".", "..")) else f"./{normalized}"


def _relocate_relative_reference(raw_path: str, source_rel_path: str, target_rel_path: str) -> str:
    """Rewrite a relative import/require path after moving code into `target_rel_path`."""
    source_dir = os.path.dirname(_normalize_repo_relative_path(source_rel_path)) or "."
    target_dir = os.path.dirname(_normalize_repo_relative_path(target_rel_path)) or "."
    relocated = os.path.relpath(
        os.path.normpath(os.path.join(source_dir, raw_path)),
        target_dir,
    ).replace(os.sep, "/")
    return _ensure_relative_reference(relocated)


def _rewrite_relative_module_references(
    content: str,
    source_rel_path: str,
    target_rel_path: str,
    language: str,
) -> str:
    """Adjust relative import/require paths after merging step-definition files."""
    if not content:
        return content

    rewritten = content

    if language in ("nodejs", "javascript", "typescript"):
        def _replace_relative(match: re.Match) -> str:
            quote = match.group("quote")
            raw_path = match.group("path")
            relocated = _relocate_relative_reference(raw_path, source_rel_path, target_rel_path)
            return match.group("prefix") + quote + relocated + quote + match.group("suffix")

        patterns = [
            re.compile(
                r"(?P<prefix>from\s+)(?P<quote>['\"`])(?P<path>\.{1,2}/[^'\"`\s]+)(?P=quote)(?P<suffix>)"
            ),
            re.compile(
                r"(?P<prefix>import\s+)(?P<quote>['\"`])(?P<path>\.{1,2}/[^'\"`\s]+)(?P=quote)(?P<suffix>)"
            ),
            re.compile(
                r"(?P<prefix>require\s*\(\s*)(?P<quote>['\"`])(?P<path>\.{1,2}/[^'\"`\s]+)(?P=quote)(?P<suffix>\s*\))"
            ),
        ]
        for pattern in patterns:
            rewritten = pattern.sub(_replace_relative, rewritten)
        return rewritten

    if language == "ruby":
        def _replace_require_relative(match: re.Match) -> str:
            quote = match.group("quote")
            raw_path = match.group("path")
            relocated = _relocate_relative_reference(raw_path, source_rel_path, target_rel_path)
            return f"require_relative {quote}{relocated}{quote}"

        def _replace_require(match: re.Match) -> str:
            quote = match.group("quote")
            raw_path = match.group("path")
            relocated = _relocate_relative_reference(raw_path, source_rel_path, target_rel_path)
            return f"require {quote}{relocated}{quote}"

        rewritten = re.sub(
            r"require_relative\s+(?P<quote>['\"])(?P<path>[^'\"]+)(?P=quote)",
            _replace_require_relative,
            rewritten,
        )
        rewritten = re.sub(
            r"require\s+(?P<quote>['\"])(?P<path>\.{1,2}/[^'\"]+)(?P=quote)",
            _replace_require,
            rewritten,
        )
        return rewritten

    return rewritten


def _strip_shebang(content: str) -> str:
    """Remove a Unix shebang when present so merged files stay valid source files."""
    if content.startswith("#!"):
        _first, _sep, rest = content.partition("\n")
        return rest
    return content


def _indent_text(text: str, prefix: str) -> str:
    """Indent non-empty lines with a fixed prefix."""
    return "\n".join((prefix + line) if line else line for line in text.splitlines())


def _split_js_esm_imports(content: str) -> tuple[list[str], str]:
    """
    Extract top-level ESM imports from the beginning of a JS/TS module.

    Any remaining code is kept in the body so each original file can be wrapped
    in its own block, avoiding local-name collisions after merging.
    """
    lines = content.splitlines(keepends=True)
    imports: list[str] = []
    i = 0

    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("//"):
            i += 1
            continue
        if stripped.startswith("/*"):
            i += 1
            while i < len(lines) and "*/" not in lines[i - 1]:
                i += 1
            continue
        if stripped.startswith("import "):
            statement = [lines[i]]
            i += 1
            while i < len(lines) and ";" not in statement[-1]:
                statement.append(lines[i])
                i += 1
            imports.append("".join(statement).strip())
            continue
        break

    return imports, "".join(lines[i:])


def _split_js_named_specifiers(raw_specifiers: str) -> list[str]:
    """Split the contents of `{ ... }` from a JS import into individual specifiers."""
    return [spec.strip() for spec in raw_specifiers.split(",") if spec.strip()]


def _js_local_binding_name(raw_specifier: str) -> str:
    """Infer the local binding introduced by a JS named import specifier."""
    cleaned = re.sub(r"^\s*type\s+", "", raw_specifier.strip())
    if " as " in cleaned:
        return cleaned.rsplit(" as ", 1)[-1].strip()
    parts = cleaned.split()
    return parts[-1].strip() if parts else ""


def _parse_js_import_statement(statement: str) -> Optional[dict]:
    """Parse the common import forms used by JS/TS step definition files."""
    side_effect = re.match(
        r"^\s*import\s+(?P<quote>['\"])(?P<source>[^'\"]+)(?P=quote)\s*;?\s*$",
        statement,
        flags=re.DOTALL,
    )
    if side_effect:
        return {"kind": "side_effect", "source": side_effect.group("source")}

    clause_match = re.match(
        r"^\s*import\s+(?P<clause>.+?)\s+from\s+(?P<quote>['\"])(?P<source>[^'\"]+)(?P=quote)\s*;?\s*$",
        statement,
        flags=re.DOTALL,
    )
    if not clause_match:
        return None

    source = clause_match.group("source")
    clause = re.sub(r"\s+", " ", clause_match.group("clause").strip())

    if clause.startswith("{") and clause.endswith("}"):
        return {
            "kind": "named",
            "source": source,
            "named": _split_js_named_specifiers(clause[1:-1]),
        }

    if clause.startswith("* as "):
        return {
            "kind": "namespace",
            "source": source,
            "namespace": clause[len("* as "):].strip(),
        }

    if "," in clause:
        default_part, remainder = [part.strip() for part in clause.split(",", 1)]
        if remainder.startswith("{") and remainder.endswith("}"):
            return {
                "kind": "default_named",
                "source": source,
                "default": default_part,
                "named": _split_js_named_specifiers(remainder[1:-1]),
            }
        if remainder.startswith("* as "):
            return {
                "kind": "default_namespace",
                "source": source,
                "default": default_part,
                "namespace": remainder[len("* as "):].strip(),
            }
        return None

    if re.match(r"^[A-Za-z_$][\w$]*$", clause):
        return {
            "kind": "default",
            "source": source,
            "default": clause,
        }

    return None


def _merge_js_import_statements(import_statements: list[str]) -> list[str]:
    """Merge compatible ESM import statements, keeping the output deterministic."""
    states: dict[str, dict] = {}
    module_order: list[str] = []
    raw_statements: list[str] = []

    for statement in import_statements:
        rendered = statement.strip()
        if not rendered:
            continue
        parsed = _parse_js_import_statement(rendered)
        if not parsed:
            if rendered not in raw_statements:
                raw_statements.append(rendered)
            continue

        source = parsed["source"]
        if source not in states:
            states[source] = {
                "default": None,
                "namespace": None,
                "named": {},
                "side_effect": False,
                "conflict": False,
                "originals": [],
            }
            module_order.append(source)
        state = states[source]
        state["originals"].append(rendered)

        if parsed["kind"] == "side_effect":
            state["side_effect"] = True
            continue

        default_binding = parsed.get("default")
        if default_binding:
            if state["default"] and state["default"] != default_binding:
                state["conflict"] = True
            else:
                state["default"] = default_binding

        namespace_binding = parsed.get("namespace")
        if namespace_binding:
            if state["named"] or (state["namespace"] and state["namespace"] != namespace_binding):
                state["conflict"] = True
            else:
                state["namespace"] = namespace_binding

        for raw_specifier in parsed.get("named", []):
            local_name = _js_local_binding_name(raw_specifier)
            existing = state["named"].get(local_name)
            if existing and existing != raw_specifier:
                state["conflict"] = True
                continue
            if local_name:
                state["named"][local_name] = raw_specifier

    merged: list[str] = []
    for source in module_order:
        state = states[source]
        if state["conflict"]:
            for original in state["originals"]:
                if original not in merged:
                    merged.append(original)
            continue

        clause_parts: list[str] = []
        if state["default"]:
            clause_parts.append(state["default"])
        if state["namespace"]:
            clause_parts.append(f"* as {state['namespace']}")
        if state["named"]:
            clause_parts.append("{ " + ", ".join(state["named"].values()) + " }")

        if clause_parts:
            merged.append(f"import {', '.join(clause_parts)} from '{source}';")
        elif state["side_effect"]:
            merged.append(f"import '{source}';")

    for raw_statement in raw_statements:
        if raw_statement not in merged:
            merged.append(raw_statement)

    return merged


def _merge_js_like_step_definitions(
    step_def_files: list[dict],
    target_rel_path: str,
    language: str,
    snapshot_slug: str,
) -> str:
    """Merge JS/TS step definitions into one module while isolating each file body."""
    import_statements: list[str] = []
    blocks: list[str] = []

    for step_def in step_def_files:
        source_path = step_def.get("path", "")
        content = _strip_shebang(step_def.get("content", "") or "")
        rewritten = _rewrite_relative_module_references(
            content,
            source_path,
            target_rel_path,
            language,
        )
        file_imports, body = _split_js_esm_imports(rewritten)
        import_statements.extend(file_imports)
        trimmed_body = body.rstrip()
        if not trimmed_body:
            continue
        block = "\n".join(
            [
                "{",
                _indent_text(f"// Source: {source_path}\n\n{trimmed_body}", "  "),
                "}",
            ]
        )
        blocks.append(block)

    del snapshot_slug  # The slug is already encoded in the synthetic file name.
    parts = ["// Snapshot step definitions"]
    merged_imports = _merge_js_import_statements(import_statements)
    if merged_imports:
        parts.extend(merged_imports)
    if blocks:
        if merged_imports:
            parts.append("")
        parts.append("\n\n".join(blocks))
    return "\n".join(parts).rstrip() + "\n"


def _merge_ruby_step_definitions(
    step_def_files: list[dict],
    target_rel_path: str,
    snapshot_slug: str,
) -> str:
    """Merge Ruby step definitions into one file, rewriting require paths when needed."""
    del snapshot_slug  # The slug is already encoded in the synthetic file name.
    parts = ["# Snapshot step definitions"]
    for step_def in step_def_files:
        source_path = step_def.get("path", "")
        content = _strip_shebang(step_def.get("content", "") or "")
        rewritten = _rewrite_relative_module_references(
            content,
            source_path,
            target_rel_path,
            "ruby",
        ).rstrip()
        if not rewritten:
            continue
        parts.extend(
            [
                "",
                f"# Source: {source_path}",
                rewritten,
            ]
        )
    return "\n".join(parts).rstrip() + "\n"


def _split_jvm_source(content: str) -> tuple[Optional[str], list[str], str]:
    """Split Java/Kotlin source into package declaration, imports, and body."""
    package_line: Optional[str] = None
    imports: list[str] = []
    body_lines: list[str] = []

    for line in content.splitlines():
        stripped = line.strip()
        if package_line is None and stripped.startswith("package "):
            package_line = stripped
            continue
        if stripped.startswith("import "):
            imports.append(stripped)
            continue
        body_lines.append(line)

    return package_line, imports, "\n".join(body_lines).strip()


_JVM_TOP_LEVEL_TYPE_RE = re.compile(
    r"\b(?:(?:public|protected|private|abstract|final|sealed|non-sealed|static|strictfp)\s+)*"
    r"(class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)\b(?P<suffix>[^{]*)\{",
    re.MULTILINE,
)
_JVM_STEP_ANNOTATION_RE = re.compile(r"@\s*(Given|When|Then|And|But)\b")
_JVM_CUCUMBER_SUPPORT_ANNOTATION_RE = re.compile(
    r"@\s*(Before|After|BeforeStep|AfterStep|ParameterType|DataTableType|DocStringType|"
    r"DefaultParameterTransformer|DefaultDataTableEntryTransformer|DefaultDataTableCellTransformer)\b"
)


def _mask_jvm_non_code(content: str) -> str:
    """Replace comments and string literals with spaces so brace scanning stays reliable."""
    masked: list[str] = []
    i = 0
    length = len(content)

    while i < length:
        if content.startswith("//", i):
            while i < length and content[i] != "\n":
                masked.append(" ")
                i += 1
            continue
        if content.startswith("/*", i):
            masked.extend("  ")
            i += 2
            while i < length and not content.startswith("*/", i):
                masked.append("\n" if content[i] == "\n" else " ")
                i += 1
            if i < length:
                masked.extend("  ")
                i += 2
            continue
        if content.startswith('"""', i):
            masked.extend("   ")
            i += 3
            while i < length and not content.startswith('"""', i):
                masked.append("\n" if content[i] == "\n" else " ")
                i += 1
            if i < length:
                masked.extend("   ")
                i += 3
            continue
        if content[i] == '"':
            masked.append(" ")
            i += 1
            escaped = False
            while i < length:
                ch = content[i]
                masked.append("\n" if ch == "\n" else " ")
                i += 1
                if escaped:
                    escaped = False
                    continue
                if ch == "\\":
                    escaped = True
                    continue
                if ch == '"':
                    break
            continue
        if content[i] == "'":
            masked.append(" ")
            i += 1
            escaped = False
            while i < length:
                ch = content[i]
                masked.append("\n" if ch == "\n" else " ")
                i += 1
                if escaped:
                    escaped = False
                    continue
                if ch == "\\":
                    escaped = True
                    continue
                if ch == "'":
                    break
            continue

        masked.append(content[i])
        i += 1

    return "".join(masked)


def _brace_depths(masked_content: str) -> list[int]:
    """Return brace depth before each character index."""
    depths: list[int] = []
    depth = 0
    for ch in masked_content:
        depths.append(depth)
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
    return depths


def _find_matching_brace(masked_content: str, open_index: int) -> Optional[int]:
    """Return the index of the closing brace paired with `open_index`."""
    if open_index < 0 or open_index >= len(masked_content) or masked_content[open_index] != "{":
        return None

    depth = 0
    for idx in range(open_index, len(masked_content)):
        ch = masked_content[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx
    return None


def _strip_jvm_package_and_import_lines(content: str) -> str:
    """Drop package/import lines from a source prefix while preserving annotations/comments."""
    kept_lines: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("package ") or stripped.startswith("import "):
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines).strip()


def _extract_jvm_top_level_types(content: str) -> list[dict]:
    """Extract top-level JVM type declarations along with their inner bodies."""
    masked = _mask_jvm_non_code(content)
    depths = _brace_depths(masked)
    cursor = 0
    types: list[dict] = []

    for match in _JVM_TOP_LEVEL_TYPE_RE.finditer(masked):
        start = match.start()
        if start < cursor:
            continue
        if depths[start] != 0:
            continue

        open_index = masked.find("{", start, match.end())
        if open_index == -1:
            continue
        close_index = _find_matching_brace(masked, open_index)
        if close_index is None:
            continue

        prefix = _strip_jvm_package_and_import_lines(content[cursor:start])
        types.append(
            {
                "kind": match.group(1),
                "name": match.group(2),
                "suffix": (match.group("suffix") or "").strip(),
                "class_prefix": prefix,
                "body": content[open_index + 1 : close_index].strip(),
                "body_offset": open_index + 1,
            }
        )
        cursor = close_index + 1

    return types


def _split_jvm_top_level_members(
    body: str,
    *,
    base_offset: int = 0,
    source_content: Optional[str] = None,
) -> list[dict]:
    """Split a class body into top-level members while keeping methods and helpers intact."""
    masked = _mask_jvm_non_code(body)
    members: list[dict] = []
    i = 0
    length = len(masked)

    while i < length:
        while i < length and masked[i].isspace():
            i += 1
        if i >= length:
            break

        start = i
        brace_depth = 0
        paren_depth = 0

        while i < length:
            ch = masked[i]
            if ch == "(":
                paren_depth += 1
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1
            elif ch == "{":
                brace_depth += 1
            elif ch == "}":
                if brace_depth > 0:
                    brace_depth -= 1
                    if brace_depth == 0:
                        i += 1
                        while i < length and masked[i].isspace():
                            i += 1
                        if i < length and masked[i] == ";":
                            i += 1
                        break
            elif ch == ";" and brace_depth == 0 and paren_depth == 0:
                i += 1
                break
            i += 1

        member_text = body[start:i].strip()
        if not member_text:
            continue

        abs_start = base_offset + start
        abs_end = base_offset + i
        start_line = None
        end_line = None
        if source_content is not None:
            start_line = source_content.count("\n", 0, abs_start) + 1
            end_line = source_content.count("\n", 0, max(abs_start, abs_end - 1)) + 1

        members.append(
            {
                "text": member_text,
                "start_line": start_line,
                "end_line": end_line,
            }
        )

    return members


def _parse_match_location_line(match_location: str) -> Optional[int]:
    """Extract a line number from a `path:line` style match location."""
    if not match_location:
        return None
    _prefix, sep, suffix = match_location.rpartition(":")
    if not sep or not suffix.isdigit():
        return None
    return int(suffix)


def _matched_step_definition_lines(entry: dict) -> dict[str, set[int]]:
    """Map step-definition paths to the matched line numbers used by the snapshot scenario."""
    matched_lines: dict[str, set[int]] = {}

    for match in entry.get("step_definition_matches", []):
        if not isinstance(match, dict):
            continue
        step_def = match.get("step_definition")
        source_path = ""
        if isinstance(step_def, dict):
            source_path = _normalize_repo_relative_path(step_def.get("path", ""))
        if not source_path:
            match_location = str(match.get("match_location", "") or "")
            location_prefix, sep, _suffix = match_location.rpartition(":")
            if sep:
                source_path = _normalize_repo_relative_path(location_prefix)
        line_number = _parse_match_location_line(str(match.get("match_location", "") or ""))
        if not source_path or line_number is None:
            continue
        matched_lines.setdefault(source_path, set()).add(line_number)

    return matched_lines


def _is_jvm_step_definition_member(member_text: str) -> bool:
    """Return True when a member is a Cucumber step-definition method."""
    return bool(_JVM_STEP_ANNOTATION_RE.search(member_text))


def _is_jvm_cucumber_support_member(member_text: str) -> bool:
    """Return True for hooks and transformers that should always be preserved."""
    return bool(_JVM_CUCUMBER_SUPPORT_ANNOTATION_RE.search(member_text))


def _jvm_member_identity(member_text: str) -> tuple[str, str]:
    """Build a stable identity for JVM members so duplicate fields do not collide."""
    normalized = re.sub(r"\s+", " ", member_text).strip()
    stripped = member_text.strip()

    if stripped.endswith(";"):
        before_initializer = stripped[:-1].split("=", 1)[0].strip()
        field_match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[\s*\])?\s*$", before_initializer)
        if field_match:
            return ("field", field_match.group(1))

    header = stripped
    if "{" in stripped:
        header = stripped.split("{", 1)[0].strip()
        type_match = re.search(
            r"\b(class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)\b",
            header,
        )
        if type_match:
            return ("type", type_match.group(2))
        callable_match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", header, re.DOTALL)
        if callable_match:
            params = re.sub(r"\s+", " ", callable_match.group(2)).strip()
            return ("callable", f"{callable_match.group(1)}({params})")

    return ("text", normalized)


def _jvm_member_preference_score(member_text: str) -> tuple[int, int]:
    """Prefer richer field declarations when deduplicating identical member identities."""
    annotation_count = sum(1 for line in member_text.splitlines() if line.strip().startswith("@"))
    return (annotation_count, len(member_text.strip()))


_JVM_IMPORT_STATEMENT_RE = re.compile(
    r"^import\s+(?P<static>static\s+)?(?P<target>[A-Za-z_][A-Za-z0-9_$.]*(?:\.\*)?)\s*;\s*$"
)


def _parse_jvm_import_statement(import_line: str) -> Optional[dict]:
    """Parse a JVM import statement into a small metadata structure."""
    match = _JVM_IMPORT_STATEMENT_RE.match(import_line.strip())
    if not match:
        return None

    target = match.group("target")
    is_static = bool(match.group("static"))
    is_wildcard = target.endswith(".*")
    simple_name = None
    if not is_static and not is_wildcard and "." in target:
        simple_name = target.rsplit(".", 1)[-1]

    return {
        "line": import_line.strip(),
        "target": target,
        "simple_name": simple_name,
        "is_static": is_static,
        "is_wildcard": is_wildcard,
    }


def _count_jvm_identifier_occurrences(text: str, identifier: str) -> int:
    """Count whole-identifier occurrences in retained JVM source text."""
    if not text or not identifier:
        return 0
    return len(re.findall(rf"\b{re.escape(identifier)}\b", text))


def _qualify_jvm_identifier(text: str, identifier: str, qualified_name: str) -> str:
    """Replace a simple identifier with its fully qualified JVM name."""
    if not text or not identifier or not qualified_name:
        return text
    return re.sub(rf"\b{re.escape(identifier)}\b", qualified_name, text)


def _resolve_jvm_import_conflicts(
    import_records: list[dict],
    text_records: list[dict],
) -> list[str]:
    """
    Resolve conflicting JVM imports by simple name.

    When two imported types share the same simple name, prefer the import used by
    the retained snapshot members. If multiple retained sources use conflicting
    imports, keep the most-used/latest one and fully qualify the others in-place.
    """
    text_by_source: dict[str, list[str]] = {}
    for record in text_records:
        source_path = str(record.get("source_path", "") or "")
        text = str(record.get("text", "") or "")
        if not source_path or not text:
            continue
        text_by_source.setdefault(source_path, []).append(text)

    grouped_by_name: dict[str, list[dict]] = {}
    passthrough_records: list[dict] = []
    for record in import_records:
        simple_name = record.get("simple_name")
        if not simple_name:
            passthrough_records.append(record)
            continue
        grouped_by_name.setdefault(str(simple_name), []).append(record)

    replacements_by_source: dict[str, list[tuple[str, str]]] = {}
    kept_records: list[dict] = list(passthrough_records)

    for simple_name, records in grouped_by_name.items():
        if len(records) == 1:
            kept_records.append(records[0])
            continue

        active_records: list[dict] = []
        for record in records:
            source_path = str(record.get("source_path", "") or "")
            source_text = "\n\n".join(text_by_source.get(source_path, []))
            usage_count = _count_jvm_identifier_occurrences(source_text, simple_name)
            record["usage_count"] = usage_count
            if usage_count > 0:
                active_records.append(record)

        if not active_records:
            continue

        winner = max(
            active_records,
            key=lambda item: (int(item.get("usage_count", 0)), int(item.get("order", -1))),
        )
        kept_records.append(winner)

        for record in active_records:
            if record is winner:
                continue
            source_path = str(record.get("source_path", "") or "")
            target = str(record.get("target", "") or "")
            if source_path and target:
                replacements_by_source.setdefault(source_path, []).append((simple_name, target))

    if replacements_by_source:
        for record in text_records:
            source_path = str(record.get("source_path", "") or "")
            text = str(record.get("text", "") or "")
            for simple_name, qualified_name in replacements_by_source.get(source_path, []):
                text = _qualify_jvm_identifier(text, simple_name, qualified_name)
            record["text"] = text

    kept_records.sort(key=lambda item: int(item.get("order", -1)))
    return [str(record["line"]) for record in kept_records]


def _merge_jvm_step_definitions(
    entry: dict,
    target_rel_path: str,
    snapshot_slug: str,
) -> str:
    """Merge Java/Kotlin step definition sources into a single file."""
    del target_rel_path  # The target path currently only influences file placement.
    step_def_files = entry.get("step_definitions_files", [])
    package_line: Optional[str] = None
    import_records: list[dict] = []
    seen_imports: set[str] = set()
    class_prefix_records: list[dict] = []
    seen_class_prefixes: set[str] = set()
    merged_members: list[dict] = []
    member_index_by_identity: dict[tuple[str, str], int] = {}
    seen_member_texts: set[str] = set()
    class_suffix_record: Optional[dict] = None
    matched_lines_by_path = _matched_step_definition_lines(entry)
    extracted_any_type = False
    failed_to_extract_type = False

    for step_def in step_def_files:
        source_path = step_def.get("path", "")
        normalized_source_path = _normalize_repo_relative_path(source_path)
        content = _strip_shebang(step_def.get("content", "") or "")
        src_package, src_imports, body = _split_jvm_source(content)
        if package_line is None and src_package:
            package_line = src_package
        for import_line in src_imports:
            if import_line in seen_imports:
                continue
            seen_imports.add(import_line)
            parsed_import = _parse_jvm_import_statement(import_line)
            import_records.append(
                {
                    "line": import_line,
                    "source_path": normalized_source_path,
                    "order": len(import_records),
                    "target": parsed_import.get("target") if parsed_import else None,
                    "simple_name": parsed_import.get("simple_name") if parsed_import else None,
                }
            )
        if not body:
            continue

        types = _extract_jvm_top_level_types(content)
        if not types:
            failed_to_extract_type = True
            continue

        extracted_any_type = True
        matched_lines = matched_lines_by_path.get(normalized_source_path, set())

        for extracted_type in types:
            prefix = extracted_type["class_prefix"].strip()
            if prefix and prefix not in seen_class_prefixes:
                seen_class_prefixes.add(prefix)
                class_prefix_records.append(
                    {
                        "source_path": normalized_source_path,
                        "text": prefix,
                    }
                )
            if class_suffix_record is None and extracted_type["suffix"]:
                class_suffix_record = {
                    "source_path": normalized_source_path,
                    "text": extracted_type["suffix"],
                }

            members = _split_jvm_top_level_members(
                extracted_type["body"],
                base_offset=extracted_type["body_offset"],
                source_content=content,
            )
            for member in members:
                member_text = member["text"].strip()
                if not member_text:
                    continue

                if _is_jvm_step_definition_member(member_text):
                    start_line = member.get("start_line")
                    end_line = member.get("end_line")
                    if (
                        matched_lines
                        and start_line is not None
                        and end_line is not None
                        and not any(start_line <= line <= end_line for line in matched_lines)
                    ):
                        continue
                elif _is_jvm_cucumber_support_member(member_text):
                    pass

                normalized_member_text = re.sub(r"\s+", " ", member_text).strip()
                identity = _jvm_member_identity(member_text)

                if identity in member_index_by_identity:
                    existing_index = member_index_by_identity[identity]
                    existing_text = str(merged_members[existing_index]["text"])
                    if existing_text.strip() == member_text:
                        continue
                    if identity[0] == "field" and (
                        _jvm_member_preference_score(member_text)
                        > _jvm_member_preference_score(existing_text)
                    ):
                        merged_members[existing_index] = {
                            "source_path": normalized_source_path,
                            "text": member_text,
                        }
                    continue

                if normalized_member_text in seen_member_texts:
                    continue

                seen_member_texts.add(normalized_member_text)
                member_index_by_identity[identity] = len(merged_members)
                merged_members.append(
                    {
                        "source_path": normalized_source_path,
                        "text": member_text,
                    }
                )

    if not extracted_any_type or failed_to_extract_type:
        body_records: list[dict] = []
        for step_def in step_def_files:
            source_path = step_def.get("path", "")
            normalized_source_path = _normalize_repo_relative_path(source_path)
            content = _strip_shebang(step_def.get("content", "") or "")
            _src_package, _src_imports, body = _split_jvm_source(content)
            if not body:
                continue
            body = re.sub(
                r"\bpublic\s+(?=(?:abstract\s+|final\s+|sealed\s+|non-sealed\s+)?(?:class|interface|enum|record)\b)",
                "",
                body,
            )
            body_records.append(
                {
                    "source_path": normalized_source_path,
                    "text": "\n".join([f"// Source: {source_path}", body]).rstrip(),
                }
            )

        resolved_imports = _resolve_jvm_import_conflicts(import_records, body_records)

        parts: list[str] = ["// Snapshot step definitions"]
        if package_line:
            parts.append(package_line)
        if resolved_imports:
            parts.append("")
            parts.extend(resolved_imports)
        if body_records:
            parts.append("")
            parts.append("\n\n".join(str(record["text"]) for record in body_records))
        return "\n".join(parts).rstrip() + "\n"

    text_records = [*class_prefix_records]
    if class_suffix_record is not None:
        text_records.append(class_suffix_record)
    text_records.extend(merged_members)
    resolved_imports = _resolve_jvm_import_conflicts(import_records, text_records)

    class_name = _snapshot_step_definition_class_name(snapshot_slug)
    class_lines: list[str] = []
    class_lines.extend(str(record["text"]) for record in class_prefix_records)
    class_declaration = f"public class {class_name}"
    if class_suffix_record is not None:
        class_declaration = f"{class_declaration} {class_suffix_record['text']}"
    class_lines.append(f"{class_declaration} {{")
    if merged_members:
        class_lines.append(
            _indent_text("\n\n".join(str(record["text"]) for record in merged_members), "    ")
        )
    class_lines.append("}")

    parts: list[str] = ["// Snapshot step definitions"]
    if package_line:
        parts.append(package_line)
    if resolved_imports:
        parts.append("")
        parts.extend(resolved_imports)
    if class_lines:
        parts.append("")
        parts.append("\n".join(class_lines))
    return "\n".join(parts).rstrip() + "\n"


def _default_snapshot_step_extension(language: str) -> str:
    """Fallback extension for the synthetic snapshot step-definition file."""
    if language == "ruby":
        return ".rb"
    if language == "java":
        return ".java"
    return ".js"


def _snapshot_step_definition_class_name(snapshot_slug: str) -> str:
    """Build a Java-safe synthetic class/file name from a snapshot slug."""
    parts = [part for part in re.split(r"[^A-Za-z0-9]+", snapshot_slug) if part]
    if not parts:
        return "SnapshotScenarioSteps"
    return "Snapshot" + "".join(part[:1].upper() + part[1:] for part in parts) + "Steps"


def _choose_snapshot_step_definition_target(
    entry: dict,
    snapshot_slug: str,
) -> str:
    """Choose the synthetic step-definition path based on the dominant original directory."""
    dir_counts: dict[str, int] = {}
    ext_counts: dict[str, int] = {}

    for match in entry.get("step_definition_matches", []):
        step_def = match.get("step_definition") if isinstance(match, dict) else None
        path_value = step_def.get("path", "") if isinstance(step_def, dict) else ""
        normalized = _normalize_repo_relative_path(path_value)
        if not normalized:
            continue
        dir_name = os.path.dirname(normalized)
        ext = os.path.splitext(normalized)[1]
        dir_counts[dir_name] = dir_counts.get(dir_name, 0) + 1
        if ext:
            ext_counts[ext] = ext_counts.get(ext, 0) + 1

    if not dir_counts:
        for step_def in entry.get("step_definitions_files", []):
            normalized = _normalize_repo_relative_path(step_def.get("path", ""))
            if not normalized:
                continue
            dir_name = os.path.dirname(normalized)
            ext = os.path.splitext(normalized)[1]
            dir_counts[dir_name] = dir_counts.get(dir_name, 0) + 1
            if ext:
                ext_counts[ext] = ext_counts.get(ext, 0) + 1

    target_dir = ""
    if dir_counts:
        target_dir = sorted(dir_counts.items(), key=lambda item: (-item[1], item[0]))[0][0]

    language = str(entry.get("language", "nodejs") or "nodejs").lower()
    target_ext = _default_snapshot_step_extension(language)
    if ext_counts:
        target_ext = sorted(ext_counts.items(), key=lambda item: (-item[1], item[0]))[0][0]

    if language == "java":
        file_name = _snapshot_step_definition_class_name(snapshot_slug) + target_ext
    else:
        file_name = f"{snapshot_slug}_snapshot_steps{target_ext}"

    return _normalize_repo_relative_path(os.path.join(target_dir, file_name))


def _merge_snapshot_step_definitions(
    entry: dict,
    target_rel_path: str,
    snapshot_slug: str,
) -> str:
    """Dispatch merging according to the repository language."""
    step_def_files = entry.get("step_definitions_files", [])
    language = str(entry.get("language", "nodejs") or "nodejs").lower()

    if language == "ruby":
        return _merge_ruby_step_definitions(step_def_files, target_rel_path, snapshot_slug)
    if language == "java":
        return _merge_jvm_step_definitions(entry, target_rel_path, snapshot_slug)
    return _merge_js_like_step_definitions(step_def_files, target_rel_path, language, snapshot_slug)


def _original_snapshot_step_definition_target(entry: dict) -> Optional[str]:
    """
    Reuse the original step-definition path whenever the snapshot depends on a
    single source step-definition file.
    """
    step_def_files = entry.get("step_definitions_files", [])
    if len(step_def_files) != 1:
        return None

    only_path = _normalize_repo_relative_path(step_def_files[0].get("path", ""))
    return only_path or None


def _write_snapshot_step_definition_file(
    entry: dict,
    snapshot_dir: str,
    snapshot_slug: str,
) -> Optional[dict]:
    """Create the synthetic one-file step definition used by the isolated snapshot."""
    step_def_files = entry.get("step_definitions_files", [])
    if not step_def_files:
        entry["snapshot_step_definition_file"] = None
        return None

    preserved_rel_path = _original_snapshot_step_definition_target(entry)
    if preserved_rel_path:
        target_abs_path = os.path.join(snapshot_dir, *preserved_rel_path.split("/"))
        target_parent = os.path.dirname(target_abs_path)
        if target_parent:
            os.makedirs(target_parent, exist_ok=True)

        if (
            len(step_def_files) == 1
            and _normalize_repo_relative_path(step_def_files[0].get("path", "")) == preserved_rel_path
        ):
            merged_content = step_def_files[0].get("content", "") or ""
        else:
            merged_content = _merge_snapshot_step_definitions(entry, preserved_rel_path, snapshot_slug)
        existing_content = None
        target_path = Path(target_abs_path)
        if target_path.exists():
            try:
                existing_content = target_path.read_text(encoding="utf-8")
            except OSError:
                existing_content = None
        if existing_content != merged_content:
            target_path.write_text(merged_content, encoding="utf-8")

        stale_rel_path = _choose_snapshot_step_definition_target(entry, snapshot_slug)
        if stale_rel_path and stale_rel_path != preserved_rel_path:
            stale_path = Path(snapshot_dir) / stale_rel_path
            if stale_path.exists() and stale_path.is_file():
                stale_path.unlink()

        snapshot_step_file = {
            "name": os.path.basename(preserved_rel_path),
            "path": preserved_rel_path,
            "content": merged_content,
            "abs_path": target_abs_path,
        }
        entry["snapshot_step_definition_file"] = snapshot_step_file
        return snapshot_step_file

    target_rel_path = _choose_snapshot_step_definition_target(entry, snapshot_slug)
    merged_content = _merge_snapshot_step_definitions(entry, target_rel_path, snapshot_slug)
    target_abs_path = os.path.join(snapshot_dir, *target_rel_path.split("/"))
    target_parent = os.path.dirname(target_abs_path)
    if target_parent:
        os.makedirs(target_parent, exist_ok=True)
    Path(target_abs_path).write_text(merged_content, encoding="utf-8")

    snapshot_step_file = {
        "name": os.path.basename(target_rel_path),
        "path": target_rel_path,
        "content": merged_content,
        "abs_path": target_abs_path,
    }
    entry["snapshot_step_definition_file"] = snapshot_step_file
    return snapshot_step_file


def _remove_snapshot_source_step_definitions(
    entry: dict,
    snapshot_dir: str,
    preserved_paths: Optional[set[str]] = None,
) -> None:
    """Delete the original per-step definition files from the snapshot after merging."""
    preserved = preserved_paths or set()
    for step_def in entry.get("step_definitions_files", []):
        rel_path = _normalize_repo_relative_path(step_def.get("path", ""))
        if not rel_path or rel_path in preserved:
            continue
        target = Path(snapshot_dir) / rel_path
        if target.exists() and target.is_file():
            target.unlink()


# ---------------------------------------------------------------------------
# Snapshot creation
# ---------------------------------------------------------------------------

def _slugify(
    scenario_name: str,
    feature_file: str = "",
    feature_content: str = "",
    max_len: int = 60,
) -> str:
    """
    Convert a scenario name to a safe unique directory name.
    Appends an 8-char MD5 suffix derived from feature_file + scenario_name
    + feature_content to keep snapshot paths deterministic and collision-safe.
    """
    slug = re.sub(r"[^\w\s-]", "", scenario_name.lower())
    slug = re.sub(r"[\s_-]+", "_", slug).strip("_")
    slug = slug[:max_len] or "scenario"
    digest_source = "\n".join([feature_file, scenario_name, feature_content]).encode("utf-8")
    uid = hashlib.md5(digest_source).hexdigest()[:8]
    return f"{slug}_{uid}"


def create_snapshot(
    entry: dict,
    cache_dir: str,
) -> Optional[str]:
    """
    Create a snapshot directory for a single dataset entry.

    Structure:
      <cache_dir>/snapshots/<repo>/<scenario_slug>/

    Steps:
      1. Copy the cached repo into the snapshot dir (full copy)
      2. Delete ALL .feature files from the snapshot
      3. Re-create only the target .feature with the filtered content
         (Feature header + Background + single scenario, properly formatted)
      4. Update entry paths (step_definitions_files, system_code_files,
         feature_file) to absolute paths inside the snapshot

    Returns the absolute snapshot path, or None on failure.
    """
    repo        = entry.get("repository", "unknown")
    repo_path   = entry.get("repo_path", "")
    feature_file  = entry.get("feature_file", "")
    feature_content = entry.get("feature_content", "")
    scenario_name   = entry.get("scenario_name", "scenario")

    if not repo_path or not os.path.isdir(repo_path):
        print(f"  [SNAP] WARN: repo_path not found: {repo_path}", file=sys.stderr)
        return None

    # ── 1. Build snapshot destination path ───────────────────────────────────
    snapshot_feature_file = canonical_feature_file_path(feature_file, None, repo_path)
    slug         = _slugify(scenario_name, snapshot_feature_file, feature_content)
    snapshot_dir = os.path.join(cache_dir, "snapshots", repo, slug)

    if os.path.exists(snapshot_dir):
        print(f"  [SNAP] Already exists, skipping copy: {snapshot_dir}")
        removed = prune_unwanted_directories(snapshot_dir)
        if removed:
            print(f"  [SNAP] Removed {removed} 'node_modules' directorie(s) from snapshot.")
    else:
        # ── 2. Copy full repo from cache ──────────────────────────────────────
        skipped: list[str] = []

        def _safe_copy(src_file: str, dst_file: str, *, follow_symlinks: bool = True) -> str:
            try:
                return shutil.copy2(src_file, dst_file, follow_symlinks=follow_symlinks)
            except PermissionError:
                skipped.append(src_file)
                return dst_file

        shutil.copytree(
            repo_path,
            snapshot_dir,
            symlinks=True,
            copy_function=_safe_copy,
            ignore=_ignore_unwanted_entries,
        )
        if skipped:
            print(f"  [SNAP] {len(skipped)} file(s) skipped (permission denied)", file=sys.stderr)
        removed = prune_unwanted_directories(snapshot_dir)
        if removed:
            print(f"  [SNAP] Removed {removed} 'node_modules' directorie(s) from snapshot.")

        # ── 3. Remove .git directory when possible ───────────────────────────
        git_dir = Path(snapshot_dir) / ".git"
        if git_dir.exists():
            if should_preserve_git_dir(repo):
                print(f"  [SNAP] Preserving .git for: {repo}")
            elif git_dir.is_dir():
                shutil.rmtree(git_dir)
            else:
                git_dir.unlink()

    # ── 4. Re-create only the target .feature with filtered content ──────────
    if snapshot_feature_file and feature_content:
        # Normalise path separators (handles Windows-style paths from Java repos)
        feature_file_norm = snapshot_feature_file.replace("\\", "/")
        target_feature_abs = os.path.join(snapshot_dir, *feature_file_norm.split("/"))
        target_feature_path = Path(target_feature_abs)

        for feature_path in Path(snapshot_dir).rglob("*.feature"):
            if feature_path.resolve() == target_feature_path.resolve():
                continue
            feature_path.unlink()

        parent = os.path.dirname(target_feature_abs)
        if parent:
            os.makedirs(parent, exist_ok=True)
        # Ensure content ends with a single newline
        content_to_write = feature_content.rstrip("\n") + "\n"
        existing_content = None
        if target_feature_path.exists():
            try:
                existing_content = target_feature_path.read_text(encoding="utf-8")
            except OSError:
                existing_content = None
        existing_normalized = (
            existing_content.rstrip("\n") + "\n"
            if isinstance(existing_content, str)
            else None
        )
        if existing_normalized != content_to_write:
            target_feature_path.write_text(content_to_write, encoding="utf-8")
            print(f"  [SNAP] Written: {os.path.relpath(target_feature_abs, snapshot_dir)}")
    else:
        missing = []
        if not snapshot_feature_file:
            missing.append("feature_file")
        if not feature_content:
            missing.append("feature_content")
        print(
            f"  [SNAP] WARN: missing {', '.join(missing)} for '{scenario_name}' — snapshot incomplete",
            file=sys.stderr,
        )

    # ── 5. Create the synthetic scenario-level step definition file ──────────
    snapshot_step_file = _write_snapshot_step_definition_file(entry, snapshot_dir, slug)
    if snapshot_step_file:
        _remove_snapshot_source_step_definitions(
            entry,
            snapshot_dir,
            preserved_paths={snapshot_step_file["path"]},
        )

    # system_code_files
    updated_sys_files = []
    for scf in entry.get("system_code_files", []):
        rel = scf.get("path", "")
        abs_path = os.path.join(snapshot_dir, rel) if rel else ""
        updated_sys_files.append({**scf, "abs_path": abs_path})
    entry["system_code_files"] = updated_sys_files

    # snapshot path + feature path inside the snapshot
    entry["feature_file"] = snapshot_feature_file
    entry["snapshot_path"] = snapshot_dir

    return snapshot_dir

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Multi-repo orchestration
# ---------------------------------------------------------------------------

def merge_datasets(reports_data: list[dict], commands_data: list[dict]) -> list[dict]:
    """
    Merge two input datasets by the 'repository' field.

    reports_data  : list with {repository, normalized_repo_path, reports_path, ...}
    commands_data : list with {repository, commands, execution_summary, valid, ...}

    Repos marked valid=false are skipped. Repos missing from either dataset are warned and skipped.
    """
    commands_index = {entry["repository"]: entry for entry in commands_data}

    merged = []
    for report_entry in reports_data:
        repo = report_entry.get("repository")
        if not repo:
            print(f"  [WARN] reports entry missing 'repository', skipping.", file=sys.stderr)
            continue
        cmd_entry = commands_index.get(repo)
        if cmd_entry is None:
            print(f"  [WARN] No commands entry for '{repo}', skipping.", file=sys.stderr)
            continue
        if not cmd_entry.get("valid", True):
            print(f"  [SKIP] '{repo}' marked as valid=false.")
            continue
        merged.append({
            **report_entry,
            "commands": cmd_entry.get("commands", []),
            # "what_was_done": cmd_entry.get("what_was_done"),    # disabled
            # "execution_summary": cmd_entry.get("execution_summary"),  # disabled
        })
    return merged


def process_config(config: dict) -> list[dict]:
    """
    Process a single merged repository config entry.
    """
    repo_root = config["normalized_repo_path"]
    language = config.get("language", "nodejs").lower()
    reports = config.get("reports_path", [])
    repo_meta = {
        "commands": config.get("commands", []),
        # "what_was_done": config.get("what_was_done"),        # disabled
        # "execution_summary": config.get("execution_summary"),  # disabled
    }

    all_entries: list[dict] = []
    for report_rel in reports:
        report_abs = os.path.join(repo_root, report_rel)
        if not os.path.exists(report_abs):
            print(f"  [WARN] Report not found: {report_abs}", file=sys.stderr)
            continue
        print(f"  Processing {report_abs}...")
        entries = process_report(
            report_path=report_abs,
            repo_root=repo_root,
            language=language,
        )
        for entry in entries:
            entry.update(repo_meta)
            entry["_source_report_rel"] = report_rel
        all_entries.extend(entries)
        print(f"    → {len(entries)} scenarios extracted")

    unique_entries, duplicates_removed = deduplicate_entries(all_entries)
    if duplicates_removed:
        print(f"    → {duplicates_removed} duplicate snapshot entries removed")

    return unique_entries


def generate_dataset(
    reports_data: list[dict],
    commands_data: list[dict],
    output_path: str = "dataset.jsonl",
    status_filter: str = "all",   # "all" | "passed" | "failed"
    repos_cache_dir: Optional[str] = None,
    snapshot_report_mode: str = "off",  # "off" | "prefer" | "require"
    excluded_entries: Optional[list[dict]] = None,
) -> None:
    """
    Main entry point. Merge two datasets, process all repos, write JSONL.

    status_filter:
      "all"    – include every scenario regardless of result (default)
      "passed" – include only scenarios where every step passed
      "failed" – include only scenarios that have at least one failed step

    repos_cache_dir:
      When provided, each unique repository is copied here before processing.
      Subsequent runs skip repos that are already cached (idempotent).
    """
    if status_filter not in ("all", "passed", "failed"):
        raise ValueError(f"Invalid status_filter: '{status_filter}'. Choose all | passed | failed")
    if snapshot_report_mode not in ("off", "prefer", "require"):
        raise ValueError(
            f"Invalid snapshot_report_mode: '{snapshot_report_mode}'. Choose off | prefer | require"
        )
    if snapshot_report_mode != "off" and not repos_cache_dir:
        raise ValueError("snapshot_report_mode requires --repos-cache-dir so snapshots can be located")
    excluded_entries = excluded_entries or []

    configs = merge_datasets(reports_data, commands_data)
    print(f"Repositories to process: {len(configs)}")
    print(f"Status filter: {status_filter}")
    if snapshot_report_mode != "off":
        print(f"Snapshot report mode: {snapshot_report_mode}")
    if excluded_entries:
        print(f"Manual exclusions: {len(excluded_entries)}")

    # ── Copy unique repos to cache dir (if requested) ────────────────────────
    if repos_cache_dir:
        print(f"\nCaching repositories to: {repos_cache_dir}")
        path_map = copy_repos_to_cache(configs, repos_cache_dir)
        # Redirect each config to its cached copy (now under original/)
        for config in configs:
            original = config.get("normalized_repo_path", "")
            if original in path_map:
                config["normalized_repo_path"] = path_map[original]

    total = written = snapshots_created = 0
    snapshot_reports_used = 0
    snapshot_reports_unresolved = 0
    snapshot_status_overrides = 0
    excluded_by_config = 0
    scenarios_by_language: dict[str, int] = {}
    written_by_language: dict[str, int] = {}

    with open(output_path, "w", encoding="utf-8") as out:
        for config in configs:
            repo = config.get("repository", "unknown")
            print(f"\nRepository: {repo}")
            entries = process_config(config)
            total += len(entries)
            for entry in entries:
                lang = entry.get("language", "unknown")
                scenarios_by_language[lang] = scenarios_by_language.get(lang, 0) + 1
                # _status is computed for filtering only — not written to the output JSON
                # (the "status" field is disabled in the dataset output)
                _status = entry.pop("_status", "passed")
                if status_filter != "all" and _status != status_filter:
                    continue
                if is_entry_excluded(entry, excluded_entries):
                    excluded_by_config += 1
                    print(
                        f"    [SKIP] Excluded by config: "
                        f"{entry.get('repository')} :: {entry.get('scenario_name')}"
                    )
                    continue

                effective_status = _status
                snap = None
                snapshot_status = None

                if repos_cache_dir and snapshot_report_mode != "off":
                    snap = create_snapshot(entry, repos_cache_dir)
                    if snap:
                        snapshots_created += 1
                        snapshot_status = snapshot_report_status(entry, snap)
                    if snapshot_status is None:
                        snapshot_reports_unresolved += 1
                        if snapshot_report_mode == "require":
                            print(
                                f"    [SKIP] Snapshot report unresolved: "
                                f"{entry.get('repository')} :: {entry.get('scenario_name')}"
                            )
                            continue
                    else:
                        snapshot_reports_used += 1
                        effective_status = snapshot_status
                        if snapshot_status != _status:
                            snapshot_status_overrides += 1
                            print(
                                f"    [SNAP] Status override: "
                                f"{entry.get('repository')} :: {entry.get('scenario_name')} "
                                f"({ _status } -> { snapshot_status })"
                            )

                if status_filter != "all" and effective_status != status_filter:
                    continue

                # ── Create snapshot for this entry ────────────────────────
                if repos_cache_dir:
                    if snap is None:
                        snap = create_snapshot(entry, repos_cache_dir)
                        if snap:
                            snapshots_created += 1
                entry.pop("_source_report_rel", None)
                out.write(json.dumps(entry, ensure_ascii=False) + "\n")
                written += 1
                written_by_language[lang] = written_by_language.get(lang, 0) + 1
            print(f"    → {len(entries)} scenarios extracted, {written} written after filter")

    # ── Output Summary ──────────────────────────────────────────────────────
    separator = "─" * 52
    print(f"\n{'═' * 52}")
    print(f"  OUTPUT SUMMARY")
    print(f"{'═' * 52}")
    print(f"  Dataset saved to : {output_path}")
    print(f"  Status filter    : {status_filter}")
    print(f"  Total scenarios  : {total}")
    print(f"  Written          : {written}")
    if excluded_entries:
        print(f"  Config excludes  : {excluded_by_config} matched")
    if snapshot_report_mode != "off":
        print(f"  Snapshot reports : {snapshot_reports_used} used")
        print(f"  Unresolved snaps : {snapshot_reports_unresolved}")
        print(f"  Status overrides : {snapshot_status_overrides}")
    if repos_cache_dir:
        snap_base = os.path.join(repos_cache_dir, "snapshots")
        print(f"  Snapshots created: {snapshots_created} → {snap_base}")
    print(f"\n  Scenarios by language:")
    print(f"  {separator}")
    print(f"  {'Language':<20} {'Total':>8}  {'Written':>8}")
    print(f"  {separator}")
    all_languages = sorted(set(list(scenarios_by_language.keys()) + list(written_by_language.keys())))
    for lang in all_languages:
        total_lang = scenarios_by_language.get(lang, 0)
        written_lang = written_by_language.get(lang, 0)
        print(f"  {lang:<20} {total_lang:>8}  {written_lang:>8}")
    print(f"  {separator}")
    print(f"  {'TOTAL':<20} {total:>8}  {written:>8}")
    print(f"{'═' * 52}\n")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate a dataset from Cucumber JSON reports.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cucumber_dataset_generator.py \\
      --reports reports_dataset.json \\
      --commands commands_dataset.json \\
      --output dataset.jsonl
        """,
    )
    parser.add_argument(
        "--reports", required=True,
        help="JSON file: list of {repository, normalized_repo_path, reports_path, ...}",
    )
    parser.add_argument(
        "--commands", required=True,
        help="JSON file: list of {repository, commands, execution_summary, valid, ...}",
    )
    parser.add_argument(
        "--output", default="dataset.jsonl",
        help="Output JSONL file path (default: dataset.jsonl)",
    )
    parser.add_argument(
        "--filter",
        default="all",
        choices=["all", "passed", "failed"],
        help="Filter scenarios by result status (default: all)",
    )
    parser.add_argument(
        "--repos-cache-dir",
        default=None,
        metavar="DIR",
        help=(
            "If provided, each unique repository is copied to this directory "
            "before processing. Subsequent runs skip already-cached repos."
        ),
    )
    parser.add_argument(
        "--snapshot-report-mode",
        default="off",
        choices=["off", "prefer", "require"],
        help=(
            "How to use snapshot-local Cucumber reports as the source of truth: "
            "'off' ignores them, 'prefer' overrides the original repo report when "
            "a valid snapshot report exists, and 'require' only keeps entries "
            "with a valid snapshot report."
        ),
    )
    parser.add_argument(
        "--exclude-file",
        default=None,
        help=(
            "Optional JSON file with manual exclusion rules. Each entry must define "
            "`repository` and `scenario_name`, and may also define `feature_file` "
            "and `snapshot_slug`."
        ),
    )
    args = parser.parse_args()

    for path in (args.reports, args.commands, args.exclude_file):
        if not path:
            continue
        if not os.path.exists(path):
            print(f"Error: file not found: {path}", file=sys.stderr)
            sys.exit(1)

    def load(p):
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else [data]

    generate_dataset(
        reports_data=load(args.reports),
        commands_data=load(args.commands),
        output_path=args.output,
        status_filter=args.filter,
        repos_cache_dir=args.repos_cache_dir,
        snapshot_report_mode=args.snapshot_report_mode,
        excluded_entries=load_excluded_entries(args.exclude_file) if args.exclude_file else None,
    )
