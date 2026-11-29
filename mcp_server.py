#!/usr/bin/env python3
"""
US Layoff Warnings — MCP server (Model Context Protocol).

Exposes the bundled US WARN layoff dataset to MCP clients (Claude,
Cursor, agent runtimes, MCP marketplaces) as tools. The dataset is
SELF-CONTAINED: a SQLite snapshot of 35,031 company-level WARN
notices ships in this repo (data/us-warn.db, built from
data/us-warn.csv by build_db.py). There is no live backend and no
API key — the server reads only the bundled file.

The data comes from WARN (Worker Adjustment and Retraining
Notification) notice lists published by state labor and workforce
agencies, assembled by Second Desk on 2026-11-26. Rows are
company-level only, exactly as the dataset holds them: employer,
site city/state, workers affected, notice and effective dates,
notice type, the industry text where the state published one, and
the source URL of the state list the row came from. See README.md
for coverage by state and the honest limits of the snapshot.

Tools:
    search_layoffs      — search notices by company, state, and/or city
    layoffs_by_state    — every notice in one state, optional year
    layoffs_by_industry — notices whose published industry text matches
    recent_layoffs      — notices from the newest N days OF THE SNAPSHOT
                          (anchored to its newest notice date, returned
                          in every response — this is a static file,
                          not a live feed)
    layoff_count        — notice count + workers-affected total for a
                          state and/or notice year

Requirements: the official Python MCP SDK:

    pip install -r requirements.txt        # pins mcp>=1.2,<2

Data store: WARN_DB env var, else data/us-warn.db beside this file
(rebuild it from the bundled CSV with: python3 build_db.py).

Run:
    python3 mcp_server.py                          # stdio (default)
    python3 mcp_server.py --transport streamable-http --port 8793
The streamable-http transport also serves a plain GET /health for
host health checks alongside the MCP endpoint at /mcp.
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Boot: open the bundled snapshot read-only and pin its facts
# ---------------------------------------------------------------------------

DB_PATH = Path(os.environ.get("WARN_DB") or (ROOT / "data" / "us-warn.db"))
if not DB_PATH.exists():
    raise SystemExit(f"SQLite store not found at {DB_PATH}. "
                     f"Build it first: python3 build_db.py")
_conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
_conn.row_factory = sqlite3.Row

TOTAL = _conn.execute("SELECT COUNT(*) FROM layoffs").fetchone()[0]
STATES = [r[0] for r in _conn.execute(
    "SELECT DISTINCT site_state FROM layoffs ORDER BY site_state")]
ANCHOR = _conn.execute("SELECT MAX(notice_date) FROM layoffs").fetchone()[0]

COLUMNS = [
    "employer", "site_city", "site_state", "county", "workers_affected",
    "notice_date", "effective_date", "notice_type", "notice_type_raw",
    "industry_raw", "locations_raw", "workers_note", "short_notice",
    "source_url", "source_state",
]

mcp = FastMCP(
    "US Layoff Warnings",
    instructions=(
        "Search 35,031 US WARN layoff and plant-closure notices "
        "(27 states + DC, notice dates 1998-2026) from state-published "
        "WARN lists, bundled as a static snapshot assembled "
        "2026-11-26. Company-level rows only. 'Recent' is anchored "
        "to the snapshot's newest notice date, which every recent "
        "response states — this is not a live feed."),
)


# ---------------------------------------------------------------------------
# Query helpers (plain functions; the tools below are thin wrappers)
# ---------------------------------------------------------------------------


def _page(where, args, limit, offset):
    count = _conn.execute(
        f"SELECT COUNT(*) FROM layoffs WHERE {where}", args).fetchone()[0]
    workers = _conn.execute(
        f"SELECT COALESCE(SUM(workers_affected), 0) FROM layoffs "
        f"WHERE {where}", args).fetchone()[0]
    rows = _conn.execute(
        f"SELECT {', '.join(COLUMNS)} FROM layoffs WHERE {where} "
        "ORDER BY (notice_date IS NULL), notice_date DESC, employer "
        "LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
    return {
        "count": count,
        "workers_affected_total": int(workers),
        "limit": limit,
        "offset": offset,
        "results": [dict(r) for r in rows],
    }


def _clamp(limit, offset):
    return min(max(int(limit), 1), 100), max(int(offset), 0)


def _check_state(state):
    s = (state or "").strip().upper()
    if s not in STATES:
        return None, {"error": "bad_state",
                      "detail": f"No notices for state '{state}'.",
                      "valid_states": STATES}
    return s, None


def _check_year(year):
    if year is None:
        return None, None
    y = str(year).strip()
    if len(y) != 4 or not y.isdigit():
        return None, {"error": "bad_year",
                      "detail": "year must be a 4-digit notice year, "
                                "e.g. 2025."}
    return y, None


def search_layoffs_impl(company=None, state=None, city=None,
                        limit=25, offset=0):
    clauses, args = ["1=1"], []
    if state:
        s, err = _check_state(state)
        if err:
            return err
        clauses.append("site_state = ?")
        args.append(s)
    if company:
        clauses.append("employer LIKE ?")
        args.append(f"%{company.strip()}%")
    if city:
        clauses.append("site_city = ? COLLATE NOCASE")
        args.append(city.strip())
    limit, offset = _clamp(limit, offset)
    return _page(" AND ".join(clauses), args, limit, offset)


def layoffs_by_state_impl(state, year=None, limit=25, offset=0):
    s, err = _check_state(state)
    if err:
        return err
    y, err = _check_year(year)
    if err:
        return err
    clauses, args = ["site_state = ?"], [s]
    if y:
        clauses.append("substr(notice_date, 1, 4) = ?")
        args.append(y)
    limit, offset = _clamp(limit, offset)
    body = _page(" AND ".join(clauses), args, limit, offset)
    body["state"] = s
    if y:
        body["year"] = y
    return body


def layoffs_by_industry_impl(industry, limit=25, offset=0):
    term = (industry or "").strip()
    if not term:
        return {"error": "bad_industry",
                "detail": "industry is required: a word or phrase from "
                          "the industry text states published, e.g. "
                          "'Manufacturing' or 'Health Care'."}
    limit, offset = _clamp(limit, offset)
    body = _page("industry_raw LIKE ?", [f"%{term}%"], limit, offset)
    body["industry_query"] = term
    body["industry_note"] = (
        "Industry is the text the state published with the notice "
        "(industry_raw), present on 7,390 of 35,031 rows; notices "
        "whose state published no industry cannot match.")
    return body


def recent_layoffs_impl(days, limit=25):
    if int(days) < 1:
        return {"error": "bad_days",
                "detail": "days must be a positive integer."}
    ref = datetime.strptime(ANCHOR, "%Y-%m-%d").date()
    cutoff = (ref - timedelta(days=int(days) - 1)).isoformat()
    limit, _ = _clamp(limit, 0)
    body = _page("notice_date >= ?", [cutoff], limit, 0)
    body["dataset_newest_notice_date"] = ANCHOR
    body["cutoff_date"] = cutoff
    body["recency_note"] = (
        "Static snapshot: 'recent' counts back from the newest "
        "notice date in the file, not from today.")
    return body


def layoff_count_impl(state=None, year=None):
    clauses, args = ["1=1"], []
    body = {}
    if state:
        s, err = _check_state(state)
        if err:
            return err
        clauses.append("site_state = ?")
        args.append(s)
        body["state"] = s
    y, err = _check_year(year)
    if err:
        return err
    if y:
        clauses.append("substr(notice_date, 1, 4) = ?")
        args.append(y)
        body["year"] = y
    where = " AND ".join(clauses)
    count = _conn.execute(
        f"SELECT COUNT(*) FROM layoffs WHERE {where}", args).fetchone()[0]
    workers = _conn.execute(
        f"SELECT COALESCE(SUM(workers_affected), 0) FROM layoffs "
        f"WHERE {where}", args).fetchone()[0]
    body.update({"count": count, "workers_affected_total": int(workers)})
    return body


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def search_layoffs(
    company: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Search WARN layoff notices. All filters are optional and
    compose: company is a case-insensitive substring match on the
    employer name, state is a 2-letter state code, city is an exact
    (case-insensitive) site city. Returns {count,
    workers_affected_total, limit, offset, results} ordered by
    notice date, newest first."""
    return search_layoffs_impl(company=company, state=state, city=city,
                               limit=limit, offset=offset)


@mcp.tool()
def layoffs_by_state(
    state: str,
    year: Optional[str] = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Every WARN notice in one state (2-letter code), optionally
    narrowed to one notice year. Returns the matching count, the
    workers-affected total for the same filter, and a page of
    notices ordered by notice date, newest first."""
    return layoffs_by_state_impl(state, year=year, limit=limit,
                                 offset=offset)


@mcp.tool()
def layoffs_by_industry(
    industry: str,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """WARN notices whose published industry text contains the given
    word or phrase (e.g. 'Manufacturing', 'Health Care', 'Retail').
    Industry is the text the state published with the notice and is
    present on 7,390 of 35,031 rows, so an empty result can mean the
    state published no industry for its notices, not that no layoffs
    happened."""
    return layoffs_by_industry_impl(industry, limit=limit, offset=offset)


@mcp.tool()
def recent_layoffs(days: int, limit: int = 25) -> dict:
    """Notices from the newest N days OF THE SNAPSHOT: notice dates
    within N days of the dataset's newest notice date (2026-11-20),
    which the response states as dataset_newest_notice_date. This
    is a static file assembled 2026-11-26, not a live feed."""
    return recent_layoffs_impl(days, limit=limit)


@mcp.tool()
def layoff_count(
    state: Optional[str] = None,
    year: Optional[str] = None,
) -> dict:
    """Count WARN notices and total workers affected, optionally
    filtered by state (2-letter code) and/or notice year. With no
    filters it returns the whole snapshot: 35,031 notices and
    3,320,613 workers affected (2,159 rows carry no worker count
    and add nothing to the total)."""
    return layoff_count_impl(state=state, year=year)


try:
    from starlette.responses import JSONResponse

    @mcp.custom_route("/health", methods=["GET"])
    async def _health(request):  # hosted health check (HTTP transport)
        return JSONResponse({
            "status": "ok", "service": "us-layoff-warnings-mcp",
            "records": TOTAL, "states": STATES,
            "newest_notice_date": ANCHOR})
except Exception:  # older SDK without custom_route: hosted check
    pass               # falls back to /mcp; stdio is unaffected


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--transport", choices=["stdio", "streamable-http"],
                    default="stdio")
    try:
        default_port = int(os.environ.get("PORT", "8793"))
    except ValueError:
        default_port = 8793
    ap.add_argument("--port", type=int, default=default_port,
                    help="streamable-http listen port "
                         "(default: PORT env var, else 8793)")
    ap.add_argument("--host", default="127.0.0.1",
                    help="streamable-http bind address")
    args = ap.parse_args()
    if args.transport == "streamable-http":
        mcp.settings.host = args.host
        mcp.settings.port = args.port
    print(f"US Layoff Warnings MCP server: {TOTAL} records, "
          f"{len(STATES)} states, newest notice {ANCHOR}, "
          f"transport={args.transport}", file=sys.stderr)
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
