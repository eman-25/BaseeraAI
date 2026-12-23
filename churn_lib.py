"""Shared building blocks for the churn project.

Both the training notebook and the Streamlit app import from this module, so the
exact same preprocessing is applied at training and at prediction time. (A
custom transformer defined inside a notebook cannot be unpickled by another
process, which is why this lives in its own file.)
"""
from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (HistGradientBoostingClassifier,
                              RandomForestClassifier, VotingClassifier)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_curve
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RANDOM_STATE = 42
TARGET = "Churn"
ID_COL = "customerID"
DATA_URL = ("https://raw.githubusercontent.com/IBM/telco-customer-churn-on-icp4d/"
            "master/data/Telco-Customer-Churn.csv")

RAW_NUMERIC = ["tenure", "MonthlyCharges", "TotalCharges"]
ADDON_SERVICES = ["OnlineSecurity", "OnlineBackup", "DeviceProtection",
                  "TechSupport", "StreamingTV", "StreamingMovies"]
AUTOPAY_METHODS = ("Bank transfer (automatic)", "Credit card (automatic)")
CATEGORICAL = ["gender", "SeniorCitizen", "Partner", "Dependents", "PhoneService",
               "MultipleLines", "InternetService", *ADDON_SERVICES, "Contract",
               "PaperlessBilling", "PaymentMethod"]
ENGINEERED_NUMERIC = ["n_addon_services", "avg_monthly_spend", "is_autopay"]
RAW_FEATURES = RAW_NUMERIC + CATEGORICAL


# --------------------------------------------------------------------------- #
# Data loading & cleaning
# --------------------------------------------------------------------------- #
def load_and_clean(source: str = DATA_URL) -> Tuple[pd.DataFrame, pd.Series]:
    """Load the raw CSV, validate its schema, clean it and return ``(X, y)``.

    Cleaning rules
    --------------
    * whitespace is stripped from text columns;
    * ``TotalCharges`` is blank only for customers with ``tenure == 0`` (they have
      not been billed yet) so the correct value is 0 - not the column median;
    * ``SeniorCitizen`` (0/1) becomes a Yes/No category like the other flags;
    * the target is mapped to 1 (churned) / 0 (stayed).
    """
    df = pd.read_csv(source)
    missing = {*RAW_FEATURES, TARGET} - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing expected columns: {sorted(missing)}")

    df = df.drop(columns=[c for c in (ID_COL,) if c in df.columns])
    for col in df.select_dtypes(exclude="number").columns:
        df[col] = df[col].astype("string").str.strip()

    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce").astype("float64")
    df.loc[df["TotalCharges"].isna() & (df["tenure"] == 0), "TotalCharges"] = 0.0
    df["SeniorCitizen"] = df["SeniorCitizen"].map({0: "No", 1: "Yes"})
    for col in CATEGORICAL:
        df[col] = df[col].astype(object)

    y = df[TARGET].map({"Yes": 1, "No": 0})
    if y.isna().any():
        raise ValueError("Target column contains values other than Yes/No.")
    return df[RAW_FEATURES].copy(), y.astype(int)


# --------------------------------------------------------------------------- #
# Feature engineering + model pipeline
# --------------------------------------------------------------------------- #
class FeatureEngineer(BaseEstimator, TransformerMixin):
    """Adds a few business-driven features (stateless, so leakage-free)."""

    def fit(self, X: pd.DataFrame, y=None) -> "FeatureEngineer":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        X["n_addon_services"] = (X[ADDON_SERVICES] == "Yes").sum(axis=1)
        X["avg_monthly_spend"] = X["TotalCharges"] / X["tenure"].clip(lower=1)
        X["is_autopay"] = X["PaymentMethod"].isin(AUTOPAY_METHODS).astype(int)
        return X


def build_pipeline(model) -> Pipeline:
    """raw DataFrame -> feature engineering -> impute/scale/encode -> model."""
    from sklearn.impute import SimpleImputer

    numeric = Pipeline([("impute", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler())])
    categorical = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    prep = ColumnTransformer(
        [("num", numeric, RAW_NUMERIC + ENGINEERED_NUMERIC),
         ("cat", categorical, CATEGORICAL)],
        verbose_feature_names_out=False)
    return Pipeline([("features", FeatureEngineer()), ("prep", prep), ("model", model)])


def get_candidate_models() -> Dict[str, Pipeline]:
    """Candidate models. Probabilities are kept un-reweighted on purpose so they
    stay close to true churn probabilities; imbalance is handled by tuning the
    decision threshold instead of class weights."""
    lr = LogisticRegression(C=0.5, max_iter=2000, random_state=RANDOM_STATE)
    rf = RandomForestClassifier(n_estimators=400, min_samples_leaf=10, n_jobs=-1,
                                random_state=RANDOM_STATE)
    hgb = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200,
                                         max_leaf_nodes=15, l2_regularization=1.0,
                                         random_state=RANDOM_STATE)
    ensemble = VotingClassifier([("lr", lr), ("rf", rf), ("hgb", hgb)], voting="soft")
    return {name: build_pipeline(m) for name, m in
            {"Logistic Regression": lr, "Random Forest": rf,
             "Gradient Boosting": hgb, "Soft-Voting Ensemble": ensemble}.items()}


def best_f1_threshold(y_true, proba) -> float:
    """Probability cut-off that maximises F1 (use out-of-fold predictions!)."""
    prec, rec, thr = precision_recall_curve(y_true, proba)
    f1 = 2 * prec[:-1] * rec[:-1] / np.clip(prec[:-1] + rec[:-1], 1e-12, None)
    return float(thr[int(np.argmax(f1))])