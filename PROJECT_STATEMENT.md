# CareBook
Ansh Shrestha · Vectrah Technology · Software Engineering Internship

## Which strip should Maya bring?
Maya runs a tea shop. She has ten medical documents, two different Metformin strengths at home and a habit of forgetting questions at the clinic. I built CareBook around the moment she picks up those strips. She can compare the records, see why they disagree and save the question for her next visit.

## How I decided what to trust
The May clinic note records 1,000 mg. The July discharge summary lists 500 mg based on unverified recall. Picking the newest number would hide that difference. CareBook shows the source text and leaves the dose decision to Maya’s doctor. Maya can add what she has at home without changing either record. A general clinic leaflet carries its own label so it cannot be mistaken for a personal instruction.

I used Python to calculate trends, compare medicines and track visits. That lets the chart include results embedded in November’s visit note. Maya can follow her HbA1c from 8.1% to 6.8% and open the evidence behind it. SQLite full-text search finds passages locally. A small model explains them and drafts an editable update for her daughter. Maya chooses what to copy.

## What went wrong in testing
I simulated 10 February and marked the previous day’s visit as missed. Asked whether Maya had been seen “on the 9th,” the assistant used a note from the previous year. It also answered a question about tomorrow with instructions for a later appointment.

I changed the order of operations. Recognized scheduling questions now check the simulated date and saved attendance first. A replacement visit keeps a link to the missed one. If several dates fit, CareBook asks which one Maya means. I added regression tests for those exact questions, including when Ask opens from an older document.

## Limits and development tools
CareBook is a single-patient demo with no account isolation. It was built for the ten supplied PDF layouts. Unfamiliar phrasing can still confuse the model, and a generated summary can omit context. Maya can inspect the original text. If generation fails, the portal can show a prepared summary.

I developed on Linux with an AMD Ryzen 5 2500U and about 14.6 GiB of usable memory. The portal runs locally with React, FastAPI, SQLite and Ollama’s qwen2.5:3b. I used Codex and Gemini to help implement features, debug failures and test simulated patient journeys.
