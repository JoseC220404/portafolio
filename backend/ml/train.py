"""Entrenamiento del modelo de detección de phishing."""
import time
from pathlib import Path

import joblib

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
from sklearn.preprocessing import StandardScaler

from preprocess import FEATURE_NAMES, extract_features


DATA_PATH = Path(__file__).parent.parent / "data" / "PhiUSIIL_Phishing_URL_Dataset.csv"
CACHE_PATH = Path(__file__).parent.parent/"data" / "features_cache.parquet"

def load_dataset(path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(path)
    print(f"Shape: {df.shape}")
    print(f"Columnas: {len(df.columns)}")
    print(f"Dominios unicos: {df['Domain'].nunique()}")
    print(f"Distribucion de label:\n{df['label'].value_counts()}")
    return df

def build_features_cache(df: pd.DataFrame, cache_path: Path = CACHE_PATH, force: bool = False,) -> pd.DataFrame:
    if cache_path.exists() and not force:
        print(f"Cargando cache desde {cache_path}")
        return pd.read_parquet(cache_path)
    print(f"Extrayendo features de {len(df)} URLs ...")
    t0 = time.perf_counter()

    rows = [extract_features(u) for u in df["URL"]]
    features_df = pd.DataFrame(rows, columns=FEATURE_NAMES)
    features_df["URL"] = df["URL"].values
    features_df["label"] = df["label"].values
    features_df["Domain"] = df["Domain"].values

    elapse = time.perf_counter() - t0
    print(f"Extraccion Completada en {elapse:.1f}s")

    features_df.to_parquet(cache_path, index=False)
    print(f"Cache guardado en {cache_path}")
    return features_df

def split_by_domain(
        feature_df: pd.DataFrame, 
        test_size: float = 0.2, 
        random_state: int = 42,) -> tuple[pd.DataFrame, pd.DataFrame]:
    gss = GroupShuffleSplit(n_splits = 1,
                            test_size = test_size,
                            random_state = random_state)
    train_idx, test_idx = next(
        gss.split(X = features_df,
                  y = features_df["label"],
                  groups = features_df["Domain"],)
    )
    train_df = features_df.iloc[train_idx].reset_index(drop = True)
    test_df = features_df.iloc[test_idx].reset_index(drop = True)
    return train_df, test_df

def train_baseline(train_df , test_df):
    X_train = train_df[FEATURE_NAMES]
    y_train = train_df["label"]
    X_test = test_df[FEATURE_NAMES]
    y_test = test_df["label"]

    scaler = StandardScaler()
    X_train_scaler = scaler.fit_transform(X_train)
    X_test_scaler = scaler.transform(X_test)

    model = LogisticRegression(
        class_weight = "balanced", 
        max_iter = 1000,
        random_state = 42,
    )

    t0 = time.perf_counter()
    model.fit(X_train_scaler, y_train)
    elapsed = time.perf_counter() - t0
    print(f"Tiempo de entrenamiento: {elapsed:.2f}s")

    trivial_pred = np.full_like(y_test, fill_value = 1)
    trivial_acc = (trivial_pred == y_test).mean()
    print(f"Baseline trivial (siempre legitima): accutacy = {trivial_acc:.4f}")

    train_acc = model.score(X_train_scaler, y_train)
    test_acc = model.score(X_test_scaler, y_test)
    print(f"Train accuracy: {train_acc:.4f}")
    print(f"Test accuracy:{test_acc:.4f}")
    print(f"Diferencia: {train_acc - test_acc:.4f}")

    y_pred = model.predict(X_test_scaler)
    y_proba = model.predict_proba(X_test_scaler)[:, 0]

    y_test_phish = (y_test == 0).astype(int)
    y_pred_phish = (y_pred == 0).astype(int)

    print(classification_report(
        y_test_phish, y_pred_phish,
        digits = 4,
        target_names = ["legitima", "phishing"] 
    ))
    print(confusion_matrix(y_test_phish, y_pred_phish))
    print(f"ROC-AUC: {roc_auc_score(y_test_phish, y_proba):.4f}")

    model_path = Path(__file__).parent / "model.pkl"
    scaler_path = Path(__file__).parent / "scaler.pkl"
    joblib.dump(model, model_path)
    joblib.dump(scaler, scaler_path)
    print(f"Modelo guardado en {model_path}")
    print(f"Scaler guardado en {scaler_path}")
    
    return model, scaler


if __name__ == "__main__":
    df = load_dataset()
    features_df = build_features_cache(df, force=True)

    train_df, test_df = split_by_domain(features_df)

    model, scaler = train_baseline(train_df, test_df)

    print(f"\nTrain shape: {train_df.shape}")
    print(f"Test shape:  {test_df.shape}")
    print(f"Dominios en train: {train_df['Domain'].nunique()}")
    print(f"Dominios en test:  {test_df['Domain'].nunique()}")
    print(f"Interseccion:      {len(set(train_df['Domain']) & set(test_df['Domain']))}")
    print(f"\nDistribucion train:\n{train_df['label'].value_counts(normalize=True)}")
    print(f"\nDistribucion test:\n{test_df['label'].value_counts(normalize=True)}")