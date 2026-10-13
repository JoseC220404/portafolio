"""Entrenamiento del modelo de detección de phishing."""

import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

from preprocess import FEATURE_NAMES, extract_features


DATA_PATH = Path(__file__).parent.parent / "data" / "PhiUSIIL_Phishing_URL_Dataset.csv"
CACHE_PATH = Path(__file__).parent.parent / "data" / "features_cache.parquet"
MODEL_PATH = Path(__file__).parent / "model.pkl"
SCALER_PATH = Path(__file__).parent / "scaler.pkl"

DATASET_FEATURE_COLS = [
    "URLLength", "DomainLength", "IsDomainIP", "TLDLength", "NoOfSubDomain",
    "CharContinuationRate", "HasObfuscation", "NoOfObfuscatedChar", "ObfuscationRatio",
    "NoOfLettersInURL", "LetterRatioInURL", "NoOfDegitsInURL", "DegitRatioInURL",
    "NoOfEqualsInURL", "NoOfQMarkInURL", "NoOfAmpersandInURL",
    "NoOfOtherSpecialCharsInURL", "SpacialCharRatioInURL", "IsHTTPS",
]


def load_dataset(path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(path)
    print(f"Shape: {df.shape}")
    print(f"Columnas: {len(df.columns)}")
    print(f"Dominios unicos: {df['Domain'].nunique()}")
    print(f"Distribucion de label:\n{df['label'].value_counts()}")
    return df


def build_features_cache(
    df: pd.DataFrame,
    cache_path: Path = CACHE_PATH,
    force: bool = False,
) -> pd.DataFrame:
    if cache_path.exists() and not force:
        print(f"Cargando cache desde {cache_path}")
        return pd.read_parquet(cache_path)

    print(f"Extrayendo features de {len(df)} URLs...")
    t0 = time.perf_counter()

    rows = [extract_features(u) for u in df["URL"]]
    features_df = pd.DataFrame(rows, columns=FEATURE_NAMES)
    features_df["URL"] = df["URL"].values
    features_df["Domain"] = df["Domain"].values
    features_df["label"] = df["label"].values

    elapsed = time.perf_counter() - t0
    print(f"Extraccion completada en {elapsed:.1f}s")

    features_df.to_parquet(cache_path, index=False)
    print(f"Cache guardado en {cache_path}")
    return features_df


def build_combined_dataframe(df_raw: pd.DataFrame, cache_df: pd.DataFrame) -> pd.DataFrame:
    meta = cache_df[["URL", "Domain", "label"]].reset_index(drop=True)
    ds = df_raw[DATASET_FEATURE_COLS].add_prefix("ds_").reset_index(drop=True)
    own = cache_df[FEATURE_NAMES].add_prefix("own_").reset_index(drop=True)
    return pd.concat([meta, ds, own], axis=1)


def split_by_domain(
    features_df: pd.DataFrame,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=random_state)
    train_idx, test_idx = next(
        gss.split(
            X=features_df,
            y=features_df["label"],
            groups=features_df["Domain"],
        )
    )
    assert set(train_idx).isdisjoint(test_idx), "train y test comparten indices"
    train_df = features_df.iloc[train_idx].reset_index(drop=True)
    test_df = features_df.iloc[test_idx].reset_index(drop=True)
    return train_df, test_df


def train_and_evaluate(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_cols: list,
    name: str = "model",
    save_dir: Path | None = None,
    save_cols: list | None = None,
) -> dict:
    X_train = train_df[feature_cols]
    y_train = train_df["label"]
    X_test = test_df[feature_cols]
    y_test = test_df["label"]

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    model = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=42,
    )
    t0 = time.perf_counter()
    model.fit(X_train_scaled, y_train)
    elapsed = time.perf_counter() - t0

    y_pred = model.predict(X_test_scaled)
    y_proba = model.predict_proba(X_test_scaled)[:, 0]

    y_phish = (y_test == 0).astype(int)
    y_pred_phish = (y_pred == 0).astype(int)

    print(f"[{name}] fit={elapsed:.2f}s  n_features={len(feature_cols)}")

    if save_dir is not None:
        save_dir = Path(save_dir)
        joblib.dump(model, save_dir / "model.pkl")
        joblib.dump(scaler, save_dir / "scaler.pkl")
        joblib.dump(
            save_cols if save_cols is not None else feature_cols,
            save_dir / "feature_cols.pkl",
        )
        print(f"  guardado en {save_dir}\\model.pkl, scaler.pkl, feature_cols.pkl")

    return {
        "name": name,
        "n_features": len(feature_cols),
        "accuracy": (y_pred == y_test).mean(),
        "precision_phishing": precision_score(y_phish, y_pred_phish),
        "recall_phishing": recall_score(y_phish, y_pred_phish),
        "f1_phishing": f1_score(y_phish, y_pred_phish),
        "roc_auc": roc_auc_score(y_phish, y_proba),
        "coefficients": dict(zip(feature_cols, model.coef_[0])),
    }


def compare_coefficients(coefs_a: dict, coefs_b: dict) -> pd.DataFrame:
    rows = []
    for key_a, val_a in coefs_a.items():
        base = key_a.replace("ds_", "")
        key_b = f"own_{base}"
        if key_b not in coefs_b:
            continue
        val_b = coefs_b[key_b]
        rows.append({
            "Feature": base,
            "Coef_A": val_a,
            "Coef_B": val_b,
            "Diff_abs": abs(val_a - val_b),
        })
    df = pd.DataFrame(rows).sort_values("Diff_abs", ascending=False)
    return df


if __name__ == "__main__":
    df_raw = load_dataset()
    cache_df = build_features_cache(df_raw)

    combined = build_combined_dataframe(df_raw, cache_df)
    train_df, test_df = split_by_domain(combined)

    print(f"Train shape: {train_df.shape}")
    print(f"Test shape:  {test_df.shape}")
    print(f"Dominios en train: {train_df['Domain'].nunique()}")
    print(f"Dominios en test:  {test_df['Domain'].nunique()}")
    print(f"Interseccion:      {len(set(train_df['Domain']) & set(test_df['Domain']))}")

    ds_cols = [f"ds_{c}" for c in DATASET_FEATURE_COLS]
    own_cols = [f"own_{c}" for c in FEATURE_NAMES]

    result_a = train_and_evaluate(train_df, test_df, ds_cols, name="A (dataset)")
    result_b = train_and_evaluate(
        train_df, test_df, own_cols,
        name="B (own, production)",
        save_dir=Path(__file__).parent,
        save_cols=FEATURE_NAMES,
    )
    result_ab = train_and_evaluate(
        train_df, test_df, ds_cols + own_cols,
        name="A+B (offline)",
    )

    results_df = pd.DataFrame([result_a, result_b, result_ab]).drop(columns="coefficients")
    print()
    print(results_df.to_string(index=False))

    coef_df = compare_coefficients(
        result_a["coefficients"],
        result_b["coefficients"],
    )
    print()
    print(coef_df.to_string(index=False))