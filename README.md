# Tarangini Packaging: the story in its filings

A page that turns 19 filings from a made-up company into a story a business owner can understand in about a minute.

It shows what happened each year, how revenue and profit changed, and the eight problems found in the data. Each problem says what was filed, what was done about it, why, and whether that is certain, an assumption or still unknown.

## The main decisions

- **2023-24 revenue** was filed as ₹8.91 lakh, between years of ₹6.38 crore and ₹11.25 crore. It is read as crore and marked as an assumption. A switch shows the charts with and without this fix.
- **2020-21** has no accounts, so the charts show a gap, not an estimate.
- **The loan repayment** is dated before the loan, so its date is shown as unclear.
- **2021-22** uses the revised accounts, and a duplicate 2018-19 filing is counted once.

## Files

| File | What it holds |
|---|---|
| `filings.json` | The original data, never edited |
| `corrections.json` | Each problem found and the decision made |
| `build.py` | Combines the two and works out the figures |
| `template.html` | The design and fixed text |
| `index.html` | The finished page |
| `ai-chats/` | The AI chat used to build this |
| `export_chat.py` | Copies the chat log into Markdown |

## Rebuild the page

Needs Python 3 and nothing else.

```bash
python3 build.py
```

Built with Claude Code.
