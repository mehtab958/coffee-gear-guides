# Kettle & Burr

A static Amazon affiliate site about home coffee gear.

```bash
pip install -r requirements.txt pytest
python -m kettleburr.cli build --preview     # then open _site/index.html
python -m kettleburr.cli links               # list every Amazon link
python -m kettleburr.cli promote --dry-run   # show the next Threads post
python -m pytest -q tests
```
