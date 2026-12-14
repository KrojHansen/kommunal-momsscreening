"""Build the same self-contained screening interface for Streamlit and offline review.
All numeric values and PDFs are read/generated from step 10 outputs; no estimation here.
"""
from pathlib import Path
from io import BytesIO
import base64
import importlib
import json
import zipfile
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
reports = importlib.import_module('11_report_generator')


def b64(value):
    return base64.b64encode(value).decode('ascii')


def build_page(root=ROOT):
    root = Path(root)
    data = reports.load_data(root)
    full = pd.read_csv(root / 'outputs/prioritization/municipality_product_data.csv')
    cases = data['cases'].sort_values(['priority_tier', 'review_queue', 'rank_within_queue'])
    if set(cases.area) != {'botilbud', 'dagtilbud'}:
        raise ValueError('Forventede begge analyseområder i screeningsdata.')
    if full.duplicated(['municipality', 'area']).any():
        raise ValueError('Dubletter i screeningsdata.')
    if set(zip(cases.municipality, cases.area)) != set(zip(full.loc[full.candidate.map(reports.yes), 'municipality'], full.loc[full.candidate.map(reports.yes), 'area'])):
        raise ValueError('Kandidatregister og screeningsdata stemmer ikke.')
    rows, bundles = [], {}
    for r in cases.itertuples(index=False):
        name = reports.report_filename(r.municipality, r.area)
        pdf = reports.generate_report(data, r.municipality, r.area)
        if not pdf.startswith(b'%PDF-'):
            raise ValueError(f'Ugyldig rapport: {name}')
        focused = r.review_queue in ('Botilbud, moderate afvigelser', 'Dagtilbud, målrettet kontrol')
        label = ('Moderat, vedvarende afvigelse' if focused else 'Øvrig vedvarende afvigelse') if r.area == 'botilbud' else ('Målrettet momskontrol' if focused else 'Bred konteringskontrol')
        rows.append(dict(name=r.municipality, area=r.area, priority=r.priority_tier, rank=int(r.rank_within_queue), queue=r.review_queue,
                         label=label, years=int(r.signal_years), usable=int(r.usable_years),
                         stability=f'{int(r.reference_screen_stability)}/{int(r.stability_tests)} scenarier' if focused else None,
                         indicator=float(r.indicator_dkk), balance=float(r.booked_balance_total_dkk),
                         relative=float(r.relative_gap) if r.area=='botilbud' and pd.notna(r.relative_gap) else None,
                         period=r.period, scenario=reports.yes(r.scenario_available),
                         why=list(reports.narrative(data, pd.Series(r._asdict()))),
                         priority_reason=r.priority_reason, next_check=r.next_check,
                         filename=name, pdf=b64(pdf)))
    for area in ('botilbud','dagtilbud'):
        buf=BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for r in rows:
                if r['area']==area:
                    z.writestr(r['filename'],base64.b64decode(r['pdf']))
        bundles[area]=b64(buf.getvalue())
    payload = dict(screened=int(full.municipality.nunique()), candidates=int(cases.municipality.nunique()), analyses=len(full),
                   priority_a=int(cases.priority_tier.eq('A').sum()), rows=rows, bundles=bundles,
                   full_csv=b64((root/'outputs/prioritization/municipality_product_data.csv').read_bytes()))
    # Escape characters that can terminate an application/json script element.
    raw=json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=(Path(__file__).parent/'screening_interface.html').read_text(encoding='utf-8')
    return template.replace('__SCREENING_PAYLOAD__',raw)


if __name__=='__main__':
    import sys
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'reports'/'Kommunal momsscreening.html'
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(build_page(),encoding='utf-8')
    print(f'Interaktiv oversigt: {dest}')
