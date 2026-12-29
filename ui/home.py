"""The web front end. Start the API first, then run:
"""

import streamlit as st

st.set_page_config(page_title="Claims triage", page_icon=":material/rule:", layout="wide")

pages = [
    st.Page("review_claims.py", title="Review claims", icon=":material/fact_check:"),
    st.Page("new_claim.py", title="New claim", icon=":material/add:"),
]
st.navigation(pages).run()
