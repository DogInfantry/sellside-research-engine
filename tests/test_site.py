"""The hand written texts around the dashboard must agree with each other and with the code."""
import json
import re

from trg_workbench.config import DEFAULT_US_TICKERS, ROOT_DIR

read = lambda name: (ROOT_DIR / name).read_text(encoding="utf-8")


def test_site_texts_agree():
    page = read("index.html")
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])["@graph"]
    assert {"WebApplication", "SoftwareSourceCode", "Dataset"} == {g["@type"] for g in graph}
    version = re.search(r"^version: (.+)$", read("CITATION.cff"), re.M)[1]
    assert f"Sellside Research Engine v{version}," in page
    assert set(re.search(r"^Stocks: (.+)$", read("llms.txt"), re.M)[1].split(", ")) == set(DEFAULT_US_TICKERS)


def test_about_reads_without_javascript():
    page = read("index.html")
    assert page.index("<!-- #app -->") < page.index('<section id="about">')  # #app stays hidden until the data loads
    assert page.count('itemprop="name"') == page.count('itemprop="text"') > 0
