import marimo

__generated_with = "0.24.2"
app = marimo.App()


@app.cell
def _():
    import marimo as mo 
    import pandas as pd
    from pathlib import Path

    ruta_csv = Path("..")  / "data" / "PhiUSIIL_Phishing_URL_Dataset.csv"
    df = pd.read_csv(ruta_csv, encoding="utf-8")

    df.shape
    return (df,)


@app.cell
def _(df):
    df.dtypes
    return


@app.cell
def _(df):
    df["label"].value_counts()
    return


@app.cell
def _(df):
    df.head(3)
    return


@app.cell
def _(df):
    (df.isna().sum()).sort_values(ascending=False).head(10)
    return


@app.cell
def _(df):
    list(df.columns)
    return


if __name__ == "__main__":
    app.run()
