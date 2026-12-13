"""The public demo (v2 Phase 8): the real app in demo mode, answering only with recorded answers.

A public host (Streamlit Community Cloud) runs this file. It forces demo mode before the app reads its
settings, so the public page never needs or uses Databricks credentials, whatever the host's environment.
Run it locally with `streamlit run app/demo_app.py`.
"""

import os
import pathlib
import runpy

os.environ["DEMO_MODE"] = "1"
for name in ("GENIE_SPACE_ID", "DATABRICKS_WAREHOUSE_ID"):
    os.environ.pop(name, None)

runpy.run_path(str(pathlib.Path(__file__).with_name("app.py")), run_name="__main__")
