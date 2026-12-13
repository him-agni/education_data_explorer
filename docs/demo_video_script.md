# Demo video script (about 3 minutes)

Written for: Himani, recording the project's demo video. Each shot lists what to show and a line to say. Record it on the live app, or offline in demo mode (`DEMO_MODE=1 streamlit run app/app.py`). In demo mode every question below is a button, or a link such as `http://localhost:8501/?q=How%20many%20students%20are%20in%20Montgomery%20County%3F`. The demo answers were recorded from the live space on 2026-12-13 and every number in them was checked against gold.

Before recording:
- Restart the app if it has stopped (`databricks bundle run dmv_explorer`, from main).
- Use a 1280x800 window, light theme, and zoom to 110%.
- Start each take from a fresh page ("Start a new conversation").
- On the live app, Genie words its replies a little differently each time: check the numbers you say against the screen, or record in demo mode.

| # | Time | Show | Say |
|---|---|---|---|
| 1 | 0:00-0:15 | The start page: title, the data-as-of line, the example questions | "This app answers plain-English questions about public schools in Virginia, Maryland and DC over ten school years, and about the neighborhoods around them. It shows the answer, a chart or a map, and the SQL behind it." |
| 2 | 0:15-0:40 | Click "How many students did Howard County Public Schools in Maryland have in each school year?" The line chart, then the table, then open "SQL that Genie ran" | "The answer comes from Databricks Genie over tables I built and checked. Every answer shows its SQL, so it can be verified. Howard County peaked in 2019-20 and had 57,565 students in 2024-25." |
| 3 | 0:40-0:55 | Ask "Which five Maryland school districts had the most students in 2024-25?" Point at the bars | "Rankings are drawn as ranked bars. Montgomery County is the largest district in Maryland, with 159,181 students." |
| 4 | 0:55-1:15 | Ask "List the high schools in Arlington in 2023-24." Point at the map, hover a point | "A list of schools comes with a map: the four high schools Arlington operated in 2023-24." |
| 5 | 1:15-1:35 | Ask "What was the median household income in ZIP code 20814 in each period?" | "Neighborhood figures come from the Census Bureau's five-year surveys, in 2024 dollars, and always with their margin of error: about 157,000 dollars, then 151,000, both marked reliable." |
| 6 | 1:35-1:55 | Ask "What was the poverty rate in the neighborhood around Annandale High School?" | "Poverty around a school means the residents of its census tract, not its students: 8.1 percent, then 14.2. Both are marked use with caution, because the margins are wide." |
| 7 | 1:55-2:05 | Ask "How many students are in Montgomery County?" | "Montgomery County exists in both Maryland and Virginia, so it asks which one instead of guessing." |
| 8 | 2:05-2:20 | Ask "Which DMV neighborhood is the best place to buy a house?" | "The data describes places but does not rate them, so it declines, and offers facts about a ZIP area instead. It also never ranks neighborhoods by race." |
| 9 | 2:20-2:45 | The README's architecture diagram, then the evaluation report's results table | "Behind it: four public sources, raw files to bronze, silver and gold, with 162 data-quality rules that stop the pipeline before bad data is published. Accuracy was measured on 42 held-out questions, asked once: 38 were right, and every question it should decline or ask back about, it did." |
| 10 | 2:45-3:00 | The GitHub repo page | "Everything is code, from the pipeline and grants to the Genie space and its evaluation. It is in the repo, with the decisions written down." |

Optional, if there is time: "How many public charter schools operated in DC in each school year?" (125 in 2024-25; DC counts each public charter school as its own district).

Do not show: the workspace URL in the address bar (crop it, or use demo mode on localhost), email addresses, or the Databricks sidebar with workspace names.
