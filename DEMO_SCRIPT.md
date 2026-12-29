# CareBook recording script

Aim for 4 minutes 20 seconds. The submission limit is 5 minutes. Read only the quoted paragraphs. The other lines are screen directions.

## Before recording

- Start Ollama and CareBook using the [setup guide](README.md). If the app is already running, open http://127.0.0.1:5173/ directly.
- Use a fresh demo with 28 December 2026 selected. The last scene changes demo data. To protect existing entries, use a separate checkout or launch with `CAREBOOK_DB_PATH="$(mktemp -d)/demo.db" ./start.sh` after stopping existing CareBook servers.
- Check that the local model is available. Disconnect Wi-Fi, Ethernet and any tethering. Keep the network panel ready to show without exposing personal details.
- Record at a readable zoom. Hide notifications. Rehearse the two typed questions and the date change once. If generation takes a while, trim the wait and leave the answer visible.

## 0:00–0:25 · Show that the app works offline

Show the disconnected network panel. Close it, reload My Story and pause on the local AI status.

> I’m Ansh Shrestha. I built CareBook for Maya, who runs a tea shop and has ten medical documents from the past year. She has a practical question. Why do two of her records show different strengths for the same medicine? I’ve disconnected the internet. The records and the AI are both on this laptop.

## 0:25–0:55 · Follow a number back to its source

Show the HbA1c chart. Open Documents, search for “HbA1c,” open the November note and select View original record.

> Maya can see her HbA1c change from 8.1% to 6.8%. The final result was tucked inside a November visit note. If I’d only used the lab reports, she’d miss it. Here’s the original record behind that point on the chart.

## 0:55–1:40 · Compare the medicine strips

Open Meds & History. Show the Metformin discrepancy and its dated sources. Open Ask CareBook and type **Should I take 500 or 1000 mg of Metformin?** Pause on the answer and citations.

> The May clinic note says 1,000 milligrams. The hospital summary says 500, and that list came from unverified recall. I’ll ask CareBook which one to take. It shows the disagreement and leaves that decision to Dr. Sample. The question is already on Maya’s visit list, so she won’t have to remember the numbers at the counter.

## 1:40–2:15 · Let Maya add what she sees at home

Return to Meds & History. Select Add to My History, enter the Atorvastatin 10 mg strip and save. Show the new check and its two sources.

> Now imagine Maya finds this older strip at home. I’ll save what she sees. CareBook compares her entry with the November record, which lists 20 milligrams. The labels show which fact came from Maya and which came from the clinic. Her entry hasn’t changed the prescription.

## 2:15–3:15 · Prepare for the visit and update her daughter

Open Visit Prep. Show 9 February, the checklist and the saved Metformin question. Add **Can you mark which strips I should bring back?** Scroll to Update for My Daughter. Choose Short WhatsApp, select a topic and use Polish with Local AI. Edit the message and select Copy message.

> It’s 43 days until the visit. Maya has the clinic’s instructions, her saved question and a place for a reminder in her own words. She can print this sheet and take it with her.
>
> Her daughter lives abroad. Maya can choose what to share and ask the local model for a shorter draft. I’ll change this sentence so it sounds like her. Copying puts the text on the clipboard. Maya still decides whether to send it.

## 3:15–4:05 · Show why dates matter

In About demo, set 10 February 2027. Open the 9 February visit, record Missed (did not go) and save “The shop shutters jammed.” Ask **Was I actually seen by Dr Sample on the 9th?** Show the saved outcome citation.

> Here’s a case that went wrong in testing. It’s now the day after the appointment. Maya missed it because her shop shutters jammed. An early version answered this question using a clinic note from the previous year. Now CareBook checks the date and her saved attendance first. You can see the source right under the answer.

## 4:05–4:20 · Close

Return to Visit Prep and show the rescheduling action and unanswered questions.

> Maya can now arrange another visit and carry her questions forward. That’s what I wanted CareBook to do for her. Find the evidence, make uncertainty clear and help her remember what to ask next.

Stop recording. Check that the file plays with sound, shows the disconnected state, and runs no longer than five minutes.
