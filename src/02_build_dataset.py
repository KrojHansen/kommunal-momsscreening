
from pathlib import Path
import csv
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
PROCESSED = ROOT / "data/processed"
OUT = ROOT / "outputs"
SCHEMAS = {
    "HAND05": ["service","municipality","year"],
    "PBOERN2": ["age","municipality","year"],
    "SIU002": ["year","unit","municipality","grouping"],
    "REGK100_botilbud": ["price_unit","dranst","function","year","owner","art","municipality","grouping"],
    "REGK100_dagtilbud": ["price_unit","art","dranst","function","year","owner","municipality","grouping"],
}
PRIVATE = "Private leverandører af ikke-momsbelagte tjenesteydelser"

def read_export(name):
    p = RAW / (name + ".csv")
    if not p.exists():
        p = RAW / (name + ".csv.csv")
    try:
        s = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        s = p.read_text(encoding="cp1252")
    rows = list(csv.reader(s.splitlines(), delimiter=";"))
    keys = SCHEMAS[name]
    n = len(keys)-1
    i = next(i for i,r in enumerate(rows) if len(r)>n and all(not x.strip() for x in r[:n]) and any(x.strip() for x in r[n:]))
    header = rows[i][n:]
    state = [""]*n
    result = []
    for r in rows[i+1:]:
        if not r:
            break
        for j,x in enumerate(r[:n]):
            if x.strip(): 
                state[j] = x.strip()
                # Reset nested labels when a parent changes.
                state[j+1:] = [""]*(n-j-1)
        if len(r)<=n:
            continue
        if len(r)!=n+len(header) or not all(state):
            raise ValueError(f"{name}: uventet rækkestruktur: {r}")
        result.extend(state.copy()+[h.strip(),v.strip()] for h,v in zip(header,r[n:]))
    df = pd.DataFrame(result,columns=keys+["raw_value"])
    if df.duplicated(keys).any():
        raise ValueError(f"{name}: dubletter")
    return df

def get_tables(api=False):
    if api:
        tables = {n:pd.read_csv(ROOT/"data/api"/f"{n}.csv",dtype=str,keep_default_na=False) for n in SCHEMAS}
    else:
        tables = {n:read_export(n) for n in SCHEMAS}
    mun = set(tables["REGK100_botilbud"]["municipality"])-{"Hele landet"}
    if len(mun)!=98:
        raise ValueError(f"Forventede 98 kommuner i regnskabet, fik {len(mun)}")
    audit = []
    for name,df in tables.items():
        keys=SCHEMAS[name]
        if df.duplicated(keys).any():
            raise ValueError(f"{name}: dubletter")
        orig = df.copy()
        df = df[df.municipality.isin(mun)].copy()
        df["value"] = pd.to_numeric(df.raw_value.str.replace(",",".",regex=False),errors="coerce")
        df["year"] = df.year.astype(int)
        audit.append({"source":name,"municipalities":df.municipality.nunique(),"years":",".join(map(str,sorted(df.year.unique()))),
          "municipal_cells":len(df),"missing_cells":int(df.value.isna().sum()),"zero_cells":int(df.value.eq(0).sum()),
          "negative_cells":int(df.value.lt(0).sum()),"excluded_aggregate_cells":len(orig)-len(df),
          "missing_municipalities":", ".join(sorted(mun-set(df.municipality)))})
        tables[name] = df
        df.to_csv(PROCESSED/f"{name}_long.csv",index=False,encoding="utf-8-sig")
    pd.DataFrame(audit).to_csv(OUT/"data_audit.csv",index=False,encoding="utf-8-sig")
    return tables, sorted(mun)

def strict_sum(s):
    return s.sum(min_count=len(s)) if len(s) else float("nan")

def group_sum(df, keys):
    return df.groupby(keys,dropna=False).value.agg(strict_sum)

def build(api=False):
    PROCESSED.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(exist_ok=True)
    t,mun=get_tables(api)
    key=["municipality","year"]
    years=sorted(t["REGK100_botilbud"].year.unique())
    bot=pd.DataFrame(index=pd.MultiIndex.from_product([mun,years],names=key))
    hand=t["HAND05"]
    bot["fulltime_services_handle"] = hand.set_index(key).value
    r=t["REGK100_botilbud"].copy()
    if not r.price_unit.eq("Løbende priser (1.000 kr.)").all():
        raise ValueError("Uventet prisenhed")
    r.value *= 1000
    priv=r.owner.eq(PRIVATE)
    a40=r.art.str.startswith("4.0 ")
    for name,mask in {
        "private_4_0_dkk":priv & a40,
        "other_owner_4_0_dkk":~priv & a40,
        "unspecified_owner_4_0_dkk":r.owner.eq("Ikke angivet") & a40,
        "self_owned_4_0_dkk":r.owner.eq("Selvejende/private") & a40,
        "municipal_purchases_dkk":r.art.str.startswith("4.7 "),
        "regional_purchases_dkk":r.art.str.startswith("4.8 "),
        "other_services_4_9_dkk":r.art.str.startswith("4.9 "),
        "gross_expenses_accounting_dkk":r.art.eq("Bruttoudgifter"),
    }.items():
        bot[name]=group_sum(r[mask],key)
    # Bruttoudgifter is an accounting aggregate, not a VAT-inclusive gross payment.
    bot["private_share_of_accounting_expenses"]=bot.private_4_0_dkk.div(bot.gross_expenses_accounting_dkk.where(bot.gross_expenses_accounting_dkk>0))
    bot["private_dkk_per_fulltime_service"]=bot.private_4_0_dkk.div(bot.fulltime_services_handle.where(bot.fulltime_services_handle>0))
    s=t["SIU002"].copy()
    s["grouping"]=s.grouping.str.extract(r"53852-(\d{3})")
    for label,prefix in [("Udgift, total (kr.)","siu_expenditure_dkk"),("Personer (antal)","siu_persons")]:
        w=s[s.unit.eq(label)].pivot(index=key,columns="grouping",values="value").reindex(columns=["001","002","003"])
        for g in w: bot[f"{prefix}_{g}"]=w[g]
        bot[f"{prefix}_reported_groups"]=w.notna().sum(axis=1)
        if prefix=="siu_expenditure_dkk":
            bot["siu_expenditure_complete_dkk"]=w.sum(axis=1,min_count=3)
    bot["siu_complete"]=bot.siu_expenditure_complete_dkk.notna()
    # Do not sum SIU persons: one individual may appear in more than one grouping.
    bot["vat_reference_if_net_dkk"]=bot.private_4_0_dkk*0.046/(1-0.046)
    bot.loc[bot.index.get_level_values("year")!=2025,"vat_reference_if_net_dkk"]=float("nan")
    bot=bot.reset_index()
    bot.to_csv(PROCESSED/"botilbud_panel.csv",index=False,encoding="utf-8-sig")
    dayyears=sorted(t["REGK100_dagtilbud"].year.unique())
    day=pd.DataFrame(index=pd.MultiIndex.from_product([mun,dayyears],names=key))
    p=t["PBOERN2"]
    for label,col in [("Daginstitution 0-2 år","children_0_2"),("Daginstitution 3-5 år","children_3_5"),("I alt","children_source_total")]:
        day[col]=p[p.age.eq(label)].set_index(key).value
    day["children_total"]=day[["children_0_2","children_3_5"]].sum(axis=1,min_count=2)
    day["children_total_difference"]=day.children_total-day.children_source_total
    d=t["REGK100_dagtilbud"].copy()
    if not d.price_unit.eq("Løbende priser (1.000 kr.)").all():
        raise ValueError("Uventet prisenhed")
    d.value*=1000
    for g,name,rate in [("002","operating",.05),("003","administration",.20),("004","building",.05)]:
        day[f"{name}_recorded_dkk"]=group_sum(d[d.grouping.eq(g)],key)
        day[f"{name}_vat_reference_if_net_dkk"]=day[f"{name}_recorded_dkk"]*rate/(1-rate)
        day.loc[day.index.get_level_values("year")!=2025,f"{name}_vat_reference_if_net_dkk"]=float("nan")
    cols=[f"{n}_recorded_dkk" for n in ("operating","administration","building")]
    day["total_recorded_dkk"]=day[cols].sum(axis=1,min_count=3)
    day["recorded_dkk_per_child"]=day.total_recorded_dkk.div(day.children_total.where(day.children_total>0))
    day=day.reset_index()
    day.to_csv(PROCESSED/"dagtilbud_panel.csv",index=False,encoding="utf-8-sig")
    print("Bygget:",len(bot),"botilbudsrækker og",len(day),"dagtilbudsrækker")
    return bot,day

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--api",action="store_true",help="Brug normaliserede API-filer i stedet for manuelle eksportfiler.")
    build(parser.parse_args().api)
