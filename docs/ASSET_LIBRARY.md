# Asset library

The Author picks from these types when building classes, based on the objective, skill type and learner preferences. It may also **invent new formats** it believes will support learning and reinforcement; invented types are stored with `is_ai_invented = true` and promoted into the library if they perform well (engagement, ratings, mastery gains).

Seed the `asset_types` table from this list. `generated_by_code` = numbers/answers must be computed by code, with the LLM writing only wording.

| key | name | category | notes |
| --- | --- | --- | --- |
| lesson_text | Lesson text | core | Cited, retrieval-grounded explanation |
| slides | Slide deck | core | From lesson markdown (Marp/Slidev) |
| quiz_mcq | Multiple-choice quiz | assessment | Per objective, with feedback |
| flashcards | Flashcards | assessment | Feed FSRS reviews |
| worked_example | Step-by-step worked example | practice | Reveal one step at a time |
| numeric_problem | Numeric problem | practice | generated_by_code |
| spreadsheet_exercise | Spreadsheet exercise | practice | Auto-checked cells, downloadable .xlsx; generated_by_code |
| calculator_sim | Calculator / what-if simulator | practice | Sliders, sensitivity |
| spot_the_error | Spot the error | practice | Planted mistakes, hints cost points |
| branching_case | Branching case study | practice | Decisions with consequences, live dashboard, debrief |
| code_notebook | Code notebook | practice | Jupyter-style |
| teach_back | Teach-back session | practice | Learner explains to a "confused student" AI |
| concept_map | Concept map / flow diagram | visual | |
| data_chart | Chart from real data | visual | |
| annotated_document | Annotated real document | visual | e.g. Companies House / SEC filings with highlights and margin notes |
| animated_explainer | Short animated explainer | visual | e.g. Manim |
| cheat_sheet | Cheat sheet / formula card | visual | Printable |
| mock_exam | Mock exam + mark scheme | assessment | |
| rubric_writing | Written task with rubric | assessment | Marked by Examiner |
| summary | Book / paper summary | reading | |
| glossary | Personal glossary | reading | Grows over the course |
| workbook | Printable workbook | reading | PDF |
| audio_commute | Commute episode | audio | ~10 min recap/preview |
| audio_debate | Debate episode | audio | Two hosts, opposing views |
| audio_interview | Simulated practitioner interview | audio | |
| audio_flashcards | Spoken flashcards | audio | |
| external_video | Embedded video | external | YouTube etc.; start/end timestamps, AI notes, short quiz |
| external_podcast | Embedded podcast episode | external | |
| external_courseware | Open courseware | external | |
| external_web_tool | Interactive web tool | external | |
| reading_recommendation | Book / journal / article recommendation | external | Tagged by level, minutes, objective |
| live_data | Live data exercise | real_world | Filings, market/economic data |
| simulated_practice | Simulated real-world practice | real_world | Risk-free simulation of an ongoing real activity (e.g. a paper-trading portfolio), reviewed by a practitioner persona |
| own_data_exercise | Own-data exercise | real_world | Only with permission |
| real_world_challenge | Real-world challenge | real_world | Apply / Prove / Show / Use |
| anki_export | Anki deck export | around | |
| calendar_block | Calendar study block | around | Only if agreed at kickoff |
| progress_report | Monthly progress report | around | |
| portfolio_item | Portfolio piece | around | |
