"""Extend validated pilot API selections without overwriting the pilot.
Run from project root: python src/04_expand_history.py
"""
from pathlib import Path
import copy
import importlib
import io
import json
import shutil
import tempfile
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

build = importlib.import_module('02_build_dataset')
dl = importlib.import_module('01_download_data')
ROOT = Path(__file__).resolve().parents[1]
API = ROOT / 'data/api'
HIST = API / 'historical'
PROCESSED = ROOT / 'data/processed/historical'
OUT = ROOT / 'outputs/historical'
PERIODS = {'REGK100_botilbud': range(2018, 2026), 'REGK100_dagtilbud': range(2021, 2026)}


def load_json(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def selection(name):
    """Use exactly the pilot's successful selection, extending only the year."""
    info = load_json(API / f'{name}_tableinfo.json')
    payload = load_json(API / f'{name}_request.json')
    pilot = pd.read_csv(API / f'{name}.csv', dtype=str, keep_default_na=False)
    mapping = {}
    for key in build.SCHEMAS[name]:
        wanted = pilot[key].unique().tolist()
        found = []
        for var in info['variables']:
            codes = dl.resolve(var['values'], wanted)
            if codes is not None:
                found.append((var, codes))
        if len(found) != 1:
            raise ValueError(f'{name}: cannot identify API dimension for {key}')
        var, codes = found[0]
        mapping[var['id']] = (key, dict(zip(codes, wanted)))
    year_id = next(v for v, (k, _) in mapping.items() if k == 'year')
    meta_year = next(v for v in info['variables'] if v['id'] == year_id)
    year_codes = dl.resolve(meta_year['values'], [str(y) for y in PERIODS[name]])
    if year_codes is None:
        raise ValueError(f'{name}: historical years missing in saved metadata')
    mapping[year_id] = ('year', dict(zip(year_codes, map(str, PERIODS[name]))))
    return pilot, payload, mapping, year_id, year_codes


def normalize(raw, mapping, keys):
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        content = raw.decode('cp1252')
    df = pd.read_csv(io.StringIO(content), sep=';', dtype=str, keep_default_na=False)
    colmap = {dl.norm(c): c for c in df.columns}
    out = pd.DataFrame()
    for varid, (key, labels) in mapping.items():
        out[key] = df[colmap[dl.norm(varid)]].map(labels)
        if out[key].isna().any():
            raise ValueError(f'Unknown API code in {key}')
    out['raw_value'] = df[colmap[dl.norm('INDHOLD')]].str.strip()
    if out.duplicated(keys).any():
        raise ValueError('Duplicate keys in API response')
    return out[keys + ['raw_value']]


def assert_keys(actual, reference, keys):
    check = reference[keys].merge(actual[keys], on=keys, how='outer', indicator=True, validate='one_to_one')
    if not check['_merge'].eq('both').all():
        raise ValueError(f'Key mismatch: {check._merge.value_counts().to_dict()}')


def numeric(s):
    return pd.to_numeric(s.str.replace(',', '.', regex=False), errors='coerce')


def fetch(name, session):
    pilot, payload, mapping, year_id, codes = selection(name)
    keys = build.SCHEMAS[name]
    pieces = []
    audit = []
    for year, code in zip(PERIODS[name], codes):
        req = copy.deepcopy(payload)
        next(v for v in req['variables'] if v['code'] == year_id)['values'] = [code]
        print(f'Henter {name} {year}', flush=True)
        (HIST / f'{name}_{year}_request.json').write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding='utf-8')
        response = session.post(f'{dl.BASE}/data', json=req, timeout=(15, 120))
        response.raise_for_status()
        (HIST / f'{name}_{year}_response.csv').write_bytes(response.content)
        frame = normalize(response.content, mapping, keys)
        reference = pilot.assign(year=str(year))
        assert_keys(frame, reference, keys)
        if year == 2025:
            c = pilot.merge(frame, on=keys, suffixes=('_pilot', '_new'), validate='one_to_one')
            a, b = numeric(c.raw_value_pilot), numeric(c.raw_value_new)
            same = a.eq(b) | (a.isna() & b.isna() & c.raw_value_pilot.str.strip().eq(c.raw_value_new.str.strip()))
            if not same.all():
                c.loc[~same].to_csv(OUT / f'{name}_2025_differences.csv', index=False, encoding='utf-8-sig')
                raise ValueError(f'{name}: 2025 differs from pilot; check revisions before continuing')
        vals = numeric(frame.raw_value)
        audit.append({'source':name, 'year':year, 'cells':len(frame), 'missing':int(vals.isna().sum()), 'zero':int(vals.eq(0).sum()), 'negative':int(vals.lt(0).sum())})
        pieces.append(frame)
    out = pd.concat(pieces, ignore_index=True)
    out.to_csv(HIST / f'{name}.csv', index=False, encoding='utf-8-sig')
    return out, audit


def build_panels():
    # Original builder reads ROOT/data/api. Use an isolated temporary input root,
    # with historical results written to distinct permanent directories.
    original = build.ROOT, build.PROCESSED, build.OUT
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'data/api'
            target.mkdir(parents=True)
            for name in build.SCHEMAS:
                source = (HIST if name in PERIODS else API) / f'{name}.csv'
                shutil.copyfile(source, target / source.name)
            build.ROOT, build.PROCESSED, build.OUT = root, PROCESSED, OUT
            bot, day = build.build(api=True)
    finally:
        build.ROOT, build.PROCESSED, build.OUT = original
    if len(bot) != 784 or len(day) != 490:
        raise ValueError(f'Unexpected panel sizes: {len(bot)}, {len(day)}')
    # Preserve 2025 pilot rates only. Earlier rates need independent legal review.
    return bot, day


def main():
    for p in (HIST, PROCESSED, OUT):
        p.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.mount('https://', HTTPAdapter(max_retries=Retry(total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=['GET','POST'])))
    audit, detail = [], []
    for name in PERIODS:
        out, a = fetch(name, s)
        audit.extend(a)
        out = out[out.municipality.ne('Hele landet')].copy()
        out['value'] = numeric(out.raw_value)
        for key, g in out.groupby(['year','grouping','art','owner'], dropna=False):
            v = g.value
            detail.append(dict(zip(['year','grouping','art','owner'], key)) | {'source':name,'cells':len(g),'missing':int(v.isna().sum()),'nonzero':int((v.notna() & v.ne(0)).sum()),'total_1000_dkk':v.sum(min_count=len(v))})
    audit = pd.DataFrame(audit)
    audit.to_csv(OUT / 'historical_download_audit.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(detail).to_csv(OUT / 'historical_account_audit.csv', index=False, encoding='utf-8-sig')
    bot, day = build_panels()
    print(audit.to_string(index=False))
    print(f'Historiske paneler: {len(bot)} botilbud, {len(day)} dagtilbud.')
    print('2025 stemmer med pilotudtraek. Historiske kontoregler og satser er endnu ikke valideret.')


if __name__ == '__main__':
    main()
