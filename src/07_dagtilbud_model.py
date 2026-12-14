"""2023 pilot: budget rates x observed children vs recorded subsidies.
No observed VAT by function; no estimates of actual missing VAT.
Run from project root, place rates CSV in data/raw.
"""
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
RATES={"operating":.05,"administration":.20,"building":.05}
RULE_URL="https://www.retsinformation.dk/eli/lta/2022/946"

def analyze(panel, rates):
    p=panel.loc[panel.year.eq(2023)].copy()
    r=rates.loc[rates.year.eq(2023)].copy()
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
            records.append(dict(municipality=row.municipality,year=2023,subsidy=kind,grouping={'operating':'002','administration':'003','building':'004'}[kind],children_0_2=c[0],children_3_5=c[1],annual_rate_0_2_dkk=s[0],annual_rate_3_5_dkk=s[1],vat_rate_gross=rate,recorded_dkk=obs,model_gross_dkk=gross,model_net_dkk=net,theoretical_vat_dkk=theoretical,net_gap_dkk=gap,net_gap_relative=gap/net if valid and net>0 else np.nan,gap_vs_theoretical_vat=gap/theoretical if valid and theoretical>0 else np.nan,extra_children_equivalent_at_max_net_rate=max(0,gap)/netmax if valid and netmax>0 else np.nan,usable=valid,source_url=row.source_url,source_page=row.source_page,rule_url=RULE_URL))
    detail=pd.DataFrame(records)
    summary=[]
    for m,g in detail.groupby('municipality',sort=True):
        complete=bool(g.usable.all()); a=g.set_index('subsidy'); count=a.children_0_2.iloc[0]+a.children_3_5.iloc[0]
        total=lambda col: g[col].sum(min_count=3) if complete else np.nan
        gross=total('model_gross_dkk'); net=total('model_net_dkk'); obs=total('recorded_dkk'); gap=total('net_gap_dkk'); vat=total('theoretical_vat_dkk')
        summary.append(dict(municipality=m,year=2023,children_total=count,complete=complete,recorded_dkk=obs,model_gross_dkk=gross,model_net_dkk=net,theoretical_vat_dkk=vat,net_gap_dkk=gap,net_gap_relative=gap/net if complete and net>0 else np.nan,gap_vs_theoretical_vat=gap/vat if complete and vat>0 else np.nan,operating_gap_relative=a.loc['operating','net_gap_relative'],building_gap_relative=a.loc['building','net_gap_relative'],administration_gap_relative=a.loc['administration','net_gap_relative'],extra_children_equivalent_lower_scenario=max(0,gap)/sum(max(a.loc[k,'annual_rate_0_2_dkk'],a.loc[k,'annual_rate_3_5_dkk'])*(1-rate) for k,rate in RATES.items()) if complete and gross>0 else np.nan))
    summary=pd.DataFrame(summary)
    # Within-municipality ratios: conditional on the same paid population,
    # published rates, and correctly netted operating subsidies. Allow all age mixes.
    diag=[]
    for m,g in detail.groupby('municipality',sort=True):
        a=g.set_index('subsidy'); o=a.loc['operating']; ad=a.loc['administration']; b=a.loc['building']
        rec={'municipality':m,'year':2023}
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

def main():
    p=pd.read_csv(ROOT/'data/processed/historical/dagtilbud_panel.csv')
    r=pd.read_csv(ROOT/'data/raw/dagtilbud_tilskudssatser_2023.csv')
    d,s=analyze(p,r)
    out=ROOT/'outputs/dagtilbud_validation'; out.mkdir(parents=True,exist_ok=True)
    d.to_csv(out/'dagtilbud_2023_group_check.csv',index=False,encoding='utf-8-sig')
    s.to_csv(out/'dagtilbud_2023_summary.csv',index=False,encoding='utf-8-sig')
    print('Municipalities:',len(s),'complete checks:',int(s.complete.sum()))
    print('Positive net gap:',int(s.net_gap_dkk.gt(0).sum()))
    print(s.loc[s.complete,['municipality','net_gap_dkk','theoretical_vat_dkk','gap_vs_theoretical_vat']].sort_values('net_gap_dkk',ascending=False).head(10).to_string(index=False))
    print('Administrative ratio above net band and closer to no-refund band:',int(s.admin_closer_to_no_refund_band.eq(True).sum()))
    print('Budget rate check only. Children outside home municipality missing. No actual VAT observed.')
    print('Output:',out)
if __name__=='__main__': main()
