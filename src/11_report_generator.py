"""Generate municipality case reports from step 10 outputs; no estimation or live data.
Usage: python src/11_report_generator.py [--municipality Hillerød] [--area botilbud]
"""
from pathlib import Path
from io import BytesIO
import argparse
import math
from xml.sax.saxutils import escape
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.pdfgen import canvas

ROOT=Path(__file__).resolve().parents[1]
NAVY=colors.HexColor('#203D54'); TEAL=colors.HexColor('#647E8D'); GREY=colors.HexColor('#545D63'); LIGHT=colors.HexColor('#F4F6F7'); LINE=colors.HexColor('#CDD3D7'); INK=colors.HexColor('#22282C')
W,H=A4; M=43; CW=W-2*M

def load_data(root=ROOT):
    root=Path(root)
    files={'cases':'outputs/prioritization/prioritized_candidates.csv','annual':'outputs/prioritization/annual_scenarios.csv','bot':'outputs/validation/botilbud_annual_crosscheck.csv','day':'outputs/dagtilbud_historical/dagtilbud_2022_2023_annual.csv','groups':'outputs/dagtilbud_historical/dagtilbud_2022_2023_group_check.csv','panel':'data/processed/historical/dagtilbud_panel.csv','rules':'outputs/screening/verified_positive_list.csv'}
    d={k:pd.read_csv(root/v) for k,v in files.items()}
    for key,cols in [('cases',['municipality','area']),('annual',['municipality','area','year']),('bot',['municipality','year']),('day',['municipality','year']),('groups',['municipality','year','subsidy']),('panel',['municipality','year'])]:
        if d[key].duplicated(cols).any(): raise ValueError(f'Dubletter i {key}')
    if not d['cases'].actual_missing_vat_dkk.isna().all(): raise ValueError('Faktisk manglende moms må ikke være udfyldt.')
    return d

def fmt(v, n=0):
    if pd.isna(v) or not math.isfinite(float(v)): return 'Ikke tilg.'
    return f'{float(v):,.{n}f}'.replace(',','~').replace('.',',').replace('~','.')
def money(v): return fmt(v)+' kr.' if pd.notna(v) else 'Ikke tilg.'
def mio(v): return fmt(v/1e6,2) if pd.notna(v) else 'Ikke tilg.'
def pct(v,n=2): return fmt(v*100,n)+' %' if pd.notna(v) else 'Ikke tilg.'
def yes(v): return str(v).lower()=='true'
def subset(d,key,m): return d[key].loc[d[key].municipality.eq(m)].sort_values('year')
def row_for(d,m,area=None):
    q=d['cases'].loc[d['cases'].municipality.eq(m)]
    if area is not None: q=q.loc[q.area.eq(area)]
    if len(q)!=1: raise ValueError(f'Vælg en entydig kontrolsag: {m}, {area}')
    return q.iloc[0]
def report_filename(m,area): return f'Kommunerapport_{m.replace(" ","_")}_{area}.pdf'

class Page:
    def __init__(self,c,r,num):
        self.c=c; self.y=H-38
        self.text('Kommunal momsscreening (prototype)' ,9,GREY,after=7)
        c.setStrokeColor(NAVY); c.setLineWidth(.9); c.line(M,self.y,W-M,self.y); self.y-=13
        self.text(str(r.municipality),26 if num==1 else 19,NAVY,bold=True,after=4)
        self.text(('Midlertidige botilbud' if r.area=='botilbud' else 'Private daginstitutioner')+f', funktion {r.function} ({r.period})',10,GREY,after=14)
        c.setStrokeColor(LINE); c.setLineWidth(.5); c.line(M,42,W-M,42)
        c.setFont('Helvetica',8); c.setFillColor(GREY); c.drawString(M,28,'Prototype baseret på faktiske offentlige data. Ikke dokumentation for momsfejl.')
        c.drawRightString(W-M,28,f'Side {num} af 2')
    def text(self,t,size=10,color=INK,bold=False,after=6,link=None):
        s=ParagraphStyle('x',fontName='Helvetica-Bold' if bold else 'Helvetica',fontSize=size,leading=size*1.34,textColor=color,spaceAfter=0,splitLongWords=True)
        content=escape(str(t))
        if link: content=f'<link href="{escape(link)}" color="#226E72">{content}</link>'
        p=Paragraph(content,s); _,h=p.wrap(CW,1000); p.drawOn(self.c,M,self.y-h); self.y-=h+after; self.check()
    def section(self,n,t): self.y-=7; self.text(t,12.5,NAVY,True,6)
    def check(self):
        if self.y<51: raise ValueError(f'Rapportindhold overstiger side: {self.y:.1f}')
    def table(self,headers,rows,widths=None):
        widths=widths or [CW/len(headers)]*len(headers)
        def cell(v,header=False):
            return Paragraph(escape(str(v)),ParagraphStyle('cell',fontName='Helvetica-Bold' if header else 'Helvetica',fontSize=8.6,leading=11,textColor=NAVY if header else INK))
        t=Table([[cell(x,True) for x in headers]]+[[cell(x) for x in row] for row in rows],colWidths=widths,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),LIGHT),('LINEBELOW',(0,0),(-1,0),.8,NAVY),('LINEBELOW',(0,1),(-1,-1),.3,LINE),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,-1),(-1,-1),.5,LINE)]))
        _,h=t.wrap(CW,1000); t.drawOn(self.c,M,self.y-h); self.y-=h+8; self.check()
    def chart(self,years,series):
        # Shared-scale line chart, missing observations break lines.
        c=self.c; top=self.y; h=105; left=M+40; right=W-M-10; bottom=top-h+20; upper=top-22
        vals=[float(v)/1e6 for _,_,vs in series for v in vs if pd.notna(v)]
        cap=max(vals+[1]); step=10**math.floor(math.log10(cap)); cap=math.ceil(cap/step*2)/2*step
        floor=min(vals+[0]); floor=math.floor(floor/step)*step if floor<0 else 0
        for j in range(3):
            v=floor+(cap-floor)*j/2; y=bottom+(upper-bottom)*j/2; c.setStrokeColor(LINE); c.line(left,y,right,y); c.setFillColor(GREY); c.setFont('Helvetica',8); c.drawRightString(left-5,y-3,fmt(v,0))
        xs=[left+(right-left)*i/max(len(years)-1,1) for i in range(len(years))]
        for x,y in zip(xs,years): c.setFillColor(GREY); c.setFont('Helvetica',8); c.drawCentredString(x,bottom-13,str(y))
        for label,col,vs in series:
            c.setStrokeColor(col); c.setFillColor(col); c.setLineWidth(1.7); last=None
            for x,v in zip(xs,vs):
                if pd.isna(v): last=None; continue
                y=bottom+(float(v)/1e6-floor)/(cap-floor)*(upper-bottom)
                if last: c.line(last[0],last[1],x,y)
                c.circle(x,y,2.5,fill=1,stroke=0); last=(x,y)
        lx=M
        for label,col,_ in series:
            c.setFillColor(col); c.rect(lx,top-9,11,3,fill=1,stroke=0); c.setFont('Helvetica',8); c.setFillColor(INK); c.drawString(lx+15,top-11,label); lx+=c.stringWidth(label,'Helvetica',8)+34
        self.y-=h+5; self.check()

def narrative(d,r):
    """Case-specific conclusion and account observation, based on the saved results."""
    m=r.municipality
    if r.area=='botilbud':
        q=subset(d,'bot',m); q=q.loc[q.year.between(2022,2025)]; last=q.iloc[-1]
        intro=(f"{m} er udvalgt, fordi kommunen i {int(r.signal_years)} af 4 år har registreret færre private køb af midlertidige botilbud end begge beregnede referencebeløb. "
               f"I 2025 var de private køb {mio(last.private_4_0_dkk)} mio. kr. mod en aktivitetsbaseret reference på {mio(last.adjusted_expected_dkk)} mio. kr. "
               f"For 2022–2025 er de private køb samlet {pct(r.relative_gap,1)} lavere end aktivitetsreferencen.")
        second=(f"Den mindste af de to samlede afvigelser er {mio(r.indicator_dkk)} mio. kr. På art 4.0 under andre ejerforhold end kode 4 er der bogført en nettosaldo på {mio(r.booked_balance_total_dkk)} mio. kr. "
                "Det giver anledning til at kontrollere leverandørtype, ejerforhold og allerede modtaget refusion. Forskelle i egen drift og betalingsansvar kan forklare signalet.")
        if r.review_queue=='Botilbud, øvrige afvigelser':
            second += ' Afvigelsen ligger uden for kriterierne for moderate signaler.'
        if int(r.negative_balance_years)>0:
            second += ' Negative årssaldi kræver afstemning.'
        return intro,second
    q=subset(d,'day',m).set_index('year'); y=q.loc[2023]
    intro=(f"{m} er udvalgt, fordi administrationstilskuddet i både 2022 og 2023 udgør en større andel af driftstilskuddet end beregnet ved refusion efter positivlisten. "
           f"I 2023 var andelen {pct(y.admin_to_operating_observed)} mod et beregnet interval på {pct(y.admin_to_operating_net_low)} til {pct(y.admin_to_operating_net_high)}. "
           f"Samlet overstiger det bogførte administrationstilskud den øvre nettoreference med {money(r.indicator_dkk)} i de to år.")
    if r.review_queue=='Dagtilbud, målrettet kontrol':
        second=(f"Forholdstallet ligger i begge år tættere på beregningen uden administrationsrefusion og opfylder de supplerende kontrolkriterier. "
                f"I 2023 er intervallet uden administrationsrefusion {pct(y.admin_to_operating_no_refund_low)} til {pct(y.admin_to_operating_no_refund_high)}. "
                "Det er relevant at afstemme administrationstilskuddet særskilt.")
    else:
        second=("Mønstret opfylder ikke de supplerende kriterier for en målrettet momskontrol i begge år. En bredere gennemgang af tilskuddenes fordeling og kontering er derfor mere relevant end en isoleret momskontrol.")
    second+=' Tilskudssatser for 2024–2025 er ikke verificeret, så signalets aktualitet er uafklaret.'
    return intro,second

def method_text(area):
    if area=='botilbud':
        return ("For hvert år estimeres private køb med robust lineær regression (Huber) ud fra fuldtidsydelser samt køb hos kommuner og regioner. "
                "En anden reference bruger medianen af de øvrige kommuners private købsandel af udgifter efter fradrag af køb hos kommuner og regioner. Kommunen udelades fra begge referenceberegninger. "
                "Udvælgelsen kræver lavere private køb end begge referencer i mindst tre af fire år, herunder 2025, samt en positiv samlet afvigelse i begge modeller. Alle fire år skal være brugbare, og aktivitetsreferencen må ikke overstige udgiftsbasen. Moderate afvigelser er 5–30 % under aktivitetsreferencen.")
    return ("Forholdet mellem administration og drift beregnes ud fra offentliggjorte tilskudssatser for begge aldersgrupper, med og uden administrationsrefusion (20 %; drift og bygning 5 %). "
            "Udvælgelsen kræver, at det bogførte forhold i begge år ligger over nettointervallet og tættere på intervallet uden administrationsrefusion. "
            "Målrettet kontrol kræver desuden i begge år højst 10 % afvigelse fra sidstnævnte interval og bygningstilskuddets nettointerval, målt i forhold til deres øvre grænser.")

def generate_report(d,municipality,area=None):
    r=row_for(d,municipality,area); m=r.municipality; area=r.area
    a=subset(d,'annual',m); a=a.loc[a.area.eq(area)]
    if a.year.tolist()!=([2022,2023,2024,2025] if area=='botilbud' else [2022,2023]): raise ValueError('Manglende år i scenariedata')
    if not math.isclose(a.booked_balance_dkk.sum(),r.booked_balance_total_dkk,abs_tol=.01): raise ValueError('Saldo stemmer ikke')
    b=BytesIO(); c=canvas.Canvas(b,pagesize=A4); c.setTitle(f'Kommunal momsscreening: {m}'); c.setAuthor('Kommunal momsscreening')
    p=Page(c,r,1)
    p.section('','Formål og resultat')
    p.text('Formålet er at identificere relevante konti til nærmere kontrol af momsrefusion på baggrund af offentlige data.',9,GREY,after=6)
    for paragraph in narrative(d,r): p.text(paragraph,10.5,after=6)
    detail=f'Prioritet {r.priority_tier} (nr. {int(r.rank_within_queue)} i kontrolsporet). '
    if r.review_queue in ['Botilbud, moderate afvigelser','Dagtilbud, målrettet kontrol']:
        detail+=f'Udvalgt i {int(r.reference_screen_stability)} af {int(r.stability_tests)} alternative screeningsscenarier. '
    if r.priority_tier=='A' and area=='botilbud': detail+='Positiv kontosaldo i perioden og ingen negative årssaldi. '
    elif r.priority_tier=='A' and area=='dagtilbud': detail+='Mønsteret opfylder de målrettede kontrolkriterier i begge år. '
    detail+='Prioritet angiver arbejdsrækkefølge, ikke sandsynligheden for fejl.'
    p.text(detail,9,GREY,after=5)
    p.section('','Metode og udvælgelse')
    p.text(method_text(area),9.5,after=3)
    p.section('','Regnskabstal og sammenligningsgrundlag')
    if area=='botilbud':
        q=subset(d,'bot',m); q=q.loc[q.year.between(2022,2025)]
        if len(q)!=4: raise ValueError('Manglende benchmarkår')
        p.text('Figur 1. Registrerede private køb sammenholdt med beregnede referencebeløb (mio. kr.)',9,GREY,after=5)
        p.chart(q.year.tolist(),[('Registreret privat køb',NAVY,q.private_4_0_dkk),('Ud fra aktivitet',TEAL,q.adjusted_expected_dkk),('Ud fra regnskab',colors.HexColor('#8E8B80'),q.accounting_expected_dkk)])
        p.table(['År','Fuldtids- ydelser','Private køb','Reference: aktivitet','Reference: regnskab','Andre ejerforhold'],[[x.year,fmt(x.fulltime_services_handle,1),mio(x.private_4_0_dkk),mio(x.adjusted_expected_dkk),mio(x.accounting_expected_dkk),mio(x.other_owner_4_0_dkk)] for x in q.itertuples()],[38,76,80,104,104,CW-402])
        p.text('Beløb i mio. kr., løbende priser. En fuldtidsydelse svarer til et helt års ydelse. Andre ejerforhold: art 4.0, ekskl. kode 4.',8.5,GREY)
        last=q.iloc[-1]
        p.text(f'2025: Bruttoudgifter {mio(last.gross_expenses_accounting_dkk)} mio. kr.; køb hos kommuner {mio(last.municipal_purchases_dkk)} mio. kr. og regioner {mio(last.regional_purchases_dkk)} mio. kr. Forskel fra aktivitetsbaseret reference: {mio(last.adjusted_gap_dkk)} mio. kr.',9)
    else:
        q=subset(d,'day',m).set_index('year'); hist=subset(d,'panel',m); hist=hist.loc[hist.year.between(2022,2025)]
        rows=[]
        for x in hist.itertuples():
            ratio=x.administration_recorded_dkk/x.operating_recorded_dkk if x.operating_recorded_dkk>0 else float('nan')
            band=lambda lo,hi: pct(q.loc[x.year,lo])+' / '+pct(q.loc[x.year,hi]) if x.year in q.index else 'Ikke kontrolleret'
            rows.append([x.year,fmt(x.children_total),money(x.administration_recorded_dkk),pct(ratio),band('admin_to_operating_net_low','admin_to_operating_net_high'),band('admin_to_operating_no_refund_low','admin_to_operating_no_refund_high')])
        p.table(['År','Børn','Admin. bogført','Admin./drift','Med refusion (min./maks.)','Uden admin.ref. (min./maks.)'],rows,[38,48,92,76,125,CW-379])
        p.text('2024–2025: Kun observerede forholdstal. De tilsvarende satser er ikke tilgængelige i analysen. Børn er fuldtidsomregnede.',8.5,GREY)
        g=subset(d,'groups',m)
        labels={'operating':'Drift (002)','administration':'Admin. (003)','building':'Bygning (004)'}
        p.text('Tilskud før og efter teoretisk refusion, beregnet ud fra børnetal og budgetterede satser.',9,GREY,after=4)
        p.table(['År','Tilskud','Bogført (kr.)','Beregnet brutto (kr.)','Beregnet netto (kr.)'],[[x.year,labels[x.subsidy],fmt(x.recorded_dkk),fmt(x.model_gross_dkk),fmt(x.model_net_dkk)] for x in g.sort_values(['year','grouping']).itertuples()],[38,92,110,137,CW-377])
    p.text('Udgiftsindikatoren angiver en forskel mellem regnskab og model, ikke manglende momsrefusion.',8.5,GREY,after=0)
    c.showPage(); p=Page(c,r,2)
    p.section('','Konti og økonomisk kontrolgrundlag')
    p.text(('På funktion 5.38.52 undersøges art 4.0, tjenesteydelser uden moms, registreret med andre ejerforhold end kode 4.' if area=='botilbud' else 'På funktion 5.25.19 undersøges administrationstilskud, art 5.9, gruppering 003.')+' Tabellen viser den bogførte nettosaldo i de undersøgte år.',10)
    p.table(['År','Bogført saldo','Refusionssats*'],[[x.year,money(x.booked_balance_dkk),pct(x.refund_fraction_of_gross,1)] for x in a.itertuples()]+[['I alt',money(r.booked_balance_total_dkk),'']], [80,250,CW-330])
    if yes(r.scenario_available):
        p.text('Illustrative regneeksempler',11,NAVY,True,5)
        p.table(['10 % af saldo','25 % af saldo','50 % af saldo'],[[money(r.scenario_10pct_dkk),money(r.scenario_25pct_dkk),money(r.scenario_50pct_dkk)]])
        p.text('Beløbene viser refusionen, hvis henholdsvis 10, 25 eller 50 % af saldoen består af refusionsberettigede bruttoudgifter, hvor refusion ikke allerede er modtaget. Andelene er alene regneeksempler; deres realisme er ikke dokumenteret. Frister og inddrivelighed er ikke vurderet.',9.5,GREY)
    else:
        p.text('Scenarie tilbageholdt: '+str(r.scenario_withheld_reason),10,INK,True)
    p.text('* Positivlistens sats gælder kun refusionsberettigede bruttoudgifter under de relevante betingelser; ikke nødvendigvis den viste saldo.',8.5,GREY)
    p.section('','Forslag til videre undersøgelse')
    if area=='botilbud':
        steps=['Afstem handlekommune mod betalingskommune og kortlæg egen drift, private leverandører samt køb hos andre kommuner og regioner.','Udtræk hovedbog og bilag for funktion 5.38.52, art 4.0, opdelt på ejerforhold. Kontrollér leverandørtype og driftsoverenskomst.','Afstem eventuelle tilbageførsler, korrektioner og allerede hjemtaget refusion. Vurdér frister og berettigelse før et krav.']
    else:
        steps=['Indhent endeligt anvendte tilskudssatser for 2022–2025 samt faktisk modtagerpopulation, herunder børn uden for bopælskommunen.','Afstem art 5.9, grupperinger 002, 003 og 004 på funktion 5.25.19 mod udbetalinger og bilag.','Kontrollér administrationsrefusion, tidligere korrektioner og frister. Afklar alternative konteringsforklaringer før et krav.']
    if area=='dagtilbud' and r.review_queue=='Dagtilbud, bred kontrol':
        steps[0]='Afklar først, om drifts-, administrations- og bygningstilskud er placeret på de rette grupperinger, og om de vedrører samme modtagergruppe.'
        steps[1]='Indhent endeligt anvendte satser og faktiske udbetalinger, og afstem art 5.9, grupperinger 002, 003 og 004 på funktion 5.25.19.'
    for i,t in enumerate(steps,1): p.text(f'{i}. {t}',10,after=5)
    p.section('','Forbehold og datakilder')
    p.text(('Aktivitetsdata følger handlekommunen, som ikke altid er betalingskommunen. Begge sammenligninger anvender regnskabsdata, og den faktiske leverandørfordeling er ikke verificeret.' if area=='botilbud' else 'Børnetallene omfatter ikke børn i private daginstitutioner uden for bopælskommunen. Budgetterede satser kan afvige fra de endelige satser.')+' Konkrete momsrefusionsposteringer på funktionsniveau er ikke tilgængelige i datagrundlaget. Der er derfor ikke dokumenteret fejl eller et tilgodehavende.',9,GREY,after=6)
    for table in (['REGK100','HAND05','SIU002'] if area=='botilbud' else ['REGK100','PBOERN2']): p.text('Danmarks Statistik: '+table,8.5,after=2,link='https://www.statistikbanken.dk/'+table)
    if area=='dagtilbud':
        for year,g in subset(d,'groups',m).groupby('year'):
            p.text(f'Folketinget: budgetterede tilskudssatser {year}, s. {fmt(g.source_page.iloc[0])}',8.5,after=2,link=str(g.source_url.iloc[0]))
    for url in a.rule_url.drop_duplicates(): p.text('Retsinformation: positivlisten '+('2022/946' if '/2022/' in url else '2025/891'),8.5,after=2,link=url)
    c.showPage(); c.save(); return b.getvalue()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--municipality'); ap.add_argument('--area',choices=['botilbud','dagtilbud']); args=ap.parse_args(); d=load_data(); rows=d['cases']
    if args.municipality: rows=pd.DataFrame([row_for(d,args.municipality,args.area)])
    elif args.area: rows=rows.loc[rows.area.eq(args.area)]
    out=ROOT/'reports';out.mkdir(exist_ok=True)
    for r in rows.itertuples(): (out/report_filename(r.municipality,r.area)).write_bytes(generate_report(d,r.municipality,r.area))
    print(f'Genereret {len(rows)} PDF-rapporter i {out}')
if __name__=='__main__': main()
