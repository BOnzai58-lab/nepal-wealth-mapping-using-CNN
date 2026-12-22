"""Step 6: model ladder + ablation under district-grouped 5-fold spatial CV.

Outputs (outputs/):
  folds.csv             cluster -> fold (same folds for every model)
  oof_predictions.csv   out-of-fold prediction of every model for every cluster
  metrics.csv           R2, RMSE, MAE, Pearson, Spearman, quintile and poor/non-poor accuracy
  ablation.csv          delta R2 vs the full model, with 95% bootstrap intervals
  subgroups.csv         R2 and RMSE by urban/rural and by migration level
  final_model.pkl       full model refit on all clusters (for grid inference)

Rule: nothing from the test fold is used for scaling, imputation, thresholds or tuning.
"""
import pickle

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (balanced_accuracy_score, matthews_corrcoef, mean_absolute_error,
                             mean_squared_error, r2_score)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline

import config as C

TARGET = "wealth"


# ---------- feature groups ----------
def groups(df):
    have = lambda cols: [c for c in cols if c in df.columns]
    g = {
        "ntl": have(["ntl_log", "ntl_cloudfree_obs"]),
        "optical": have(["s2_b2", "s2_b3", "s2_b4", "s2_b8", "s2_b11", "s2_b12", "ndvi", "ndbi", "ndwi"]),
        "emb": sorted(c for c in df.columns if c.startswith("emb_")),
        "built": have(["bld_presence", "bld_height", "pop_log", "road_dist_log"]),
        "terrain": have(["elev", "slope"]),
        "mig": have(["migration_rate"]),
        "urban": ["is_urban"],
    }
    return g


from models import Blend, ProvinceMean, gbm, ridge


def ladder(g):
    eng = g["ntl"] + g["optical"] + g["built"] + g["terrain"] + g["urban"]
    full = eng + g["emb"] + g["mig"]
    drop = lambda cols: [c for c in full if c not in cols]
    m = {
        "B0_province_mean": (["province", "is_urban"], ProvinceMean()),
        "B1_nightlights": (g["ntl"][:1], make_pipeline(SimpleImputer(), LinearRegression())),
        "B2_engineered_gbm": (eng, gbm()),
        "B3_embeddings_ridge": (g["emb"], ridge()) if g["emb"] else None,
        "M1_full": (full, Blend()),
        # ablations of M1
        "A_no_migration": (drop(g["mig"]), Blend()) if g["mig"] else None,
        "A_no_nightlights": (drop(g["ntl"]), Blend()),
        "A_no_embeddings": (drop(g["emb"]), Blend()) if g["emb"] else None,
        "A_image_only": (g["optical"] + g["emb"], Blend()),
        "A_structured_only": (g["ntl"] + g["built"] + g["terrain"] + g["urban"] + g["mig"], Blend()),
    }
    return {k: v for k, v in m.items() if v is not None and len(v[0]) > 0}


# ---------- evaluation ----------
def make_folds(df):
    gkf = GroupKFold(n_splits=C.N_FOLDS, shuffle=True, random_state=C.SEED)
    fold = np.zeros(len(df), dtype=int)
    for k, (_, te) in enumerate(gkf.split(df, groups=df["district"])):
        fold[te] = k
    # leakage check: no district in more than one fold
    assert (df.assign(fold=fold).groupby("district")["fold"].nunique() == 1).all()
    return fold


def class_metrics(y, p, ytr):
    q = np.quantile(ytr, [0.2, 0.4, 0.6, 0.8])           # thresholds from TRAINING clusters only
    qt, qp = np.digitize(y, q), np.digitize(p, q)
    poor_t, poor_p = y < q[1], p < q[1]                  # bottom 40% = low-wealth
    return {"quintile_acc": np.mean(qt == qp), "adj_quintile_acc": np.mean(np.abs(qt - qp) <= 1),
            "poor_acc": np.mean(poor_t == poor_p),
            "poor_bal_acc": balanced_accuracy_score(poor_t, poor_p),
            "poor_mcc": matthews_corrcoef(poor_t, poor_p)}


def reg_metrics(y, p):
    return {"r2": r2_score(y, p), "rmse": mean_squared_error(y, p) ** 0.5,
            "mae": mean_absolute_error(y, p), "pearson_r": pearsonr(y, p)[0],
            "spearman": spearmanr(y, p)[0]}


def bootstrap_delta(y, p_full, p_abl, n=2000, seed=C.SEED):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(y), (n, len(y)))
    d = np.array([r2_score(y[i], p_full[i]) - r2_score(y[i], p_abl[i]) for i in idx])
    return np.percentile(d, [2.5, 97.5])


def main():
    df = pd.read_csv(C.PROC / "training_table.csv")
    df = df.dropna(subset=[TARGET, "district"]).reset_index(drop=True)
    df["is_urban"] = (df["urban_rural"] == "U").astype(int)
    df["fold"] = make_folds(df)
    df[["cluster_id", "district", "fold"]].to_csv(C.OUT / "folds.csv", index=False)
    print("Fold sizes:", df["fold"].value_counts().sort_index().tolist())

    g = groups(df)
    models = ladder(g)
    y = df[TARGET].to_numpy()
    oof = pd.DataFrame({"cluster_id": df["cluster_id"], "y": y, "fold": df["fold"]})
    rows = []
    for name, (cols, est) in models.items():
        pred = np.zeros(len(df))
        fold_r2, cm, fold_models = [], [], []
        for k in range(C.N_FOLDS):
            tr, te = df["fold"] != k, df["fold"] == k
            m = clone(est).fit(df.loc[tr, cols], y[tr])
            fold_models.append(m)
            pred[te] = m.predict(df.loc[te, cols])
            fold_r2.append(r2_score(y[te], pred[te]))
            cm.append(class_metrics(y[te], pred[te], y[tr]))
        oof[name] = pred
        if name == "M1_full":
            m1_fold_models = fold_models
        r = {"model": name, "n_features": len(cols), **reg_metrics(y, pred),
             "r2_fold_mean": np.mean(fold_r2), "r2_fold_sd": np.std(fold_r2),
             **pd.DataFrame(cm).mean().to_dict()}
        rows.append(r)
        print(f"{name:22s} R2={r['r2']:.3f} (folds {r['r2_fold_mean']:.3f}±{r['r2_fold_sd']:.3f}) "
              f"r={r['pearson_r']:.3f} poor_acc={r['poor_acc']:.3f} quint={r['quintile_acc']:.3f}")

    met = pd.DataFrame(rows)
    met.to_csv(C.OUT / "metrics.csv", index=False)
    oof.to_csv(C.OUT / "oof_predictions.csv", index=False)

    # ablation: delta R2 of full model over each ablation, with bootstrap CI
    ab = []
    for name in [c for c in oof.columns if c.startswith("A_")]:
        lo, hi = bootstrap_delta(y, oof["M1_full"].to_numpy(), oof[name].to_numpy())
        ab.append({"ablation": name,
                   "delta_r2": r2_score(y, oof["M1_full"]) - r2_score(y, oof[name]),
                   "ci_low": lo, "ci_high": hi})
    pd.DataFrame(ab).to_csv(C.OUT / "ablation.csv", index=False)

    # subgroups: urban/rural, and high vs low migration (top quartile of districts)
    sub = []
    labels = {"urban": df["is_urban"] == 1, "rural": df["is_urban"] == 0}
    if g["mig"]:
        hi = df["migration_rate"] >= df["migration_rate"].quantile(0.75)
        labels.update({"high_migration": hi, "other_migration": ~hi})
    for lab, mask in labels.items():
        for name in ["B1_nightlights", "A_no_migration", "M1_full"]:
            if name in oof and mask.sum() > 5:
                sub.append({"group": lab, "model": name, "n": int(mask.sum()),
                            "r2": r2_score(y[mask], oof.loc[mask, name]),
                            "rmse": mean_squared_error(y[mask], oof.loc[mask, name]) ** 0.5,
                            "mean_residual": float(np.mean(y[mask] - oof.loc[mask, name]))})
    pd.DataFrame(sub).to_csv(C.OUT / "subgroups.csv", index=False)

    # refit full model on all clusters for grid inference
    cols, est = models["M1_full"]
    final = clone(est).fit(df[cols], y)
    with open(C.OUT / "final_model.pkl", "wb") as f:
        pickle.dump({"model": final, "fold_models": m1_fold_models, "features": cols,
                     "target": TARGET, "r2_oof": r2_score(y, oof["M1_full"])}, f)
    print("\nSaved metrics.csv, ablation.csv, subgroups.csv, oof_predictions.csv, final_model.pkl")


if __name__ == "__main__":
    main()
