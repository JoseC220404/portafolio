import marimo

__generated_with = "0.24.2"
app = marimo.App()


@app.cell
def _():
    import marimo as mo 
    import pandas as pa
    from pathlib import Path

    ruta_csv = Path("..")  / "data" / "PhiUSIIL_Phishing_URL_Dataset.csv"
    return


if __name__ == "__main__":
    app.run()
