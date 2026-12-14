"""06_validate_botilbud.py - sensitivity screening, NOT missing VAT.
Run from project with .venv Python. Requires pandas/numpy.
Reads outputs from step 05; never overwrites previous results.
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
YEARS = range(2022, 2026)

def analyse(p):
    p = p.copy().sort_values(["municipality", "year"])
    if p.duplicated(["municipality", "year"]).any():
        raise ValueError("Duplicate municipality/year.")
    if set(p.year) != set(range(2018, 2026)) or len(p) != 784:
        raise ValueError("Expected historical benchmark: 784 rows, 2018-2025.")
    p["remaining_accounting_base_dkk"] = (
        p.gross_expenses_accounting_dkk - p.municipal_purchases_dkk
        - p.regional_purchases_dkk
    )
    p["private_share_remaining"] = p.private_4_0_dkk / p.remaining_accounting_base_dkk.replace(0, np.nan)
    valid = (
        p.remaining_accounting_base_dkk.gt(0)
        & p.gross_expenses_accounting_dkk.gt(0)
        & p.private_4_0_dkk.ge(0)
        & p.private_share_remaining.between(0, 1)
        & p.municipal_purchases_dkk.ge(0)
        & p.regional_purchases_dkk.ge(0)
    )
    p["accounting_benchmark_eligible"] = valid
    p["accounting_peer_share"] = np.nan
    p["accounting_peer_n"] = 0
    for _, h in p.groupby("year"):
        eligible = h.loc[valid.loc[h.index]]
        for i, row in eligible.iterrows():
            peers = eligible.loc[eligible.municipality.ne(row.municipality)]
            if len(peers) >= 20:
                p.loc[i, "accounting_peer_share"] = peers.private_share_remaining.median()
                p.loc[i, "accounting_peer_n"] = len(peers)
    p["accounting_expected_dkk"] = p.remaining_accounting_base_dkk * p.accounting_peer_share
    p["accounting_gap_dkk"] = p.accounting_expected_dkk - p.private_4_0_dkk
    p["common_valid"] = p.adjusted_gap_dkk.notna() & p.accounting_gap_dkk.notna()
    p["both_positive"] = p.common_valid & p.adjusted_gap_dkk.gt(0) & p.accounting_gap_dkk.gt(0)
    # This is a scope warning, not proof of an accounting impossibility:
    # handle municipality, payment municipality and gross base may differ.
    p["adjusted_exceeds_accounting_base"] = p.adjusted_expected_dkk.gt(p.gross_expenses_accounting_dkk)
    p["other_owner_4_0_positive"] = p.other_owner_4_0_dkk.gt(0)
    p["siu_to_accounting_ratio"] = p.siu_expenditure_complete_dkk / p.gross_expenses_accounting_dkk.replace(0, np.nan)

    recent = p.loc[p.year.isin(YEARS)].copy()
    rows = []
    for name, h in recent.groupby("municipality"):
        c = h.loc[h.common_valid]
        latest = h.loc[h.year.eq(2025)].iloc[0]
        a = c.adjusted_gap_dkk.sum(min_count=1)
        b = c.accounting_gap_dkk.sum(min_count=1)
        expected = c.adjusted_expected_dkk.sum(min_count=1)
        rel = a / expected if pd.notna(expected) and expected > 0 else np.nan
        shared = min(a, b) if pd.notna(a) and pd.notna(b) else np.nan
        n = len(c)
        over = int(h.adjusted_exceeds_accounting_base.sum())
        both = int(c.both_positive.sum())
        latest_both = bool(latest.both_positive)
        # Explicit exploratory rule, not a significance threshold or error probability.
        persistent = n == 4 and both >= 3 and latest_both and shared > 0
        moderate = persistent and over == 0 and 0.05 <= rel <= 0.30
        if n < 4:
            label = "incomplete_comparison"
        elif over > 0:
            label = "scope_review_first"
        elif moderate:
            label = "moderate_persistent_screen"
        elif persistent:
            label = "other_persistent_screen"
        else:
            label = "not_persistent_in_both"
        rows.append(dict(municipality=name, common_years=n, both_positive_years=both,
            adjusted_signed_gap_dkk=a, accounting_signed_gap_dkk=b,
            shared_gap_indicator_dkk=shared, adjusted_relative_gap=rel,
            years_expected_exceeds_accounting_base=over, latest_both_positive=latest_both,
            adjusted_gap_2025_dkk=latest.adjusted_gap_dkk,
            accounting_gap_2025_dkk=latest.accounting_gap_dkk,
            private_2025_dkk=latest.private_4_0_dkk,
            other_owner_4_0_2022_2025_signed_dkk=h.other_owner_4_0_dkk.sum(min_count=4),
            other_owner_4_0_2025_dkk=latest.other_owner_4_0_dkk,
            siu_complete_2025=latest.siu_complete,
            siu_to_accounting_ratio_2025=latest.siu_to_accounting_ratio,
            screen_group=label))
    summary = pd.DataFrame(rows).sort_values(["shared_gap_indicator_dkk","municipality"],ascending=[False,True])
    short = summary.loc[summary.screen_group.eq("moderate_persistent_screen")].copy()
    return p, summary, short

def main():
    source = ROOT / "outputs/benchmark_historical/botilbud_peer_benchmark.csv"
    out = ROOT / "outputs/validation"
    out.mkdir(parents=True, exist_ok=True)
    p, summary, short = analyse(pd.read_csv(source))
    p.to_csv(out / "botilbud_annual_crosscheck.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(out / "botilbud_crosscheck_summary.csv", index=False, encoding="utf-8-sig")
    short.to_csv(out / "botilbud_moderate_candidates.csv", index=False, encoding="utf-8-sig")
    print("Screen groups:")
    print(summary.screen_group.value_counts().to_string())
    print("\nModerate persistent candidates (DKK, expenditure gaps ONLY):")
    print(short[["municipality","shared_gap_indicator_dkk","adjusted_relative_gap","both_positive_years"]].round(3).to_string(index=False))
    print("\nNot missing VAT. Both benchmarks reuse accounting data; scope and own provision need independent verification.")
    print("Output:", out)
if __name__ == "__main__":
    main()
