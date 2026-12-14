"""Step 09: exploratory sensitivity and common screening register.
No observed VAT and no estimate of missing VAT. Scores are rule stability only.
"""
from pathlib import Path
import pandas as pd
import numpy as np
ROOT = Path(__file__).resolve().parents[1]

def analyse(bot, daycare, annual):
    b=bot.copy(); d=daycare.copy(); a=annual.copy()
    for t in (b,d):
        if len(t)!=98 or not t.municipality.is_unique: raise ValueError('Expected 98 unique municipalities')
    if len(a)!=196 or a.duplicated(['municipality','year']).any() or set(a.year)!={2022,2023}: raise ValueError('Expected 196 daycare annual rows')
    if not set(b.municipality)==set(d.municipality)==set(a.municipality): raise ValueError('Municipality mismatch')
    common=b.common_years.eq(4)&b.latest_both_positive.eq(True)&b.years_expected_exceeds_accounting_base.eq(0)&b.shared_gap_indicator_dkk.gt(0)
    results=[]; flags=[]
    for name,lo,hi,years in [('reference',.05,.30,3),('wider_band',.025,.35,3),('higher_minimum',.10,.30,3),('lower_maximum',.05,.25,3),('all_four_years',.05,.30,4)]:
        sel=common&b.both_positive_years.ge(years)&b.adjusted_relative_gap.between(lo,hi)
        flags.append(sel); results.append(dict(area='botilbud',scenario=name,selected=int(sel.sum()),municipalities='; '.join(sorted(b.loc[sel,'municipality']))))
    b['sensitivity_hits']=sum(flags); b['sensitivity_tests']=len(flags)
    if not flags[0].equals(b.screen_group.eq('moderate_persistent_screen')): raise ValueError('Step 06 reference mismatch')
    flags=[]
    for name,tol,margin in [('reference',.10,0),('tight_fit',.05,0),('wide_fit',.15,0),('net_margin_5pct',.10,.05),('net_margin_10pct',.10,.10)]:
        hit=a.ratio_usable.eq(True)&a.admin_closer_to_no_refund_band.eq(True)&(a.admin_to_operating_observed>(1+margin)*a.admin_to_operating_net_high)&(a.admin_distance_no_refund_band<=tol*a.admin_to_operating_no_refund_high)&(a.building_distance_net_band<=tol*a.building_to_operating_net_high)
        chosen=set(a.assign(hit=hit).groupby('municipality').hit.sum().loc[lambda s:s.eq(2)].index)
        sel=d.municipality.isin(chosen); flags.append(sel);results.append(dict(area='dagtilbud',scenario=name,selected=int(sel.sum()),municipalities='; '.join(sorted(chosen))))
    d['sensitivity_hits']=sum(flags); d['sensitivity_tests']=len(flags)
    if not flags[0].equals(d.review_priority.eq('focused_ratio_review')): raise ValueError('Step 08 reference mismatch')
    records=[]
    for r in b.itertuples():
        group=r.screen_group
        candidate=group in ('moderate_persistent_screen','other_persistent_screen')
        why=(f'{r.both_positive_years} af 4 år med lavere private køb end begge benchmarks; '
             f'afvigelse i aktivitetsbenchmark {r.adjusted_relative_gap:.1%}.' if candidate else
             {'scope_review_first':'Forventede køb overstiger den registrerede udgiftsbase i mindst ét år.', 'incomplete_comparison':'Utilstrækkelige sammenlignelige år.', 'not_persistent_in_both':'Opfylder ikke kriterierne for vedvarende afvigelse.'}[group])
        records.append(dict(municipality=r.municipality,area='botilbud',function='5.38.52',period='2022–2025',latest_matched_year=2025,screen_group=group,review_type='Aktivitetsbaseret screening' if candidate else 'Ikke prioriteret',candidate=candidate,indicator_dkk=r.shared_gap_indicator_dkk,indicator_definition='Laveste kumulerede fortegnsbevarede udgiftsafvigelse fra to benchmarks',relative_gap=r.adjusted_relative_gap,signal_years=r.both_positive_years,usable_years=r.common_years,reference_screen_stability=r.sensitivity_hits,stability_tests=r.sensitivity_tests,latest_gap_dkk=r.adjusted_gap_2025_dkk,other_owner_account_dkk=r.other_owner_4_0_2022_2025_signed_dkk,why=why,next_check='Afstem betalingskommune, egen drift og leverandørtype; kontrollér art 4.0, ejerforhold 4 og refusionsposteringer.',limitation='Ingen uafhængig leverandørfordeling. HAND05 handlekommune kan afvige fra betalingskommune. Begge benchmarks bruger regnskabsdata.',actual_missing_vat_dkk=np.nan))
    for r in d.itertuples():
        group=r.review_priority; candidate=r.screen_group=='repeat_signal'
        why=('Begge år tæt på scenariet uden administrationsrefusion og bygningstilskud passer inden for valgt tolerance.' if group=='focused_ratio_review' else 'Begge år ligger nærmere scenariet uden administrationsrefusion end korrekt refusion, men samlet scenarietilpasning er utilstrækkelig.' if candidate else 'Ikke to brugbare år med samme signal.')
        records.append(dict(municipality=r.municipality,area='dagtilbud',function='5.25.19',period='2022–2023',latest_matched_year=2023,screen_group=r.screen_group,review_type='Målrettet momsscreening' if group=='focused_ratio_review' else 'Bred konteringskontrol' if candidate else 'Ikke prioriteret',candidate=candidate,indicator_dkk=r.signed_admin_excess_vs_net_upper_dkk_2022_2023,indicator_definition='Fortegnsbevaret administrationstilskud over øvre forventede nettogrænse',signal_years=r.signal_years,usable_years=r.usable_years,reference_screen_stability=r.sensitivity_hits,stability_tests=r.sensitivity_tests,raw_admin_operating_ratio_2025=r.raw_admin_operating_ratio_2025,why=why,next_check='Afstem faktiske 2024–2025 tilskudssatser, modtagerpopulation og art 5.9, gruppering 002–004; kontrollér refusionsposteringer.',limitation='2022–2023 budgetterede satser, 2024–2025 kun observerede forholdstal. Satser og faktisk modtagerpopulation kan afvige.',actual_missing_vat_dkk=np.nan))
    reg=pd.DataFrame(records).sort_values(['area','candidate','review_type','indicator_dkk'],ascending=[True,False,True,False])
    assert len(reg)==196 and not reg.duplicated(['municipality','area']).any()
    return pd.DataFrame(results),reg

def rules():
    records=[]
    for year in range(2022,2026):
        url='https://www.retsinformation.dk/eli/lta/'+('2022/946/pdf' if year<=2024 else '2025/891/pdf')
        for f,art,grp,owner,share in [('5.38.52','4.0','*','4',.23),('5.25.19','5.9','002','*',.25),('5.25.19','5.9','003','*',1.),('5.25.19','5.9','004','*',.25)]:
            records.append(dict(year=year,function=f,art=art,grouping=grp,owner=owner,momsandelsprocent=share*100,refund_fraction_of_gross=share*.25/1.25,source_url=url,conditions='Ikke-momsbelagte alternative private ydelser eller selvejende uden driftsoverenskomst; øvrige betingelser gælder.' if f=='5.38.52' else 'Berettiget tilskud på korrekt konto; øvrige betingelser gælder.'))
    return pd.DataFrame(records)

def main():
    b=pd.read_csv(ROOT/'outputs/validation/botilbud_crosscheck_summary.csv')
    d=pd.read_csv(ROOT/'outputs/dagtilbud_historical/dagtilbud_repeat_screen.csv')
    a=pd.read_csv(ROOT/'outputs/dagtilbud_historical/dagtilbud_2022_2023_annual.csv')
    s,r=analyse(b,d,a); out=ROOT/'outputs/screening';out.mkdir(parents=True,exist_ok=True)
    for name,df in [('sensitivity',s),('municipality_screening',r),('candidate_register',r.loc[r.candidate]),('verified_positive_list',rules())]: df.to_csv(out/f'{name}.csv',index=False,encoding='utf-8-sig')
    print(s[['area','scenario','selected']].to_string(index=False)); print('\nCandidate groups:');print(r.loc[r.candidate].groupby(['area','screen_group','review_type']).size().to_string());print('\nUnique candidate municipalities:',r.loc[r.candidate,'municipality'].nunique());print('No actual missing VAT estimated. Output:',out)
if __name__=='__main__':main()
