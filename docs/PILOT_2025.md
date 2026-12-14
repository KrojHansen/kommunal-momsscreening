# Kommunal momsscreening | Pilot 2025

## Kom i gang (Windows / VS Code)
Pak ZIP-filen ud, og åbn mappen `municipal-vat-pilot` i VS Code.
Hvis du allerede har projektets `.venv`, kan du kopiere indholdet til din eksisterende projektmappe. Ellers:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/02_build_dataset.py
.\.venv\Scripts\python.exe src/03_descriptive_analysis.py
```

De første to analyser er allerede kørt med de fem faktiske brugerleverede CSV-filer.
Du kan derfor åbne `data/processed` og `outputs` med det samme. De originale
filer er bevaret i `data/raw` (kun filnavne er normaliseret).

## API (valgfri, skal testes lokalt)
```powershell
.\.venv\Scripts\python.exe src/01_download_data.py
```
Scriptet læser de oprindelige eksportvalg, slår dem op i TABLEINFO og henter samme
udsnit via DATA. Det gemmer forespørgsler, svar og en cellevis sammenligning i
`data/api`. Hvis et valg ikke kan matches entydigt, stopper scriptet med en fejl.
Det overskriver ikke de manuelle data. Live API-kørslen kunne ikke testes her
(DNS/netværksadgang blokeret). Hvis den fejler, send fejlteksten. Hvis den lykkes,
send `data/api/api_comparison.csv` og eventuelle *_differences.csv. Ved forskelle
skal de undersøges, inden API-data bruges. Hvis godkendt:
```powershell
.\.venv\Scripts\python.exe src/02_build_dataset.py --api
.\.venv\Scripts\python.exe src/03_descriptive_analysis.py
```
API-scriptet reproducerer de eksisterende valg og år, ikke automatisk nye år.

## Output
- `data/processed/*_long.csv`: normaliserede kildedata, uden lands- og regionstotaler.
- `data/processed/botilbud_panel.csv` og `dagtilbud_panel.csv`: hver 98 kommuneår (2025).
- `outputs/data_audit.csv`: datadækning, manglende værdier, nul og negative værdier.
- `outputs/botilbud_unadjusted_benchmark.csv`: første deskriptive benchmark.
- `outputs/botilbud_account_review.csv`: art 4.0 på andre ejerforhold end 4, sorteret efter positiv volumen.
- `outputs/dagtilbud_descriptive.csv`: registrerede tilskud og børnetal.
- `outputs/*_activity.png`: to figurer.
- `data/rules/pilot_2025.csv`: begrænset juridisk referencetabel.

## Definitioner og begrænsninger
Botilbud: funktion 5.38.52, dranst 1, gruppering 001–003. Private køb
afgrænses som art 4.0, ejerforhold 4, i tråd med VIVEs metode.
Art 4.7 og 4.8 opgøres særskilt på alle ejerforhold. Bruttoudgifter er en
regnskabsmæssig aggregatpost, IKKE momsinklusive betalinger; den lægges
aldrig sammen med de enkelte arter. Egenproduktion kan ikke udledes
pålideligt uden yderligere indtægtsdata (herunder art 7.7).
Alle beløb i REGK100 omregnes fra 1.000 kr. til kr. Negative poster bevares.
SIU002: ufuldstændige grupperingstal summeres ikke som om de var nul.
Antal personer summeres ikke på tværs af grupperinger (muligt overlap).
HAND05 måler handlekommune, SIU002 betalingskommune. SIU-udgifter kan
desuden afvige i regnskabsafgrænsning; de fratrækkes ikke REGK100 direkte.
PBOERN2 inkluderer kun perioder med samme bopæls- og pasningskommune.
Aldersgruppernes sum kan afvige en smule fra totalen pga. afrunding.
Daginstitution: funktion 5.25.19, art 5.9, gruppe 002/003/004, alle ejerforhold.
Der mangler tilskudssatser per kommune og aldersgruppe.
Refusionsreferencer er betingede beregninger på nettoudgiftsantagelsen,
ikke faktisk refusion eller manglende refusion. Ingen rangliste over
dokumenterede momsgevinster er produceret.

Benchmark: forventede private køb = antal fuldtidsydelser i handlekommunen
ganget med medianen af private køb pr. fuldtidsydelse i de øvrige kommuner.
Kun observationer med positivt aktivitetsniveau og ikke-negative private køb.
Dette er en ujusteret diagnostisk reference, ikke en valideret model. Den tager
ikke højde for kommunernes organisering, geografiske forskelle eller
betalingskommunen, og kan give forventninger højere end samlede bogførte
udgifter. Det er en grund til IKKE at omregne disse afvigelser til momsgevinst.

## Næste trin
1. Test API-reproduktion. Hent regnskab for 2018–2024 med samme valg
   (udvid scriptets år efter at reproduktionen er bekræftet).
2. Til botilbud: hent relevante salgsindtægter og evt. udgifter til andre
   grupperinger; etabler sammenlignelige mål for egen/offentlig produktion
   og private leverandørkøb, helst med uafhængige aktivitetsdata.
3. Til dagtilbud: indsamling af kommunale tilskudssatser for 2025,
   aldersgruppe, drift/administration/bygninger og gyldighedsperiode.
4. Estimer og valider en justeret benchmark; først derefter ranking,
   rapportgenerator og Streamlit.

Kilder:
- https://www.dst.dk/da/Statistik/hjaelp-til-statistikbanken/api
- https://www.retsinformation.dk/eli/lta/2025/891 (bilag 1, noter 1, 15, 16)
- https://www.vive.dk/da/udgivelser/kommunernes-koeb-og-salg-af-botilbud-paa-voksenomraadet-2018-2024-yze6bk3x/
- De fem medfølgende Statistikbank-eksporter, december 2026.
