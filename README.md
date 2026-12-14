# Kommunal momsscreening

Jeg har udviklet en prototype på baggrund af faktiske offentlige regnskaber, aktivitetsdata, offentliggjorte tilskudssatser og positivlistens regler. Analysen undersøger midlertidige botilbud og private daginstitutioner med henblik på at identificere relevante kontrolsager. Samlet projektversion, 14. december 2026.

## Start her (Windows)

1. Stop en eventuel tidligere Streamlit-server med Ctrl+C i dens terminal. Luk det gamle VS Code-workspace. Behold den gamle projektmappe som sikkerhedskopi indtil den nye version er verificeret.
2. Udpak hele ZIP-arkivet i en ny mappe, f.eks. på skrivebordet. Åbn selve `Kommunal-momsscreening` i VS Code med File > Open Folder. Brug ikke Add Folder to Workspace. `app.py` skal ligge direkte i den åbnede mappe.
3. Dobbeltklik `START_WINDOWS.bat` i Stifinder. Der oprettes et nyt virtuelt Python-miljø, og pakkerne installeres ved behov. Python skal være installeret, og første pakkeinstallation kræver internet.
4. Åbn http://localhost:8501, hvis browseren ikke åbner automatisk. Den nye forside viser særskilte analyseområder og Hent PDF ud for hver kommune. Stop serveren med Ctrl+C.

Alternativt, fra projektets PowerShell-terminal:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8501
```

Ingen analysescripts eller dataudtræk er nødvendige for at starte siden. Ønsker du blot at se eller dele værktøjet, åbn `reports/Kommunal momsscreening.html` i en almindelig browser. Denne selvstændige demonstration er et øjebliksbillede med alle rapporter. Den kræver hverken Python eller internet.

## Indhold og datagrundlag

- `app.py`, `.streamlit/config.toml` og `src/screening_*`: nyeste brugerflade med områdespecifik screening, søgning, prioritet, rapportdownload og metode.
- `src/01_...` til `11_...`: samtlige scripts fra dataindsamling til rapporter.
- `data/raw`: fem originale pilotudtræk samt tilskudssatser for 2022 og 2023.
- `data/processed/historical`: de faktiske historiske paneler fra brugerens lokale kørsel (784 botilbudsrækker og 490 dagtilbudsrækker).
- `data/rules`: positivlistens indarbejdede satser og kildehenvisninger.
- `outputs`: pilotanalyse, historisk datakontrol, modeller, validering, følsomhed og prioritering.
- `reports`: alle 27 individuelle PDF-rapporter, den selvstændige HTML-visning.
- `docs`: pilotdokumentation og dokumentation for ny brugerflade. De oprindelige installationsinstruktioner i disse arkivdokumenter er erstattet af ovenstående.

### Arkivets afgrænsning

De oprindelige, historiske API-svar og tilhørende metadata/request-filer fra din lokale computer er ikke uploadet i samtalen og er derfor ikke med i ZIP-filen. De historiske paneler og datakontrolfiler er derimod med. Originale PDF-kilder til tilskudssatserne er heller ikke med; kildehenvisninger findes i datasættene. Behold derfor gerne din gamle mappe som arkiv. Det virtuelle miljø er ikke med, fordi det er maskinafhængigt.

Hvis du senere ønsker at genskabe API-udtræk og metadata, kør først `src/01_download_data.py` og derefter `src/04_expand_history.py`. Det kræver internet og kan afvige fra det arkiverede snapshot ved revisioner i Statistikbanken. Script 04 kontrollerer 2025 mod det hentede pilotudtræk. De øvrige analyser kan reproduceres uden API fra de medfølgende paneler. Kør eventuelle opdateringer i en kopi, så det oprindelige snapshot bevares.

## Reproducer analyserne (valgfrit)

Kør følgende i projektets PowerShell-terminal efter installation. Det overskriver afledte resultater. Kør ikke 01 eller 04, hvis du vil bevare det arkiverede historiske datagrundlag uændret.

```powershell
$python = '.\.venv\Scripts\python.exe'
$scripts = @('02_build_dataset','03_descriptive_analysis','05_botilbud_benchmark','06_validate_botilbud','07_dagtilbud_model','08_dagtilbud_history','09_screening_quality','10_prioritize_cases','11_report_generator','screening_web')
foreach ($script in $scripts) {
    & $python "src/$script.py"
    if ($LASTEXITCODE -ne 0) { throw "Fejl i $script" }
}
```

## Faglig afgrænsning

Botilbud (5.38.52): aktivitets- og regnskabsbaseret screening, 2022–2025. Private daginstitutioner (5.25.19): tilskudsbaseret screening, 2022–2023. For dagtilbud er 2024–2025 kun observerede forholdstal. De to typer af udgiftsindikatorer er ikke sammenlignelige som økonomiske gevinster. 27 kommuner er udvalgt til nærmere kontrol; prioritet er en arbejdsrækkefølge og ikke en fejlsandsynlighed. Scenarier er betingede regneeksempler. Faktisk manglende momsrefusion er ikke observeret. Der er ikke adgang til konkrete refusionsposteringer eller uafhængig leverandørfordeling.

Se også `docs/TESTSTATUS.md` for kontrol af denne samlede pakke.
