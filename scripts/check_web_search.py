"""
One real web search (Step 11b): search, read one page (a second one if the first can't be read), summarise.

    python scripts/check_web_search.py "Infosys"

Makes 3 to 5 Groq requests and stores nothing. Sends the company name and fixed words, the addresses the search found, and the
redacted text of the page. Prints field names, counts, addresses, the first lines of a page and the summary; never the key.
"""
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from backend.services import web_search


def describe(value, depth=0):
    """The shape only: field names and lengths."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {describe(v, depth + 1)}" for k, v in value.items()) + "}" if depth < 5 else "{...}"
    if isinstance(value, list):
        return f"[{len(value)} x {describe(value[0], depth + 1)}]" if value else "[]"
    return f"text({len(value)})" if isinstance(value, str) else type(value).__name__


def main(company):
    ask = web_search._ask

    def ask_and_describe(body, timeout):
        choice = ask(body, timeout)
        print("   [request]", body["model"], "| finish_reason =", choice.get("finish_reason"))
        for tool in choice["message"].get("executed_tools") or []:
            print("   tool", describe(tool))
            print("     name:", tool.get("name"), "| arguments:", str(tool.get("arguments"))[:300])
            print("     output starts:", repr(str(tool.get("output"))[:400]))
        return choice

    web_search._ask = ask_and_describe
    try:
        print("1. Search:", web_search.query_for(company))
        out = web_search.search(company)
        print(f"   {out['found']} found, {len(out['results'])} kept")
        for r in out["results"]:
            print("   -", r["title"], "|", r["url"], "" if r["certain"] else "(unclear)")
        tried = []
        for r in out["results"]:
            if len(tried) == 2 or not r["certain"] or urlsplit(r["url"]).hostname in tried:
                continue
            tried.append(urlsplit(r["url"]).hostname)
            print("\n2. Read:", r["url"])
            page = web_search.read(company, r["url"])
            print("   words read:", len(page.split()))
            if not page:
                print("   Couldn't read this page; open the link and paste the relevant part.")
                continue
            print("\n3. Summarise")
            result = web_search.summarise(company, page)
            if result is None:
                print("   No usable summary (refused by our checks).")
                continue
            for key, value in result.items():
                print(f"   {key}: {value}")
            break
    except (web_search.SearchUnavailable, web_search.SearchInvalid) as exc:
        sys.exit(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8", errors="replace")
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
