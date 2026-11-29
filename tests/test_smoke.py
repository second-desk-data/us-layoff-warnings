#!/usr/bin/env python3
"""Smoke tests for the US Layoff Warnings MCP server helpers.

Runs the plain query helpers behind the tools against the bundled
2022 sample and pins the sample's published facts: totals, the CA
count, the sample year count, the recency anchor, and the industry
caveat. No network.

Setup: pip install -r requirements.txt
Run:   python3 -m unittest discover -s tests -v   (from the repo root)
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mcp_server as srv


class TestSnapshotFacts(unittest.TestCase):
    def test_total_count(self):
        body = srv.layoff_count_impl()
        self.assertEqual(body["count"], 1496)
        self.assertEqual(body["workers_affected_total"], 116427)

    def test_california_count(self):
        self.assertEqual(srv.layoff_count_impl(state="CA")["count"], 856)

    def test_sample_year(self):
        self.assertEqual(srv.layoff_count_impl(year="2022")["count"], 1496)

    def test_anchor(self):
        self.assertEqual(srv.ANCHOR, "2022-12-30")


class TestTools(unittest.TestCase):
    def test_search_company(self):
        body = srv.search_layoffs_impl(company="Computershare")
        self.assertGreaterEqual(body["count"], 1)
        row = body["results"][0]
        self.assertEqual(row["site_city"], "Jacksonville")
        self.assertEqual(row["site_state"], "FL")

    def test_search_bad_state(self):
        self.assertEqual(srv.search_layoffs_impl(state="XX")["error"],
                         "bad_state")

    def test_by_state_year(self):
        body = srv.layoffs_by_state_impl("CA", year="2022", limit=5)
        self.assertEqual(body["state"], "CA")
        self.assertTrue(all(r["site_state"] == "CA"
                            for r in body["results"]))
        self.assertTrue(all((r["notice_date"] or "").startswith("2022")
                            for r in body["results"]))

    def test_by_industry(self):
        body = srv.layoffs_by_industry_impl("Manufacturing")
        self.assertGreaterEqual(body["count"], 38)
        self.assertTrue(all("manufacturing" in (r["industry_raw"] or "").lower()
                            for r in body["results"]))

    def test_recent_window(self):
        body = srv.recent_layoffs_impl(7, limit=100)
        self.assertEqual(body["dataset_newest_notice_date"], "2022-12-30")
        self.assertEqual(body["cutoff_date"], "2022-12-24")
        self.assertTrue(all("2022-12-24" <= r["notice_date"] <= "2022-12-30"
                            for r in body["results"]))

    def test_recent_bad_days(self):
        self.assertEqual(srv.recent_layoffs_impl(0)["error"], "bad_days")


if __name__ == "__main__":
    unittest.main()
