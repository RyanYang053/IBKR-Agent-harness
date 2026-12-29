"""Streamlit entry point kept at the repository root for `streamlit run dashboard.py`.

The dashboard itself lives in ``personal_agent/dashboard.py`` so it ships with the package
(``ibkr-agent dashboard`` / ``ibkr-agent dashboard --demo``). ``runpy`` re-executes it on
every Streamlit rerun.
"""

import runpy

runpy.run_module("personal_agent.dashboard", run_name="__main__")
