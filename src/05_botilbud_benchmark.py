"""Botilbud: exploratory peer benchmark, not a VAT recovery estimate.
Run in project root: python src/05_botilbud_benchmark.py
Optional --pilot for 2025 alone. No source files are overwritten.
"""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
KEY = ["municipality", "year"]
X = ["fulltime_services_handle", "municipal_purchases_dkk", "regional_purchases_dkk"]
Y = "private_4_0_dkk"
MODELS = ["baseline", "adjusted"]

def benchmark(data, pilot=False):
    data = data.copy()
    if data.duplicated(KEY).any():
        raise ValueError("Duplicate municipality/year.")
    expected_years = {2025} if pilot else set(range(2018, 2026))
    if set(data.year) != expected_years or not data.groupby("year").size().eq(98).all():
        raise ValueError("Wrong input panel: use data/processed/historical/botilbud_panel.csv (784 rows).")
    for col in X + [Y]:
        data[col] = pd.to_numeric(data[col], errors="raise")
    data["exclusion_reason"] = ""
    missing = ~np.isfinite(data[X + [Y]]).all(axis=1)
    data.loc[missing, "exclusion_reason"] = "missing/nonfinite input"
    m = data.exclusion_reason.eq("") & data[X[0]].le(0)
    data.loc[m, "exclusion_reason"] = "nonpositive activity"
    m = data.exclusion_reason.eq("") & data[X[1:] + [Y]].lt(0).any(axis=1)
    data.loc[m, "exclusion_reason"] = "negative purchase amount; review adjustment"
    for model in MODELS:
        data[f"{model}_expected_dkk"] = np.nan
    data["adjusted_fit_status"] = "excluded"
    for year, g in data[data.exclusion_reason.eq("")].groupby("year"):
        if len(g) < 20:
            raise ValueError(f"{year}: too few comparable peers")
        for idx, row in g.iterrows():
            train = g.drop(index=idx)
            # Same-year peers, target municipality excluded.
            base = row[X[0]] * np.median(train[Y] / train[X[0]])
            data.loc[idx, "baseline_expected_dkk"] = base
            x = train[X].to_numpy(dtype=float)
            center, scale = x.mean(axis=0), x.std(axis=0)
            if np.any(scale <= 0):
                data.loc[idx, "adjusted_fit_status"] = "constant predictor"
                continue
            design = sm.add_constant((x-center)/scale, has_constant="add")
            if np.linalg.matrix_rank(design) < design.shape[1]:
                data.loc[idx, "adjusted_fit_status"] = "rank deficient"
                continue
            try:
                fit = sm.RLM(train[Y].to_numpy()/1e6, design,
                             M=sm.robust.norms.HuberT()).fit(maxiter=200)
                if fit.fit_history.get("iteration", 200) >= 200:
                    data.loc[idx, "adjusted_fit_status"] = "nonconvergence"
                    continue
                new = np.r_[1, (row[X].to_numpy(dtype=float)-center)/scale].reshape(1,-1)
                val = float(fit.predict(new)[0])*1e6
                if not np.isfinite(val):
                    raise ValueError("nonfinite prediction")
                data.loc[idx, "adjusted_expected_dkk"] = max(0, val)
                data.loc[idx, "adjusted_fit_status"] = "ok"
            except (ValueError, np.linalg.LinAlgError, ZeroDivisionError, FloatingPointError):
                data.loc[idx, "adjusted_fit_status"] = "fit failed"
    for model in MODELS:
        data[f"{model}_gap_dkk"] = data[f"{model}_expected_dkk"] - data[Y]
    metrics = []
    for year, g in data.groupby("year"):
        paired = g.dropna(subset=[f"{m}_gap_dkk" for m in MODELS])
        for model in MODELS:
            e = paired[f"{model}_gap_dkk"]
            metrics.append({"year":year, "model":model, "paired_n":len(e),
                            "municipalities":len(g), "mae_dkk":e.abs().mean(),
                            "median_ae_dkk":e.abs().median(),
                            "rmse_dkk":np.sqrt((e**2).mean()), "bias_dkk":e.mean()})
    return data, pd.DataFrame(metrics)

def persistent(data):
    # Signed differences: positive and negative deviations can cancel.
    # This is NOT a reconstruction of actual reimbursement or past corrections.
    subset = data[data.year.between(2022,2025)]
    out = []
    for municipality, g in subset.groupby("municipality"):
        row = {"municipality":municipality, "target_years":4}
        for model in MODELS:
            e = g.set_index("year")[f"{model}_gap_dkk"].reindex(range(2022,2026))
            row.update({f"{model}_valid_years":int(e.count()),
                        f"{model}_positive_gap_years":int(e.gt(0).sum()),
                        f"{model}_signed_gap_2022_2025_dkk":e.sum(min_count=4),
                        f"{model}_gap_2025_dkk":e.loc[2025]})
        out.append(row)
    return pd.DataFrame(out).sort_values("adjusted_signed_gap_2022_2025_dkk",ascending=False,na_position="last")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true", help="Only test 2025.")
    args = parser.parse_args()
    base = ROOT / "data/processed"
    if not args.pilot:
        base = base / "historical"
    output = ROOT / "outputs" / ("benchmark_pilot" if args.pilot else "benchmark_historical")
    output.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(base / "botilbud_panel.csv", encoding="utf-8-sig")
    results, metrics = benchmark(data, pilot=args.pilot)
    results.to_csv(output/"botilbud_peer_benchmark.csv",index=False,encoding="utf-8-sig")
    metrics.to_csv(output/"botilbud_model_comparison.csv",index=False,encoding="utf-8-sig")
    if not args.pilot:
        persistent(results).to_csv(output/"botilbud_persistent_gaps.csv",index=False,encoding="utf-8-sig")
    print(metrics.round(0).to_string(index=False))
    print("Screening only: gaps in registered private purchases, not missing VAT.")
    print("Output:", output)

if __name__ == "__main__":
    main()
