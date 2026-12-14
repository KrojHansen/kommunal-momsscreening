"""Kommunal momsscreening: Brugerflade til kommunal momsscreening."""
from pathlib import Path
import sys
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from screening_web import build_page

st.set_page_config(page_title='Kommunal momsscreening',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>
[data-testid="stAppViewContainer"]{background:#f7f8f6;}
[data-testid="stMainBlockContainer"], .block-container{max-width:1440px;padding:1.25rem 1.5rem 1.5rem;}
[data-testid="stHeader"]{background:transparent;}
</style>''',unsafe_allow_html=True)

# Cache keyed by actual input versions, not a stale embedded data snapshot.
@st.cache_data(show_spinner=False)
def render_page(root,versions):
    return build_page(Path(root))

try:
    files=[*list((ROOT/'outputs/prioritization').glob('*.csv')),
           ROOT/'outputs/validation/botilbud_annual_crosscheck.csv',
           ROOT/'outputs/dagtilbud_historical/dagtilbud_2022_2023_annual.csv',
           ROOT/'outputs/dagtilbud_historical/dagtilbud_2022_2023_group_check.csv',
           ROOT/'data/processed/historical/dagtilbud_panel.csv',
           ROOT/'outputs/screening/verified_positive_list.csv',
           ROOT/'src/11_report_generator.py',ROOT/'src/screening_web.py',ROOT/'src/screening_interface.html']
    versions=tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) for p in files)
    with st.spinner('Indlæser analyser og kommunerapporter …'):
        html=render_page(str(ROOT),versions)
except (OSError,ValueError,KeyError) as e:
    st.error(f'Kunne ikke indlæse screeningsgrundlaget. Kontrollér at script 01–10 er kørt, og at opdateringspakken er placeret korrekt. Detalje: {e}')
    st.stop()

# Current Streamlit versions support dynamic height for trusted local HTML.
# Older versions can still run the same interface in a scrollable frame.
from streamlit.errors import StreamlitAPIException

def fallback():
    import streamlit.components.v1 as components
    components.html(html,height=1150,scrolling=True)

if hasattr(st,'iframe'):
    try:
        st.iframe(html,height='content',alt='Kommunescreening med søgning og PDF-rapporter')
    except (TypeError, StreamlitAPIException):
        fallback()
else:
    fallback()
