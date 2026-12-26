"""Web version of the Power BI dashboard. From the project folder: streamlit run app/dashboard.py"""
import streamlit as st

import views

st.set_page_config(page_title="BidOrWait", layout="wide")
st.navigation([
    st.Page(views.summary, title="Summary", url_path="summary", default=True),
    st.Page(views.forecast, title="Forecast quality", url_path="forecast"),
    st.Page(views.day, title="One battery day", url_path="day"),
    st.Page(views.assumptions, title="Assumptions", url_path="assumptions"),
    st.Page(views.live, title="Live forward test", url_path="live"),
], position="top").run()
st.caption(views.NOTE)
