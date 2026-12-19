import pandas as pd

# 1. Load both files
sat = pd.read_csv("satcat.tsv", sep="\t", low_memory=False)
pay = pd.read_csv("psatcat.tsv", sep="\t", low_memory=False)
sat.columns = [c.lstrip("#") for c in sat.columns]
pay.columns = [c.lstrip("#") for c in pay.columns]

# 2. Clean up text and pull out years
for col in ["JCAT", "Type", "LDate", "DDate", "Satcat"]:
    sat[col] = sat[col].astype(str).str.strip()
sat["Dyear"] = pd.to_numeric(sat["DDate"].str[:4], errors="coerce")
sat["Lyear"] = pd.to_numeric(sat["LDate"].str[:4], errors="coerce")
for col in ["DryMass", "Length", "Diameter"]:
    sat[col] = pd.to_numeric(sat[col], errors="coerce")

# 3. Candidate pool: your rules from the plan
tuned = ["21701", "20638", "37820", "34602"]  # UARS, ROSAT, Tiangong-1, GOCE
pool = sat[
    sat["Type"].str.startswith("P")
    & sat["Dyear"].between(2015, 2025)
    & (sat["Lyear"] <= sat["Dyear"] - 5)
    & (sat["DryMass"] > 0) & (sat["Length"] > 0) & (sat["Diameter"] > 0)
    & ~sat["Satcat"].isin(tuned)
]
print("Pool size:", len(pool))

# 4. Join the propulsion column (Mvr) and count
pay["JCAT"] = pay["JCAT"].astype(str).str.strip()
merged = pool.merge(pay[["JCAT", "Mvr"]], on="JCAT", how="left")
merged["Mvr"] = merged["Mvr"].astype(str).str.strip()
print(merged["Mvr"].value_counts())
keep = merged[merged["Mvr"] == "-"]
print("Remaining:", len(keep))
print(keep["Owner"].value_counts().head(10))
print(keep["Bus"].value_counts().head(10))
print(keep["Launch_Tag"].value_counts().head(10))
print(keep["Name"].sample(25, random_state=42).tolist())
print(keep["Status"].value_counts())
print(keep["Primary"].value_counts())
keep = keep[keep["Status"].astype(str).str.strip() == "R"]
print("After Status = R:", len(keep))
print(keep["Launch_Tag"].nunique(), "different launches")
print(keep.groupby("Launch_Tag").size().sort_values(ascending=False).head(5))
CAP = 1  # your decision: max satellites from one launch
shuffled = keep.sample(frac=1, random_state=2026)  # fixed seed
capped = shuffled.groupby("Launch_Tag").head(CAP)
capped.to_csv("candidates_139.csv", index=False)
print("After per-launch cap:", len(capped))
print(capped["Bus"].value_counts().head(8))
print(capped["Dyear"].value_counts().sort_index())