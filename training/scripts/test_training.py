import matplotlib.pyplot as plt
import pandas as pd

df = pd.read_csv("data_local/climate_atmosphere.csv", usecols=["adm4_pcode", "date", "heat_index"])
df["date"] = pd.to_datetime(df["date"])

# Pick one barangay (e.g., PH015518007 from your earlier screenshot) and sort chronologically
sample_pcode = df["adm4_pcode"].iloc[0]
sub = df[df["adm4_pcode"] == sample_pcode].sort_values("date")

plt.figure(figsize=(10, 4))
plt.plot(sub["date"], sub["heat_index"], linewidth=0.8)
plt.title(f"Heat Index Over Time — {sample_pcode}")
plt.xlabel("Date")
plt.ylabel("Heat Index (°C)")
plt.tight_layout()
plt.show()