# Kommunal momsscreening | Opdatering af brugerfladen

Opdateringen erstatter den tidligere Streamlit-side, ikke analysegrundlaget.

## Installation

1. Stop en eventuel kørende Streamlit-server i VS Code med Ctrl+C.
2. Pak ZIP-filen ud. Kopiér indholdet til projektmappen `Ey projekt` (samme mappe som `.venv`, `data`, `outputs` og `src`). Tillad sammenfletning af mapper og erstatning af app.py samt de medfølgende filer. Ingen af scripts 01–10 eller dine CSV-filer overskrives.
3. Kør følgende fra projektmappen i PowerShell:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit, pandas og ReportLab skal allerede være installeret fra de tidligere trin. Hvis din Streamlit-version anvender den ældre iframe-komponent, fungerer siden i en ramme med egen lodret rulning. En nyere version kan vise indholdet med automatisk højde. Ved behov opdateres Streamlit med:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade streamlit
```

PDF-rapportgeneratoren fra den seneste revision er medtaget uændret, så du ikke risikerer at bruge den første prototype. Rapporterne dannes fra de lokale analysedata, når siden indlæses. Du skal ikke køre script 01–10 eller 11 igen for at se siden, hvis dine data er uændrede.

## Brugerfladen

- Vælg Midlertidige botilbud eller Private daginstitutioner. De to områder har hver egne nøgletal, regnskabskonti og analyseperioder.
- Søg efter en kommune eller filtrér på prioritet. Brug forrige/næste til at se alle sager.
- Klik på Hent PDF i højre side af rækken. Klik på kommunenavnet for at læse den faglige begrundelse, uden at skulle forlade oversigten.
- Hent alle rapporter i det valgte område som ZIP, eller download hele screeningsdatasættet fra Metode og kilder.

## Eksportér en selvstændig demonstration

Hvis du ønsker at dele den præcise, interaktive visning uden at modtageren skal installere Python eller Streamlit, kan du generere en HTML-fil, der indeholder de lokale screeningsresultater og de tilhørende PDF'er:

```powershell
.\.venv\Scripts\python.exe src/screening_web.py
```

Filen placeres i `reports/Kommunal momsscreening.html`. Åbn den i en almindelig browser. Det er et øjebliksbillede, ikke en live database. Ved ændring af data skal filen genereres på ny.

## Faglig afgrænsning

Ingen modelresultater, prioriteringsregler eller scenarieantagelser er ændret. Visningen er et screeningsværktøj. Hverken udgiftsindikatorer, kontosaldi eller scenarier dokumenterer manglende momsrefusion. Dagtilbudssignaler er valideret som beregningsmæssige signaler i 2022–2023; 2024–2025 er kun observerede forholdstal.

## Teststatus

HTML-grænsefladen blev afviklet i Chromium på de 27 faktiske kontrolsager. Alle 27 PDF-knapper blev testet, og alle filer havde korrekt navn, to sider, korrekt kommunenavn, korrekt scenariestatus samt identiske bytes med de genererede PDF'er. Søgning, filter, pagination, kommunevisning, metodevisning, ZIP-download, CSV-download og responsiv mobilbredde blev testet. En PDF-download blev desuden testet i en iframe med tilsvarende relevante sandbox-tilladelser. Python-filer er syntakskontrolleret. Streamlit kunne ikke installeres i testmiljøet, så den konkrete Streamlit-server og dens dynamiske iframe-højde skal testes lokalt. Den selvstændige HTML-version bruger præcis samme frontend og datagrundlag som Streamlit.
