# US Layoff Warnings

WARN Act layoff and plant closure notices, searchable by company, state, city, and industry, in a server that runs on its own with no API key and no backend.

This repo carries a complete sample: every assembled notice from calendar 2022, 1,496 notices across 18 states and 116,427 workers affected, with notice dates from 2022-01-03 to 2022-12-30. The full dataset behind it holds 35,031 notices from 27 states plus DC, with notice dates from 1998 to 2026 and 3,320,613 workers affected. The current data is the product, and Second Desk sells it as data packs and API access. The sample is one full past year, complete for that year, so anyone can run the real server against real data and see exactly how it behaves before buying the current file. Built for journalists writing the story before the press release, recruiters and staffing firms, workforce boards, and investors watching for distress signals.

Sample coverage by state: CA 856, FL 102, IA 96, TX 86, WI 59, MA 46, NC 43, NV 42, SC 35, IN 32, VA 30, NY 17, OR 15, KY 15, AL 9, UT 7, SD 5, AK 1. Notice types in the sample: 700 layoffs, 498 closures, 298 where the state did not specify.

## Tools

| Tool | What it returns |
|---|---|
| `search_layoffs` | Notices matching a company name substring, a state code, or an exact site city. Filters compose. |
| `layoffs_by_state` | Every notice in one state, optionally narrowed to one notice year, with the workers affected total for the same filter. |
| `layoffs_by_industry` | Notices whose published industry text contains the word or phrase you give it, such as Manufacturing or Health Care. |
| `recent_layoffs` | Notices from the newest N days of the sample. The newest sample notice is dated 2022-12-30, and every response says so. |
| `layoff_count` | Notice count and workers affected total for a state, a notice year, or the whole sample with no filters. |

Every row carries the fields exactly as the dataset holds them: employer, site city, site state, county, workers affected, notice date, effective date, notice type, the state's own industry text, and the source URL of the state list it came from, so every row can be traced back to its source.

## Setup

1. Clone this repo.
2. Install the one dependency, the MCP SDK: `pip install -r requirements.txt`
3. Run it: `python3 mcp_server.py` for stdio, or `python3 mcp_server.py --transport streamable-http --port 8793` for HTTP. The HTTP transport also answers `GET /health` with the record count, covered states, and newest notice date.

No key, no account, and no environment variables are required. `WARN_DB` points at a different SQLite store if you have one, and `python3 build_db.py` rebuilds the bundled store from the bundled CSV. Run the tests with `python3 -m unittest discover -s tests -v`.

## Example

Request, `layoff_count` with no arguments. Response, exactly as the server returns it:

```json
{"count": 1496, "workers_affected_total": 116427}
```

That is the whole sample: 1,496 notices and 116,427 workers. Add a state or a year and the same two numbers come back for that slice.

## Limits

- It is a sample of one past year, not a feed. The sample's newest notice is dated 2022-12-30. Everything current is in the full dataset, not here.
- Depth varies by state, because states publish differently. California's archive is the deepest in the full dataset at 17,610 notices; in this sample it contributes 856. An empty answer for a state usually means the state did not publish it, not that nothing happened.
- Fields are blank where the state left them blank, never guessed and never backfilled. In the sample, 3 rows have no worker count and 203 have no county.
- Industry is the state's own text, present on 300 of the sample's 1,496 rows and not normalized to one taxonomy. The same sector appears as both "Manufacturing" and "31-33 Manufacturing", and a notice whose state published no industry cannot be found by industry.
- A few dates are wrong in the source and are carried as published. Notice dates are the reliable timeline; effective dates are as filed.
- Rows are company level only. Source columns naming individual contact persons were dropped at ingest and are never carried.

## Pricing (Ladder B)

Pricing (Ladder B): Free tier 50 requests per day. City Heavy $129 per month, 5,000 requests per month included, overage $0.025 per request. Full State Heavy $349 per month, 20,000 requests per month included, overage $0.020 per request. National Pro $899 per month, 60,000 requests per month included, overage $0.012 per request. Enterprise from $12,000 per year, sold directly, with custom volume, bulk delivery, multi key, and invoice billing. Annual billing costs ten months. Founding subscribers from the first year keep their locked rate for life while their plan stays active; these prices apply to new buyers and new keys only.

## License

MIT. See LICENSE. The dataset is compiled from public government published notices. If you reuse the rows, crediting the state list in each row's source URL is the honest way to pass them on.
