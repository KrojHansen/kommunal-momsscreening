"""Historical day-care subsidy screening, 2022–2023.
Rates for 2022 are published monthly amounts multiplied by 12.
Observed ratios in 2024–2025 are descriptive only, without matched rates.
No actual VAT recovered is observed. No missing VAT estimate.
"""
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
RATES={"operating":.05,"administration":.20,"building":.05}
RULE_URL="https://www.retsinformation.dk/eli/lta/2022/946"

def analyze(panel, rates, year):
    if year not in (2022, 2023):
        raise ValueError("Only 2022 and 2023 have matching verified rates in this step")
    p=panel.loc[panel.year.eq(year)].copy()
    r=rates.loc[rates.year.eq(year)].copy()
    r['municipality']=r.municipality.replace({'Vesthimmerland':'Vesthimmerlands','Århus':'Aarhus'})
    assert len(p)==len(r)==98 and p.municipality.is_unique and r.municipality.is_unique
    assert set(p.municipality)==set(r.municipality), 'Municipality coverage mismatch'
    df=p.merge(r,on=['municipality','year'],validate='one_to_one')
    records=[]
    for _,row in df.iterrows():
        for kind,rate in RATES.items():
            c=np.array([row.children_0_2,row.children_3_5],dtype=float)
            s=np.array([row[f'{kind}_0_2'],row[f'{kind}_3_5']],dtype=float)
            obs=row[f'{kind}_recorded_dkk']
            # Zero rates with children are ambiguous, not proof of no entitlement.
            valid=bool(np.all(np.isfinite(c)) and np.all(c>=0) and np.all(np.isfinite(s)) and np.all(s>=0) and np.all((c==0)|(s>0)) and np.isfinite(obs) and obs>=0 and c.sum()>0)
            gross=float(c@s) if valid else np.nan
            net=gross*(1-rate); theoretical=gross*rate
            gap=obs-net if valid else np.nan
            netmax=s.max()*(1-rate) if valid else np.nan
            records.append(dict(municipality=row.municipality,year=year,subsidy=kind,grouping={'operating':'002','administration':'003','building':'004'}[kind],children_0_2=c[0],children_3_5=c[1],annual_rate_0_2_dkk=s[0],annual_rate_3_5_dkk=s[1],vat_rate_gross=rate,recorded_dkk=obs,model_gross_dkk=gross,model_net_dkk=net,theoretical_vat_dkk=theoretical,net_gap_dkk=gap,net_gap_relative=gap/net if valid and net>0 else np.nan,gap_vs_theoretical_vat=gap/theoretical if valid and theoretical>0 else np.nan,extra_children_equivalent_at_max_net_rate=max(0,gap)/netmax if valid and netmax>0 else np.nan,usable=valid,source_url=row.source_url,source_page=row.source_page,rule_url=RULE_URL))
    detail=pd.DataFrame(records)
    summary=[]
    for m,g in detail.groupby('municipality',sort=True):
        complete=bool(g.usable.all()); a=g.set_index('subsidy'); count=a.children_0_2.iloc[0]+a.children_3_5.iloc[0]
        total=lambda col: g[col].sum(min_count=3) if complete else np.nan
        gross=total('model_gross_dkk'); net=total('model_net_dkk'); obs=total('recorded_dkk'); gap=total('net_gap_dkk'); vat=total('theoretical_vat_dkk')
        summary.append(dict(municipality=m,year=year,children_total=count,complete=complete,recorded_dkk=obs,model_gross_dkk=gross,model_net_dkk=net,theoretical_vat_dkk=vat,net_gap_dkk=gap,net_gap_relative=gap/net if complete and net>0 else np.nan,gap_vs_theoretical_vat=gap/vat if complete and vat>0 else np.nan,operating_gap_relative=a.loc['operating','net_gap_relative'],building_gap_relative=a.loc['building','net_gap_relative'],administration_gap_relative=a.loc['administration','net_gap_relative'],extra_children_equivalent_lower_scenario=max(0,gap)/sum(max(a.loc[k,'annual_rate_0_2_dkk'],a.loc[k,'annual_rate_3_5_dkk'])*(1-rate) for k,rate in RATES.items()) if complete and gross>0 else np.nan))
    summary=pd.DataFrame(summary)
    # Within-municipality ratios: conditional on the same paid population,
    # published rates, and correctly netted operating subsidies. Allow all age mixes.
    diag=[]
    for m,g in detail.groupby('municipality',sort=True):
        a=g.set_index('subsidy'); o=a.loc['operating']; ad=a.loc['administration']; b=a.loc['building']
        rec={'municipality':m,'year':year}
        cols=['annual_rate_0_2_dkk','annual_rate_3_5_dkk']
        op=o[cols].to_numpy(dtype=float); admin=ad[cols].to_numpy(dtype=float); build=b[cols].to_numpy(dtype=float)
        ok=bool(o.usable and ad.usable and b.usable and o.recorded_dkk>0 and (op>0).all() and (admin>0).all() and (build>0).all())
        rec['ratio_usable']=ok
        if ok:
            admin_gross_ratios=admin/(op*.95)
            building_ratios=build/op
            admin_obs=ad.recorded_dkk/o.recorded_dkk; building_obs=b.recorded_dkk/o.recorded_dkk
            lo,hi=admin_gross_ratios.min()*.8,admin_gross_ratios.max()*.8
            glo,ghi=admin_gross_ratios.min(),admin_gross_ratios.max()
            dist=lambda x,l,h:max(l-x,x-h,0.)
            rec.update(admin_to_operating_observed=admin_obs,admin_to_operating_net_low=lo,admin_to_operating_net_high=hi,admin_to_operating_no_refund_low=glo,admin_to_operating_no_refund_high=ghi,admin_excess_above_net_band_dkk=max(0,ad.recorded_dkk-o.recorded_dkk*hi),admin_distance_net_band=dist(admin_obs,lo,hi),admin_distance_no_refund_band=dist(admin_obs,glo,ghi),building_to_operating_observed=building_obs,building_to_operating_net_low=building_ratios.min(),building_to_operating_net_high=building_ratios.max(),building_distance_net_band=dist(building_obs,building_ratios.min(),building_ratios.max()))
            rec['admin_above_net_band']=admin_obs>hi
            rec['admin_closer_to_no_refund_band']=admin_obs>hi and rec['admin_distance_no_refund_band']<rec['admin_distance_net_band']
        diag.append(rec)
    ratio=pd.DataFrame(diag)
    return detail,summary.merge(ratio,on=['municipality','year'],validate='one_to_one')


def summarize(panel, annual):
    p = panel.loc[panel.year.isin([2022, 2023, 2024, 2025])].copy()
    if len(p) != 392 or p.duplicated(["municipality", "year"]).any():
        raise ValueError("Expected 98 municipalities for each of 2022–2025")
    p["raw_admin_operating_ratio"] = (p.administration_recorded_dkk.where(p.administration_recorded_dkk.ge(0)) / p.operating_recorded_dkk.where(p.operating_recorded_dkk.gt(0)))
    rows = []
    for municipality, g in annual.groupby("municipality", sort=True):
        g = g.set_index("year").sort_index()
        if list(g.index) != [2022, 2023]:
            raise ValueError(f"Missing annual rate check: {municipality}")
        usable = g.ratio_usable.eq(True)
        flag = g.admin_closer_to_no_refund_band.eq(True)
        n = int(usable.sum()); hits = int((usable & flag).sum())
        status = ("incomplete" if n != 2 else "repeat_signal" if hits == 2 else "single_year_signal" if hits == 1 else "no_signal_in_both")
        rec = dict(municipality=municipality, usable_years=n, signal_years=hits, screen_group=status)
        # Sensitivity: an illustrative 5% upward shift in the upper net ratio bound.
        # Not a statistical interval or an error probability.
        rec["years_above_net_band_plus_5pct"] = int((usable & (g.admin_to_operating_observed > 1.05*g.admin_to_operating_net_high)).sum())
        # Illustrative scenario-fit tolerance: distance to no-refund band and
        # building net band <= 10% of each band's upper bound in both years.
        # This is a conservative prioritization heuristic, not validated evidence.
        fit = (usable & flag & (g.admin_distance_no_refund_band <= .10*g.admin_to_operating_no_refund_high) & (g.building_distance_net_band <= .10*g.building_to_operating_net_high))
        rec["scenario_fit_years"] = int(fit.sum())
        rec["review_priority"] = ("focused_ratio_review" if n==2 and hits==2 and fit.all() else "broader_account_review" if n==2 and hits==2 else status)
        # Keep expenditure excess separate from potential refund; do not aggregate it with botilbud.
        rec["signed_admin_excess_vs_net_upper_dkk_2022_2023"] = float((g.admin_to_operating_observed.sub(g.admin_to_operating_net_high)*g.admin_operating_denominator_dkk).sum(min_count=2)) if n == 2 else np.nan
        for y in [2022, 2023]:
            for col in ["ratio_usable", "admin_closer_to_no_refund_band", "admin_to_operating_observed", "admin_to_operating_net_low", "admin_to_operating_net_high", "admin_to_operating_no_refund_low", "admin_to_operating_no_refund_high", "admin_excess_above_net_band_dkk", "building_distance_net_band", "building_to_operating_observed", "building_to_operating_net_low", "building_to_operating_net_high"]:
                rec[f"{col}_{y}"] = g.loc[y, col]
        hist = p.loc[p.municipality.eq(municipality)].set_index("year")
        for y in [2022, 2023, 2024, 2025]:
            rec[f"raw_admin_operating_ratio_{y}"] = hist.loc[y, "raw_admin_operating_ratio"]
            rec[f"administration_recorded_dkk_{y}"] = hist.loc[y, "administration_recorded_dkk"]
        rows.append(rec)
    return pd.DataFrame(rows)

def main():
    p = pd.read_csv(ROOT / 'data/processed/historical/dagtilbud_panel.csv')
    details=[]; summaries=[]
    for year in (2022, 2023):
        rates = pd.read_csv(ROOT / f'data/raw/dagtilbud_tilskudssatser_{year}.csv')
        d,s=analyze(p,rates,year)
        denom=d.loc[d.subsidy.eq('operating'),['municipality','year','recorded_dkk']].rename(columns={'recorded_dkk':'admin_operating_denominator_dkk'})
        s=s.merge(denom,on=['municipality','year'],validate='one_to_one')
        details.append(d); summaries.append(s)
        print(year, 'usable ratios:', int(s.ratio_usable.eq(True).sum()), 'signals:',int(s.admin_closer_to_no_refund_band.eq(True).sum()))
    annual=pd.concat(summaries,ignore_index=True); detail=pd.concat(details,ignore_index=True)
    summary=summarize(p,annual)
    out=ROOT/'outputs/dagtilbud_historical'; out.mkdir(parents=True,exist_ok=True)
    for name,df in [('dagtilbud_2022_2023_group_check',detail),('dagtilbud_2022_2023_annual',annual),('dagtilbud_repeat_screen',summary)]:
        df.to_csv(out/f'{name}.csv',index=False,encoding='utf-8-sig')
    print(summary.screen_group.value_counts().to_string())
    print('Repeat signals (expenditure indicators, not missing VAT):')
    print(summary.loc[summary.screen_group.eq('repeat_signal'),['municipality','signed_admin_excess_vs_net_upper_dkk_2022_2023','years_above_net_band_plus_5pct','scenario_fit_years','review_priority','raw_admin_operating_ratio_2025']].sort_values('signed_admin_excess_vs_net_upper_dkk_2022_2023',ascending=False).to_string(index=False))
    print('2024–2025 observed ratios only; no matched rates.')
    print('Output:',out)
if __name__=='__main__': main()
