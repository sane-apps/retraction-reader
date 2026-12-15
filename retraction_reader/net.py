"""Small HTTP helper with an on-disk cache, so repeat runs (and tests) need no network."""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "retraction-reader/0.1 (open-source citation checker)"


class Fetcher:
    """GETs public metadata (Europe PMC, Crossref) and caches every response on disk.

    offline=True never touches the network: a cache miss raises CacheMiss.
    """

    def __init__(self, cache_dir: str | Path, offline: bool = False, timeout: int = 60):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.timeout = timeout
        self.network_calls = 0

    def _path(self, url: str) -> Path:
        h = hashlib.sha256(url.encode()).hexdigest()[:24]
        return self.cache_dir / f"{h}.json"

    def get_text(self, url: str) -> str | None:
        """Return the body, or None for a 404 (cached too, so misses are cheap)."""
        p = self._path(url)
        if p.exists():
            rec = json.loads(p.read_text())
            return rec["body"]
        if self.offline:
            raise CacheMiss(url)
        body = None
        last = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                self.network_calls += 1
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    body = r.read().decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    body = None
                    break
                last = e
            except Exception as e:  # timeouts, resets
                last = e
            time.sleep(3 * (attempt + 1))
        else:
            raise RuntimeError(f"GET failed after 5 tries: {url}: {last}")
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"url": url, "body": body}))
        os.replace(tmp, p)
        return body

    def get_json(self, url: str):
        body = self.get_text(url)
        return json.loads(body) if body else None


class CacheMiss(RuntimeError):
    pass


def q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


def pmc_fulltext(f: "Fetcher", pmcid: str) -> str | None:
    """Open-access JATS XML for a PMCID: Europe PMC first, NCBI E-utilities as fallback."""
    try:
        xml = f.get_text(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML")
        if xml:
            return xml
    except RuntimeError:
        if f.offline:
            raise
    num = pmcid.upper().replace("PMC", "")
    xml = f.get_text(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={num}&rettype=xml")
    return xml if xml and "<body" in xml else None
