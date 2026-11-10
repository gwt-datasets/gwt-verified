import pandas as pd

# ===== Config =====
INPUT_CSV = "./reports/summary_report.csv"

OUT_1 = "./reports/filter/dataset_1.csv"
OUT_2 = "./reports/filter/dataset_2.csv"

EXCLUDE_PATTERN = (
    r"practice|demo|example|examples|sample|samples|"
    r"tutorial|learning|learn|study|training|course|"
    r"cucumber|test|bdd|poc|boilerplate|skeleton|templates|scaffold|experiment"
)

# Critérios de maturidade (dataset 2)
MIN_STARS = 10
MIN_CONTRIBUTORS = 2
MIN_COMMITS = 100


# ===== Load =====
df = pd.read_csv(INPUT_CSV)

# ===== Normalizações =====
df["repo_name_lower"] = df["repository"].astype(str).str.lower()

# Garantir tipos numéricos
num_cols = ["stars", "total_contributors", "total_commits", "feature_files_dataset"]
for c in num_cols:
    if c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")

# Normalizar booleanos
def to_bool(x):
    if pd.isna(x):
        return None
    s = str(x).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None

df["has_cicd"] = df["has_cicd"].apply(to_bool)


print(f"Total de repos: {len(df)}\n")

# =========================================================
# FILTRO BASE (nome)
# usado pelos dois datasets
# =========================================================
base = df[
    ~df["repo_name_lower"].str.contains(EXCLUDE_PATTERN, regex=True, na=False)
]

# Distribuição por linguagem ANTES do filtro
print("=== ANTES DO FILTRO DE TOY NAMES ===")
print(
    df["language"]
    .value_counts(dropna=False)
)

print("\n=== DEPOIS DO FILTRO DE TOY NAMES ===")
print(
    base["language"]
    .value_counts(dropna=False)
)


# =========================================================
# DATASET 1
# - filtro de nome
# - has_cicd == True
# - ordenado por feature_files_dataset
# =========================================================
ds1 = base[base["has_cicd"] == True]

ds1 = ds1.sort_values(by="feature_files_dataset", ascending=False)
ds1 = ds1.drop(columns=["repo_name_lower"])

ds1.to_csv(OUT_1, index=False)

print(f"Dataset 1 - Total de repos: {len(ds1)}\n")
print("Dataset 1 - Repos por linguagem:")
print(ds1["language"].value_counts(dropna=False).sort_values(ascending=False))
print("\n" + "="*70 + "\n")

APPLY_NAME_FILTER_DS2 = True

# =========================================================
# DATASET 2 (maturidade)
# - filtro de nome
# - stars > 10
# - contributors > 2
# - commits > 100
# - has_cicd == True
# =========================================================

# Base do Dataset 2
base_ds2 = base if APPLY_NAME_FILTER_DS2 else df

ds2 = base_ds2[
    (base_ds2["stars"] > MIN_STARS) &
    (base_ds2["total_contributors"] > MIN_CONTRIBUTORS) &
    (base_ds2["total_commits"] > MIN_COMMITS) &
    (base_ds2["has_cicd"] == True)
].copy()

# Ordenação "qualidade"
ds2 = ds2.sort_values(
    by=["stars", "total_commits", "feature_files_dataset"],
    ascending=[False, False, False]
)

ds2 = ds2.drop(columns=["repo_name_lower"], errors="ignore")
ds2.to_csv(OUT_2, index=False)

print(f"Dataset 2 - Total de repos: {len(ds2)}\n")
print("Dataset 2 - Repos por linguagem:")
print(ds2["language"].value_counts(dropna=False).sort_values(ascending=False))