# Demo video script (about 2.5 minutes)

Written for: Himani, recording the project's demo video. Each shot lists what to show and a line to say. Record it on the live app, or offline in demo mode (`DEMO_MODE=1 streamlit run app/app.py`). In demo mode every question below is a button, or a link such as `http://localhost:8501/?q=How%20many%20students%20are%20in%20Richmond%3F`.

Before recording:
- Restart the app if it has stopped (`databricks bundle run explorer`).
- Use a 1280x800 window, light theme, and zoom to 110%.
- Start each take from a fresh page ("Start a new conversation").

| # | Time | Show | Say |
|---|---|---|---|
| 1 | 0:00-0:15 | The start page: title, the data-as-of line, the example questions | "This app answers plain-English questions about ten years of Virginia public school enrollment. It shows the answer, a chart and the SQL behind it." |
| 2 | 0:15-0:40 | Click "How many students did Virginia Beach have in each school year?" The line chart, then the table, then open "SQL that Genie ran" | "The answer comes from Databricks Genie over tables I built and checked. Every answer shows its SQL, so it can be verified." |
| 3 | 0:40-1:00 | Ask "Which five school divisions gained the most students from 2015-16 to 2024-25?" Point at the bars | "Rankings are drawn as ranked bars of the measure asked about. Loudoun gained the most, about 5,300 students." |
| 4 | 1:00-1:20 | Ask "What percentage of Fairfax County elementary students were Asian in 2024-25?" | "Race by grade came from a user question: someone asked about elementary grades, so I added race for every grade to the pipeline. The answer is 17.22 percent." |
| 5 | 1:20-1:35 | Ask "How many students are in Richmond?" | "Virginia has a Richmond City and a Richmond County, so it asks which one instead of guessing." |
| 6 | 1:35-1:50 | Type "What is the average class size?" | "Questions the data cannot answer are declined at once, without guessing." |
| 7 | 1:50-2:20 | The README's architecture diagram, then the evaluation report's results table | "Behind it: raw files to bronze, silver and gold, with 53 data-quality rules that stop the pipeline before bad data is published. Accuracy was measured on held-out questions asked once: 17 of 19 on the original space." |
| 8 | 2:20-2:30 | The GitHub repo page | "Everything is code, from the pipeline and grants to the Genie space and evaluation. It is in the repo, with the decisions written down." |

Do not show: the workspace URL in the address bar (crop it, or use demo mode on localhost), email addresses, or the Databricks sidebar with workspace names.
