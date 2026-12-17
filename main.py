import pandas as pd

df = pd.read_csv("cc3/data/cr_turns.csv")

print(df.info())

print(df[df["turn_index"] == 0]["text"]) 
print(df["campaign"].unique())


first = df.sort_values("turn_index").groupby("role").head(1)

