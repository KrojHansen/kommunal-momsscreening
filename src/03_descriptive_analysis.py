
"""Descriptive pilot, not an estimate of actual missed VAT."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs"
b=pd.read_csv(ROOT/"data/processed/botilbud_panel.csv")
d=pd.read_csv(ROOT/"data/processed/dagtilbud_panel.csv")
b=b[b.year.eq(2025)].copy()
d=d[d.year.eq(2025)].copy()
# Large accounting volumes outside the target ownership code: not automatically private or wrong.
b["positive_other_owner_4_0_dkk"]=b.other_owner_4_0_dkk.clip(lower=0)
b["other_owner_4_0_share"]=b.other_owner_4_0_dkk.div((b.other_owner_4_0_dkk+b.private_4_0_dkk).where((b.other_owner_4_0_dkk+b.private_4_0_dkk)>0))
b.sort_values("positive_other_owner_4_0_dkk",ascending=False).to_csv(OUT/"botilbud_account_review.csv",index=False,encoding="utf-8-sig")
# Simple benchmark: national median private expenditure per handle-FTE (not adjusted for organization).
valid=b.fulltime_services_handle.gt(0)&b.private_4_0_dkk.ge(0)
b["peer_median_private_per_fte_dkk"]=float("nan")
for idx in b.index[valid]:
    b.loc[idx,"peer_median_private_per_fte_dkk"]=b.loc[valid & (b.index!=idx),"private_dkk_per_fulltime_service"].median()
b["illustrative_expected_private_dkk"]=b.fulltime_services_handle*b.peer_median_private_per_fte_dkk
b["illustrative_expenditure_gap_dkk"]=b.illustrative_expected_private_dkk-b.private_4_0_dkk
b["relative_gap"]=b.illustrative_expenditure_gap_dkk.div(b.illustrative_expected_private_dkk.where(b.illustrative_expected_private_dkk>0))
b.sort_values("illustrative_expenditure_gap_dkk",ascending=False).to_csv(OUT/"botilbud_unadjusted_benchmark.csv",index=False,encoding="utf-8-sig")
d.sort_values("total_recorded_dkk",ascending=False).to_csv(OUT/"dagtilbud_descriptive.csv",index=False,encoding="utf-8-sig")
for df,x,y,xlab,ylab,name in [
    (b,"fulltime_services_handle","private_4_0_dkk","Fuldtidsydelser (handlekommune)","Bogført art 4.0, ejerforhold 4 (mio. kr.)","botilbud_activity"),
    (d,"children_total","total_recorded_dkk","Fuldtidsomregnede børn (samme bopæls- og pasningskommune)","Bogførte tilskud, gruppering 002–004 (mio. kr.)","dagtilbud_activity")]:
    f,ax=plt.subplots(figsize=(9,5.5))
    ax.scatter(df[x],df[y]/1e6,alpha=.72)
    ax.set(xlabel=xlab,ylabel=ylab,title="Kommunernes aktivitets- og regnskabstal, 2025")
    ax.grid(alpha=.2)
    if name=="botilbud_activity":
        for _,r in b.nlargest(3,"illustrative_expenditure_gap_dkk").iterrows():
            ax.annotate(r.municipality,(r[x],r[y]/1e6),xytext=(5,5),textcoords="offset points")
    f.text(.01,.01,"Kilde: Statistikbanken. Ingen observation af faktisk momsrefusion pr. funktion.",fontsize=8)
    f.tight_layout(rect=(0,.04,1,1))
    f.savefig(OUT/f"{name}.png",dpi=160)
    plt.close(f)
print("Deskriptiv analyse gemt i outputs.")
