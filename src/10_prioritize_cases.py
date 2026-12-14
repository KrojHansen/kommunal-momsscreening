"""Step 10: conditional gross-payment scenarios and separate review queues.
No observed VAT, estimated recovery, probability or combined monetary ranking.
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FRACTIONS = (10, 25, 50)
ASSUMPTION = ('Antag, at den valgte andel af den bogførte saldo er faktisk '
              'refusionsberettiget bruttoudgift, og at ingen refusion allerede er modtaget '
              'for denne andel. Ingen vurdering af sandsynlighed, frister eller inddrivelighed.')

def check(condition, message):
    if not condition:
        raise ValueError(message)

def analyse(register, bot, detail, rules):
    r = register.copy()
    check(len(r)==196 and not r.duplicated(['municipality','area']).any(), 'Expected 196 unique screening rows')
    check(set(r.area)=={'botilbud','dagtilbud'}, 'Unexpected areas')
    check(r.actual_missing_vat_dkk.isna().all(), 'Actual missing VAT is not observed')
    check(len(bot)==784 and not bot.duplicated(['municipality','year']).any(), 'Expected 784 botilbud rows')
    check(len(detail)==588 and not detail.duplicated(['municipality','year','subsidy']).any(), 'Expected 588 daycare rows')
    check(set(bot.municipality)==set(detail.municipality)==set(r.municipality), 'Municipality mismatch')
    rules=rules.copy(); rules['grouping']=rules.grouping.astype(str).map(lambda x: x.zfill(3) if x.isdigit() else x)
    def rule(year, area):
        f, art, group = ('5.38.52','4.0','*') if area=='botilbud' else ('5.25.19','5.9','003')
        q=rules.loc[rules.year.eq(year)&rules.function.eq(f)&rules.art.astype(str).eq(art)&rules.grouping.eq(group)]
        check(len(q)==1, f'Missing or duplicate rule: {year}, {area}')
        v=q.iloc[0]; expected=.046 if area=='botilbud' else .20
        check(np.isclose(v.refund_fraction_of_gross, expected), 'Rate changed; review assumptions')
        if area=='botilbud': check(str(v.owner)=='4', 'Unexpected owner rule')
        return float(v.refund_fraction_of_gross), v.source_url
    annual=[]; summaries=[]
    for row in r.loc[r.candidate.eq(True)].itertuples(index=False):
        m, area=row.municipality,row.area
        if area=='botilbud':
            h=bot.loc[bot.municipality.eq(m)&bot.year.between(2022,2025)].sort_values('year')
            check(h.year.tolist()==[2022,2023,2024,2025], f'Missing botilbud years: {m}')
            amounts=h.other_owner_4_0_dkk.astype(float)
            check(np.isclose(amounts.sum(min_count=4),row.other_owner_account_dkk), f'Account total mismatch: {m}')
            basis='Art 4.0, andre ejerforhold end 4 (netto bogført saldo)'
            year_range='2022–2025'
            reason=('Afstem negative årssaldi og eventuelle efterreguleringer før scenarieberegning.' if amounts.lt(0).any() else 'Ingen positiv samlet saldo.' if amounts.sum()<=0 else '')
            queue='Botilbud, moderate afvigelser' if row.screen_group=='moderate_persistent_screen' else 'Botilbud, øvrige afvigelser'
        else:
            h=detail.loc[detail.municipality.eq(m)&detail.subsidy.eq('administration')].sort_values('year')
            check(h.year.tolist()==[2022,2023], f'Missing daycare years: {m}')
            amounts=h.recorded_dkk.astype(float)
            basis='Art 5.9, gruppering 003 (bogført administrationstilskud)'
            year_range='2022–2023'
            focused=row.review_type=='Målrettet momsscreening'
            reason=('Bred konteringsafvigelse; manglende administrationsrefusion alene er ikke en tilstrækkelig forklaring.' if not focused else 'Ubrugeligt eller negativt regnskabsgrundlag.' if not h.usable.eq(True).all() or amounts.lt(0).any() or amounts.sum()<=0 else '')
            queue='Dagtilbud, målrettet kontrol' if focused else 'Dagtilbud, bred kontrol'
        if not np.isfinite(amounts).all(): reason='Manglende eller ugyldige beløb.'
        eligible=not reason
        latest=float(amounts.iloc[-1]); total=float(amounts.sum(min_count=len(amounts)))
        for year, amount in zip(h.year,amounts):
            rate, url=rule(year,area)
            a=dict(municipality=m,area=area,year=year,booked_balance_dkk=amount,scenario_available=eligible,refund_fraction_of_gross=rate,rule_url=url,scenario_basis=basis)
            for f in FRACTIONS: a[f'scenario_{f}pct_dkk']=amount*f/100*rate if eligible else np.nan
            annual.append(a)
        subset=annual[-len(h):]
        record=dict(municipality=m,area=area,review_queue=queue,scenario_period=year_range,scenario_basis=basis,booked_balance_total_dkk=total,booked_balance_latest_dkk=latest,negative_balance_years=int(amounts.lt(0).sum()),scenario_available=eligible,scenario_withheld_reason=reason,scenario_assumption=ASSUMPTION if eligible else '',refund_fraction_of_gross=rate)
        for f in FRACTIONS: record[f'scenario_{f}pct_dkk']=sum(a[f'scenario_{f}pct_dkk'] for a in subset) if eligible else np.nan
        summaries.append(record)
    s=pd.DataFrame(summaries)
    c=r.loc[r.candidate.eq(True)].merge(s,on=['municipality','area'],validate='one_to_one')
    # Separate review queues: no addition or ranking of unrelated monetary measures.
    c['priority_tier']=np.select([
        c.review_queue.eq('Botilbud, moderate afvigelser')&c.reference_screen_stability.eq(c.stability_tests)&c.scenario_available,
        c.review_queue.eq('Botilbud, moderate afvigelser'),
        c.review_queue.eq('Dagtilbud, målrettet kontrol')],
        ['A','B','A'],default='C')
    c['priority_reason']=np.select([
        c.review_queue.eq('Botilbud, moderate afvigelser')&c.priority_tier.eq('A'),
        c.review_queue.eq('Botilbud, moderate afvigelser'),
        c.review_queue.eq('Dagtilbud, målrettet kontrol')],
        ['Stabilt signal i alle fem følsomhedstests og positiv samlet kontosaldo uden negative år.',
         'Moderat vedvarende signal; mindre robust eller kræver afstemning af kontosaldo.',
         'Tilbagevendende målrettet forholdstalssignal; nyere satser mangler.'],
        default='Øvrig kontrolhypotese; bredere faglig afklaring nødvendig.')
    c['sort_account_dkk']=c.booked_balance_total_dkk.where(c.scenario_available, -np.inf)
    # Moderate-band sensitivity is not a suitable robustness ranking for other botilbud cases.
    c['sort_stability']=c.reference_screen_stability.where(c.review_queue.isin(['Botilbud, moderate afvigelser','Dagtilbud, målrettet kontrol']),0)
    # Within queues: tier, available scenario, applicable stability, account volume, indicator.
    # Broad daycare has no scenario; rank by expenditure indicator instead.
    c=c.sort_values(['review_queue','priority_tier','scenario_available','sort_stability','sort_account_dkk','indicator_dkk','municipality'],ascending=[True,True,False,False,False,False,True]).drop(columns=['sort_account_dkk','sort_stability'])
    c['rank_within_queue']=c.groupby('review_queue').cumcount()+1
    check(len(c)==int(r.candidate.sum()), 'Candidate coverage mismatch')
    check(c.loc[~c.scenario_available,[f'scenario_{f}pct_dkk' for f in FRACTIONS]].isna().all().all(), 'Suppressed scenarios must be missing')
    check(c.actual_missing_vat_dkk.isna().all(), 'Actual missing VAT must remain missing')
    full=r.merge(c[['municipality','area','review_queue','priority_tier','priority_reason','rank_within_queue']+list(s.columns[2:])],on=['municipality','area'],how='left',validate='one_to_one')
    return c,full,pd.DataFrame(annual)

def main():
    inp=ROOT/'outputs/screening'; out=ROOT/'outputs/prioritization';out.mkdir(parents=True,exist_ok=True)
    r=pd.read_csv(inp/'municipality_screening.csv'); b=pd.read_csv(ROOT/'outputs/validation/botilbud_annual_crosscheck.csv'); d=pd.read_csv(ROOT/'outputs/dagtilbud_historical/dagtilbud_2022_2023_group_check.csv'); rules=pd.read_csv(inp/'verified_positive_list.csv')
    c,full,a=analyse(r,b,d,rules)
    for name,df in [('prioritized_candidates',c),('municipality_product_data',full),('annual_scenarios',a)]: df.to_csv(out/f'{name}.csv',index=False,encoding='utf-8-sig')
    print('Candidates:',len(c),'Municipalities:',c.municipality.nunique(),'All municipality-area rows:',len(full))
    print('Scenarios available:',int(c.scenario_available.sum()),'withheld:',int((~c.scenario_available).sum()))
    print(c[['review_queue','rank_within_queue','municipality','priority_tier','booked_balance_total_dkk','scenario_25pct_dkk']].round(0).to_string(index=False))
    print('Conditional scenarios only; actual missing VAT is not observed. Output:',out)
if __name__=='__main__':main()
