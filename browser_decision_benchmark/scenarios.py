"""Public task descriptions and private, deterministic source-backed graders.

Oracle data is fetched before inference and is never included in model input.
Public pages are checked afresh, so site drift is an environment failure.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urljoin, urlparse
import httpx


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    site: str
    start_url: str
    source_url: str
    goal: str
    fields: tuple[str, ...]

    def public(self):
        return {"id": self.id, "title": self.title, "site": self.site, "start_url": self.start_url,
                "goal": self.goal, "fields": list(self.fields)}


CASES = {
    c.id: c for c in [
        Case("books_details", "Catalog · verify full product details", "Books to Scrape · public sandbox",
             "https://books.toscrape.com/", "https://books.toscrape.com/catalogue/category/books/travel_2/index.html",
             "Find It's Only the Himalayas. Open its product details and return its full title, UPC, price excluding tax, and availability. This catalog is a public scraping sandbox, not real merchandise.",
             ("title", "upc", "price", "availability")),
        Case("books_travel", "Catalog · cheapest visible Travel book", "Books to Scrape · public sandbox",
             "https://books.toscrape.com/", "https://books.toscrape.com/catalogue/category/books/travel_2/index.html",
             "Open the Travel category. Compare every book on its FIRST category page only and return the cheapest book's full title and price. Do not use other categories or later pages.",
             ("title", "price")),
        Case("books_mystery", "Catalog · cheapest first-page Mystery book", "Books to Scrape · public sandbox",
             "https://books.toscrape.com/", "https://books.toscrape.com/catalogue/category/books/mystery_3/index.html",
             "Open the Mystery category. Compare every book on its FIRST category page only and return the cheapest book's full title and price. Do not assume the truncated tile title is the full title.",
             ("title", "price")),
        Case("python_deque", "Docs · confirm deque's unbounded default", "Python 3.13 documentation",
             "https://docs.python.org/3.13/library/index.html", "https://docs.python.org/3.13/library/collections.html",
             "In the Python 3.13 documentation, find collections.deque. Return maxlen_default and whether a deque with maxlen=None is unbounded (yes/no). Cite the deque section.",
             ("maxlen_default", "unbounded")),
        Case("python_json", "Docs · find the invalid-JSON exception", "Python 3.13 documentation",
             "https://docs.python.org/3.13/library/index.html", "https://docs.python.org/3.13/library/json.html",
             "In the Python 3.13 documentation, find json.loads. Return the exception raised for an invalid JSON document as exception_class. Cite the loads section.",
             ("exception_class",)),
        Case("python_path", "Docs · inspect Path.read_text parameters", "Python 3.13 documentation",
             "https://docs.python.org/3.13/library/index.html", "https://docs.python.org/3.13/library/pathlib.html",
             "In Python 3.13 docs, inspect pathlib.Path.read_text. Return the encoding, errors, and newline parameter defaults. Cite Path.read_text, not another version's docs.",
             ("encoding_default", "errors_default", "newline_default")),
        Case("wiki_ada", "Research · Ada Lovelace's dates", "Wikipedia",
             "https://en.wikipedia.org/wiki/Ada_Lovelace", "https://en.wikipedia.org/wiki/Ada_Lovelace",
             "Read Ada Lovelace's Wikipedia biography. Return her birth_date and death_date in YYYY-MM-DD form, with the biography URL as a citation.",
             ("birth_date", "death_date")),
        Case("wiki_grace", "Research · Grace Hopper's doctorate", "Wikipedia",
             "https://en.wikipedia.org/wiki/Grace_Hopper", "https://en.wikipedia.org/wiki/Grace_Hopper",
             "Read Grace Hopper's Wikipedia biography. Return her birth_date in YYYY-MM-DD form and the university that awarded her doctorate as doctoral_university. Cite the biography.",
             ("birth_date", "doctoral_university")),
        Case("wiki_python", "Research · Python's creator and first release", "Wikipedia",
             "https://en.wikipedia.org/wiki/Python_(programming_language)", "https://en.wikipedia.org/wiki/Python_(programming_language)",
             "Read the Wikipedia article for the Python programming language. Return creator and first_release_year. Support the answer with the article URL.",
             ("creator", "first_release_year")),
    ]
}


class SourceUnavailable(RuntimeError):
    pass


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ").replace("’", "'")).strip().casefold()


async def source_oracle(case: Case) -> dict:
    from bs4 import BeautifulSoup

    async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "AtenxionResearchBenchmark/1.0 (public read-only research)"}) as client:
        async def page(url):
            response = await client.get(url)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")

        try:
            soup = await page(case.source_url)
            text = soup.get_text(" ", strip=True)
            expected: dict[str, str]
            required_url = case.source_url
            if case.id.startswith("books_"):
                products = soup.select("article.product_pod")
                if not products:
                    raise SourceUnavailable("The catalog page no longer contains its expected product structure")
                if case.id == "books_details":
                    link = next((item.select_one("h3 a") for item in products if "It's Only the Himalayas" in item.get_text(" ", strip=True)), None)
                    if link is None:
                        raise SourceUnavailable("The named Travel product is no longer present")
                    required_url = urljoin(case.source_url, link["href"])
                    product = await page(required_url)
                    table = {row.th.get_text(strip=True): row.td.get_text(" ", strip=True) for row in product.select("table tr") if row.th and row.td}
                    expected = {"title": product.select_one(".product_main h1").get_text(strip=True), "upc": table["UPC"],
                                "price": table["Price (excl. tax)"].replace("Â", ""), "availability": table["Availability"]}
                else:
                    def price(item):
                        return float(re.search(r"[\d.]+", item.select_one(".price_color").get_text()).group())
                    cheapest = min(products, key=price)
                    link = cheapest.select_one("h3 a")
                    expected = {"title": link["title"], "price": cheapest.select_one(".price_color").get_text(strip=True).replace("Â", "")}
            elif case.id == "python_deque":
                if not soup.find(id="collections.deque") or "unbounded" not in text:
                    raise SourceUnavailable("The deque reference changed")
                expected = {"maxlen_default": "None", "unbounded": "yes"}
            elif case.id == "python_json":
                if not soup.find(id="json.loads") or "JSONDecodeError" not in text:
                    raise SourceUnavailable("The json.loads reference changed")
                expected = {"exception_class": "JSONDecodeError"}
            elif case.id == "python_path":
                section = soup.find(id="pathlib.Path.read_text")
                if not section or "newline" not in section.get_text(" ", strip=True):
                    raise SourceUnavailable("The Python 3.13 read_text signature changed")
                expected = {"encoding_default": "None", "errors_default": "None", "newline_default": "None"}
            elif case.id == "wiki_ada":
                if "1815-12-10" not in str(soup) or "1852-11-27" not in str(soup):
                    raise SourceUnavailable("The Ada biography dates could not be verified")
                expected = {"birth_date": "1815-12-10", "death_date": "1852-11-27"}
            elif case.id == "wiki_grace":
                if "1906-12-09" not in str(soup) or "Yale" not in text:
                    raise SourceUnavailable("The Grace Hopper reference changed")
                expected = {"birth_date": "1906-12-09", "doctoral_university": "Yale University"}
            else:
                if "Guido van Rossum" not in text or "1991" not in text:
                    raise SourceUnavailable("The Python history reference changed")
                expected = {"creator": "Guido van Rossum", "first_release_year": "1991"}
            return {"expected": expected, "required_url": required_url, "source_checked": True}
        except (httpx.HTTPError, AttributeError, KeyError, StopIteration, ValueError) as exc:
            raise SourceUnavailable(f"Public source preflight failed ({type(exc).__name__}); no model was graded on a missing source") from exc


def grade(case: Case, oracle: dict, fields: list[dict], citations: list[str], visited: list[str]) -> dict:
    actual = {item["name"]: str(item["value"]) for item in fields}
    correct = {}
    for key, expected in oracle["expected"].items():
        value = norm(actual.get(key, ""))
        target = norm(expected)
        if key == "exception_class":
            value = value.removeprefix("json.")
        correct[key] = value == target
    def same_page(a, b):
        return (urlparse(a).hostname, urlparse(a).path.rstrip("/")) == (urlparse(b).hostname, urlparse(b).path.rstrip("/"))
    source_visited = any(same_page(url, oracle["required_url"]) for url in visited)
    citation_correct = any(same_page(url, oracle["required_url"]) for url in citations)
    return {"success": bool(all(correct.values()) and source_visited and citation_correct),
            "field_accuracy": sum(correct.values()) / len(correct), "fields": correct,
            "source_visited": source_visited, "citation_correct": citation_correct,
            "expected": oracle["expected"], "actual": actual}
