# Omarchy Bridge Tools ♠
Duplicate bridge **scorer + traveller + convention card** in one offline Omarchy plugin. No bidding trainer, no accounts, no network beyond localhost.
![Bridge Tools](assets/screenshot.png)
## Features
- Scorer: level/suit/declarer/double/redouble/vulnerability/tricks, NS/EW score, IMPs vs par/datum.
- Traveller: boards, NS/EW pairs, contract, lead, matchpoints, %, running totals, CSV/JSON export, persistent local data.
- Convention card: editable (default Acol), save/print/export text.
## Run
`omarchy-bridge-tools` — opens http://127.0.0.1:8795/ . Data: `~/.local/share/omarchy-bridge-tools/data.json`.
## Tests
`python3 -m unittest discover -s tests -v`
MIT © 2026 Brian Ward
