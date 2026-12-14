
"""Download the same selections as the manual exports; never overwrite originals."""
import argparse
import importlib
import io
import json
import re
from pathlib import Path
import pandas as pd
import requests

build = importlib.import_module("02_build_dataset")
BASE="https://api.statbank.dk/v1"
DEST=build.ROOT/"data/api"

def norm(x):
    return " ".join(str(x).strip().casefold().split())

def resolve(values, wanted):
    # Prefer exact text/code; for combined SIU labels allow matching the stable prefix.
    options = [(str(v["id"]),str(v["text"])) for v in values]
    result=[]
    for w in wanted:
        matches = [c for c,t in options if norm(w) in (norm(c),norm(t))]
        if not matches and re.match(r"^\d{5}-\d{3}\b",w):
            prefix=w.split()[0]
            matches=[c for c,t in options if c==prefix or t.startswith(prefix+" ")]
        if len(set(matches))!=1:
            return None
        result.append(matches[0])
    return result

def download(name, session):
    table=name.split("_")[0]
    manual=build.read_export(name)
    meta=session.get(f"{BASE}/tableinfo",params={"id":table,"lang":"da"},timeout=45)
    meta.raise_for_status()
    info=meta.json()
    (DEST/f"{name}_tableinfo.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
    keys=build.SCHEMAS[name]
    selected={}
    mappings={}
    for k in keys:
        want=manual[k].unique().tolist()
        matches=[]
        for var in info["variables"]:
            codes=resolve(var["values"],want)
            if codes is not None:
                matches.append((var,codes))
        if len(matches)!=1:
            raise ValueError(f"{name}: kan ikke entydigt matche {k} i API-metadata; {len(matches)} muligheder.")
        var,codes=matches[0]
        if var["id"] in selected:
            raise ValueError("Samme API-variabel valgt to gange")
        selected[var["id"]]={"code":var["id"],"values":codes}
        mappings[var["id"]]=(k,dict(zip(codes,want)))
    if len(selected)!=len(info["variables"]):
        raise ValueError(f"{name}: API har ekstra dimensioner; kontrollér metadata")
    payload={"table":table,"format":"CSV","lang":"da","valuePresentation":"Code","variables":list(selected.values())}
    (DEST/f"{name}_request.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    response=session.post(f"{BASE}/data",json=payload,timeout=120)
    response.raise_for_status()
    raw=response.content
    (DEST/f"{name}_response.csv").write_bytes(raw)
    try: content=raw.decode("utf-8-sig")
    except UnicodeDecodeError: content=raw.decode("cp1252")
    df=pd.read_csv(io.StringIO(content),sep=";",dtype=str,keep_default_na=False)
    colmap={norm(c):c for c in df.columns}
    out=pd.DataFrame()
    for varid,(key,labels) in mappings.items():
        if norm(varid) not in colmap:
            raise ValueError(f"{name}: API-kolonne {varid} mangler")
        out[key]=df[colmap[norm(varid)]].map(labels)
        if out[key].isna().any():
            raise ValueError(f"{name}: ukendt API-kode i {key}")
    if norm("INDHOLD") not in colmap:
        raise ValueError(f"{name}: INDHOLD mangler")
    out["raw_value"]=df[colmap[norm("INDHOLD")]].str.strip()
    if out.duplicated(keys).any():
        raise ValueError(f"{name}: API-dubletter")
    out.to_csv(DEST/f"{name}.csv",index=False,encoding="utf-8-sig")
    comparison=manual.merge(out,on=keys,how="outer",indicator=True,suffixes=("_manual","_api"),validate="one_to_one")
    a=pd.to_numeric(comparison.raw_value_manual.str.replace(",",".",regex=False),errors="coerce")
    b=pd.to_numeric(comparison.raw_value_api.str.replace(",",".",regex=False),errors="coerce")
    comparison["same_numeric_or_missing"]=(a.eq(b)|(a.isna()&b.isna())) & comparison["_merge"].eq("both")
    differences=comparison[~comparison.same_numeric_or_missing]
    differences.to_csv(DEST/f"{name}_differences.csv",index=False,encoding="utf-8-sig")
    return {"source":name,"manual_cells":len(manual),"api_cells":len(out),"differences":len(differences)}

if __name__=="__main__":
    DEST.mkdir(parents=True,exist_ok=True)
    s=requests.Session()
    results=[]
    for name in build.SCHEMAS:
        print("Henter",name,flush=True)
        results.append(download(name,s))
    pd.DataFrame(results).to_csv(DEST/"api_comparison.csv",index=False,encoding="utf-8-sig")
    print(pd.DataFrame(results).to_string(index=False))
