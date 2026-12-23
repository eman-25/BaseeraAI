"""Analysis engine behind the "Analyze your data" page.

Pure functions (no Streamlit) so every step can be unit-tested:
    read_table -> auto_map -> prepare -> analyze -> campaign_curve / recommend
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.metrics import (average_precision_score, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict

import churn_lib as lib

NOT_PROVIDED = "— not provided —"
ID_FIELD, TARGET_FIELD = "customer_id", "churn_label"
REQUIRED = ["tenure", "MonthlyCharges"]
MAX_ROWS = 50_000
MIN_ROWS_RETRAIN, MIN_CLASS_RETRAIN = 500, 50

# Header names we recognise automatically (compared after stripping punctuation/case).
ALIASES: Dict[str, List[str]] = {
    "tenure": ["tenuremonths", "monthswithcompany", "customertenure", "months",
               "subscriptionmonths", "customerage", "accountage"],
    "MonthlyCharges": ["monthlybill", "monthlyfee", "monthlyrevenue", "mrr", "arpu",
                       "monthlyamount", "monthlycost", "monthlyspend"],
    "TotalCharges": ["totalbilled", "totalspend", "lifetimevalue", "totalrevenue", "totalamount"],
    "gender": ["sex"],
    "SeniorCitizen": ["senior", "issenior", "seniorcitizen"],
    "InternetService": ["internet", "internetplan", "internettype"],
    "PaymentMethod": ["paymenttype", "paymentmode", "billingmethod"],
    "Contract": ["contracttype", "plantype", "contractterm", "plan"],
    "PaperlessBilling": ["paperless", "ebilling"],
    ID_FIELD: ["customerid", "id", "customer", "accountid", "accountnumber", "subscriberid", "msisdn"],
    TARGET_FIELD: ["churn", "churned", "ischurned", "attrition", "left", "exited", "churnlabel"],
}
POS = {"yes", "y", "true", "t", "1", "1.0", "churned", "churn", "left", "cancelled", "canceled"}
NEG = {"no", "n", "false", "f", "0", "0.0", "stayed", "active", "retained"}

SEGMENT_FEATURES = ["Contract", "PaymentMethod", "InternetService", "Tenure band",
                    "PaperlessBilling", "TechSupport", "OnlineSecurity"]
PLAYBOOK = {
    "Contract": "Offer incentives to move month-to-month customers onto 12/24-month plans.",
    "PaymentMethod": "Promote automatic payment (bank/card) with a small bill credit.",
    "InternetService": "Review pricing and service quality for this product line.",
    "Tenure band": "Run a structured onboarding / first-90-days engagement programme.",
    "PaperlessBilling": "Pair e-billing with proactive usage and value reminders.",
    "TechSupport": "Bundle a free tech-support trial for customers who lack it.",
    "OnlineSecurity": "Bundle a free online-security trial for customers who lack it.",
}
TENURE_BINS = [-1, 6, 12, 24, 48, 10_000]
TENURE_LABELS = ["0-6 m", "7-12 m", "13-24 m", "25-48 m", "49+ m"]


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# --------------------------------------------------------------------------- #
# Reading + column matching
# --------------------------------------------------------------------------- #
def read_table(file, name: str = "") -> pd.DataFrame:
    """Read an uploaded CSV / Excel file into a DataFrame."""
    name = (name or getattr(file, "name", "")).lower()
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(file)
    else:
        raw = file.read() if hasattr(file, "read") else file
        raw = raw.encode() if isinstance(raw, str) else raw
        df = None
        for enc in ("utf-8-sig", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(raw), encoding=enc, sep=None, engine="python")
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError("Could not read the file - please save it as UTF-8 CSV.")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise ValueError("The file has no rows.")
    return df


def auto_map(columns: List[str]) -> Dict[str, Optional[str]]:
    """Guess which uploaded column plays which role (user can override)."""
    lookup = {_norm(c): c for c in columns}
    used, mapping = set(), {}
    for field_name in [*lib.RAW_FEATURES, ID_FIELD, TARGET_FIELD]:
        keys = [_norm(field_name), *ALIASES.get(field_name, [])]
        hit = next((lookup[k] for k in keys if k in lookup and lookup[k] not in used), None)
        mapping[field_name] = hit
        if hit:
            used.add(hit)
    return mapping


# --------------------------------------------------------------------------- #
# Cleaning
# --------------------------------------------------------------------------- #
def _canon_categorical(series: pd.Series, allowed: List[str]):
    """Map free-text values onto the categories the model knows (case-insensitive,
    Y/N/True/False/1/0 understood). Returns (canonical series, recognised share)."""
    allowed_l = {a.lower(): a for a in allowed}
    binary = set(allowed_l) <= {"yes", "no", "no internet service", "no phone service"}
    low = series.astype("string").str.strip().str.lower()

    def fix(v):
        if binary and v in {"y", "true", "t", "1", "1.0"}:
            return "yes"
        if binary and v in {"n", "false", "f", "0", "0.0"}:
            return "no"
        return v

    mapped = low.map(fix, na_action="ignore").map(allowed_l, na_action="ignore")
    share = float(mapped.notna().sum() / max(low.notna().sum(), 1))
    return mapped.astype(object), share


def parse_target(series: pd.Series) -> pd.Series:
    low = series.astype("string").str.strip().str.lower()
    return low.map(lambda v: 1 if v in POS else 0 if v in NEG else np.nan,
                   na_action="ignore").astype("float64")


@dataclass
class Prepared:
    X: pd.DataFrame
    mrr: pd.Series
    ids: pd.Series
    y: Optional[pd.Series]
    provided: List[str]
    notes: List[str] = field(default_factory=list)
    n_dropped: int = 0

    @property
    def completeness(self) -> float:
        return len(self.provided) / len(lib.RAW_FEATURES)


def prepare(df: pd.DataFrame, mapping: Dict[str, Optional[str]], meta: dict) -> Prepared:
    """Turn an arbitrary customer table into the 19-column frame the model expects."""
    if len(df) > MAX_ROWS:
        raise ValueError(f"Please upload at most {MAX_ROWS:,} rows (file has {len(df):,}).")
    for req in REQUIRED:
        if not mapping.get(req):
            raise ValueError(f"A column for '{req}' is required - map one in 'Review column matching'.")

    notes: List[str] = []
    X = pd.DataFrame(index=df.index)
    for col in lib.RAW_NUMERIC:
        src = mapping.get(col)
        X[col] = pd.to_numeric(df[src], errors="coerce") if src else np.nan

    valid = X[REQUIRED].notna().all(axis=1) & (X["tenure"] >= 0) & (X["MonthlyCharges"] >= 0)
    if valid.mean() < 0.5:
        raise ValueError("More than half the rows have an unreadable tenure or monthly charge - "
                         "check the column mapping.")
    n_dropped = int((~valid).sum())
    if n_dropped:
        notes.append(f"{n_dropped:,} rows were skipped because tenure or monthly charge was "
                     "missing or negative.")

    provided = [c for c in REQUIRED]
    if mapping.get("TotalCharges"):
        provided.append("TotalCharges")
    total_missing = X["TotalCharges"].isna()
    X.loc[total_missing, "TotalCharges"] = X["tenure"] * X["MonthlyCharges"]
    if not mapping.get("TotalCharges"):
        notes.append("No total-charges column: estimated as tenure x monthly charge.")

    defaults, cats = meta["defaults"], meta["categories"]
    for col in lib.CATEGORICAL:
        src = mapping.get(col)
        if src:
            canon, share = _canon_categorical(df[src], cats[col])
            if share >= 0.5:
                provided.append(col)
                X[col] = canon.fillna(defaults[col])
                if share < 0.98:
                    notes.append(f"'{src}': {1 - share:.0%} of values were not recognised and "
                                 f"were set to '{defaults[col]}'.")
                continue
            notes.append(f"'{src}' looks different from what the model expects "
                         f"({', '.join(cats[col][:3])}...) - ignored.")
        X[col] = defaults[col]

    # Keep service flags logically consistent with how the training data encodes them.
    if "InternetService" in provided:
        no_net = X["InternetService"] == "No"
        for col in lib.ADDON_SERVICES:
            X.loc[no_net, col] = "No internet service"
    if "PhoneService" in provided:
        X.loc[X["PhoneService"] == "No", "MultipleLines"] = "No phone service"

    y = None
    if mapping.get(TARGET_FIELD):
        parsed = parse_target(df[mapping[TARGET_FIELD]])
        if parsed.loc[valid].notna().mean() >= 0.95:
            y = parsed
        else:
            notes.append("The churn column could not be read as Yes/No - analysing without it.")

    ids = (df[mapping[ID_FIELD]].astype(str) if mapping.get(ID_FIELD)
           else pd.Series([f"Row {i + 1}" for i in range(len(df))], index=df.index))

    keep = valid.copy()
    if y is not None:
        keep &= y.notna()
        n_dropped = int((~keep).sum())
    X = X.loc[keep, lib.RAW_FEATURES].reset_index(drop=True)
    out_y = y.loc[keep].astype(int).reset_index(drop=True) if y is not None else None
    return Prepared(X, X["MonthlyCharges"].copy(), ids.loc[keep].reset_index(drop=True),
                    out_y, provided, notes, n_dropped)


# --------------------------------------------------------------------------- #
# Modelling
# --------------------------------------------------------------------------- #
@dataclass
class Analysis:
    scored: pd.DataFrame
    threshold: float
    medium: float
    mode: str                                   # "pretrained" | "retrained"
    metrics: Optional[Dict[str, float]]
    importance: Optional[pd.Series]
    segments: pd.DataFrame
    prepared: Prepared


def can_retrain(prep: Prepared) -> bool:
    if prep.y is None or len(prep.y) < MIN_ROWS_RETRAIN:
        return False
    return int(prep.y.sum()) >= MIN_CLASS_RETRAIN and int((1 - prep.y).sum()) >= MIN_CLASS_RETRAIN


def suggested_action(X: pd.DataFrame, tier: pd.Series, provided: List[str]) -> pd.Series:
    has = lambda c: c in provided
    false = pd.Series(False, index=X.index)
    rules = [
        (X["tenure"] <= 6, "Onboarding call + early-life offer"),
        ((X["Contract"] == "Month-to-month") if has("Contract") else false,
         "Offer a 12/24-month plan with incentive"),
        ((~X["PaymentMethod"].isin(lib.AUTOPAY_METHODS)) if has("PaymentMethod") else false,
         "Promote autopay with a bill credit"),
        (((X["InternetService"] != "No") & (X["TechSupport"] == "No")) if has("TechSupport") and has("InternetService") else false,
         "Offer a free tech-support trial"),
    ]
    action = np.select([c for c, _ in rules], [a for _, a in rules], default="Proactive check-in call")
    return pd.Series(np.where(tier == "Low", "Monitor", action), index=X.index)


def segment_table(prep: Prepared, p: np.ndarray) -> pd.DataFrame:
    frame = prep.X.copy()
    frame["Tenure band"] = pd.cut(frame["tenure"], TENURE_BINS, labels=TENURE_LABELS).astype(str)
    frame["p"] = p
    if prep.y is not None:
        frame["actual"] = prep.y.values
    overall, min_size = p.mean(), max(30, int(0.03 * len(frame)))
    rows = []
    for feat in SEGMENT_FEATURES:
        if feat != "Tenure band" and feat not in prep.provided:
            continue
        for value, g in frame.groupby(feat, observed=True):
            if len(g) >= min_size:
                rows.append({"feature": feat, "segment": str(value), "customers": len(g),
                             "avg_risk": g["p"].mean(), "lift": g["p"].mean() / overall,
                             "actual_rate": g["actual"].mean() if "actual" in g else np.nan})
    return pd.DataFrame(rows)


def analyze(prep: Prepared, meta: dict, pretrained, retrain: bool) -> Analysis:
    X, y = prep.X, prep.y
    importance = None
    if retrain and can_retrain(prep):
        pipe = lib.get_candidate_models()["Soft-Voting Ensemble"]
        cv = StratifiedKFold(5, shuffle=True, random_state=lib.RANDOM_STATE)
        p = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]  # honest: every row scored out-of-fold
        threshold, mode = lib.best_f1_threshold(y, p), "retrained"
        fitted = clone(pipe).fit(X, y)
        sample = X.sample(min(len(X), 1500), random_state=lib.RANDOM_STATE)
        perm = permutation_importance(fitted, sample, y.loc[sample.index], scoring="roc_auc",
                                      n_repeats=3, random_state=lib.RANDOM_STATE, n_jobs=-1)
        importance = pd.Series(perm.importances_mean, index=X.columns).sort_values(ascending=False)
    else:
        p = pretrained.predict_proba(X)[:, 1]
        threshold, mode = meta["threshold"], "pretrained"

    medium = threshold / 2
    tier = pd.Series(np.select([p >= threshold, p >= medium], ["High", "Medium"], "Low"))
    metrics = None
    if y is not None:
        flag = (p >= threshold).astype(int)
        metrics = {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
                   "precision": precision_score(y, flag, zero_division=0),
                   "recall": recall_score(y, flag), "f1": f1_score(y, flag),
                   "actual_rate": float(y.mean())}
    scored = pd.DataFrame({
        "customer": prep.ids.values, "risk": p, "tier": tier.values,
        "monthly_revenue": prep.mrr.values, "value_at_risk": p * prep.mrr.values,
        "tenure": X["tenure"].values,
        "action": suggested_action(X, tier, prep.provided).values})
    if y is not None:
        scored["actually_churned"] = y.values
    scored = scored.sort_values("value_at_risk", ascending=False).reset_index(drop=True)
    return Analysis(scored, threshold, medium, mode, metrics, importance,
                    segment_table(prep, p), prep)


# --------------------------------------------------------------------------- #
# Projections + recommendations
# --------------------------------------------------------------------------- #
def campaign_curve(scored: pd.DataFrame, success_rate: float, cost_per_contact: float,
                   months_value: int) -> pd.DataFrame:
    """Net benefit of contacting the top-k customers, ranked by value at risk.

    benefit_i = P(churn_i) x save-rate x monthly revenue_i x months of revenue kept
    cost      = contacts x cost per contact
    (expected values; they rely on the three editable assumptions)
    """
    ev = scored["value_at_risk"].to_numpy()          # already sorted high -> low
    benefit = np.cumsum(ev) * success_rate * months_value
    k = np.arange(1, len(ev) + 1)
    cost = k * cost_per_contact
    return pd.DataFrame({"contacted": k, "share": k / len(ev), "benefit": benefit,
                         "cost": cost, "net": benefit - cost})


def best_campaign(curve: pd.DataFrame) -> pd.Series:
    row = curve.loc[curve["net"].idxmax()]
    return row if row["net"] > 0 else curve.iloc[0] * 0


def recommend(an: Analysis, cur: str, success_rate: float, cost: float, months: int) -> List[dict]:
    recs, sc = [], an.scored
    curve = campaign_curve(sc, success_rate, cost, months)
    best = best_campaign(curve)
    if best["contacted"] > 0:
        roi = best["net"] / best["cost"] if best["cost"] else 0
        recs.append({"title": f"Run a retention campaign on the top {int(best['contacted']):,} customers",
                     "detail": (f"These {best['share']:.0%} of customers, ranked by revenue at risk, are the "
                                f"most profitable to contact. Under your assumptions the campaign returns about "
                                f"{best['net']:,.0f} {cur} net (ROI {roi:.1f}x)."), "kind": "campaign"})
    else:
        recs.append({"title": "A broad campaign does not pay back under current assumptions",
                     "detail": "Lower the contact cost, raise the expected save rate, or target only the highest-value customers.",
                     "kind": "campaign"})
    seg = an.segments
    if not seg.empty:
        seg = seg[(seg["lift"] > 1.15) & ~(seg["feature"].isin(["TechSupport", "OnlineSecurity"]) & (seg["segment"] != "No"))]
        for _, r in seg.sort_values("lift", ascending=False).head(3).iterrows():
            recs.append({"title": f"Focus on {r['feature']}: {r['segment']}",
                         "detail": (f"Predicted churn {r['avg_risk']:.0%} ({r['lift']:.1f}x your average) across "
                                    f"{int(r['customers']):,} customers. {PLAYBOOK[r['feature']]}"), "kind": "segment"})
    if an.mode == "pretrained":
        txt = "Results come from a model trained on public sample data, so treat them as indicative. "
        if an.metrics and an.metrics["roc_auc"] < 0.65:
            txt += (f"On your history it ranks customers poorly (AUC {an.metrics['roc_auc']:.2f}); "
                    "train on your own data for reliable results.")
        elif an.metrics:
            txt += f"On your history it reaches AUC {an.metrics['roc_auc']:.2f}."
        else:
            txt += "Upload past customers with a Churn column to train a model on your own data."
        recs.append({"title": "Improve accuracy with your own history", "detail": txt, "kind": "data"})
    if an.prepared.completeness < 0.6:
        recs.append({"title": "Add more customer fields for sharper insights",
                     "detail": (f"Only {len(an.prepared.provided)} of {len(lib.RAW_FEATURES)} fields were found. "
                                "Contract type, payment method and services are the biggest drivers."), "kind": "data"})
    return recs