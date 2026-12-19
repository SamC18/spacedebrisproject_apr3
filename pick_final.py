import pandas as pd

SEED = 2026

table = pd.read_csv("lookup_results.csv")
ok = table[table["status"] == "ok"]

medium = ok[ok["band"] == "medium"]
high = ok[ok["band"] == "high"]

n = len(high)   # the smaller group decides how many we use from each
print("Medium available:", len(medium))
print("High available:  ", len(high))
print("Using", n, "from each group")

final_medium = medium.sample(n=n, random_state=SEED)
final = pd.concat([final_medium, high])

final.to_csv("final_22.csv", index=False)

print()
print("MEDIUM picks:")
for name, alt in zip(final_medium["Name"], final_medium["mean_altitude_km"]):
    print("  ", name, alt, "km")
print()
print("HIGH picks:")
for name, alt in zip(high["Name"], high["mean_altitude_km"]):
    print("  ", name, alt, "km")