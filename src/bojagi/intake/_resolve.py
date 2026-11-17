"""Identifier -> repository records. A DOI, a repository URL, an OpenAIRE id or a direct file URL becomes one or
more `RemoteRecord`s (a collection is many). Reads public repository APIs; never downloads data bytes."""

import html
import re
from collections.abc import Callable
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from bojagi._types import Frozen
from bojagi.sources import DatasetMeta

ZENODO = "https://zenodo.org/api"
FIGSHARE = "https://api.figshare.com/v2"
DATACITE = "https://api.datacite.org/dois"
OPENAIRE = "https://api.openaire.eu/graph/v1/researchProducts"
DOI_RA = "https://doi.org/ra"
TABULAR = (".csv", ".tsv", ".tab", ".txt", ".xlsx", ".xlsm", ".json")


class IntakeError(ValueError):
    """The identifier cannot be turned into downloadable records; the message says why and what would help."""


class NeedsCredentials(IntakeError):
    """The repository serves metadata or files only with a key or a login (DataON)."""


class RemoteFile(Frozen):
    name: str
    url: str
    size: int | None = None
    md5: str | None = None  # repository checksum, verified after download

    @property
    def tabular(self) -> bool:
        return self.name.lower().endswith(TABULAR)


class RemoteRecord(Frozen):
    repository: str  # "zenodo", "figshare", "web": becomes the Source id
    record_id: str
    meta: DatasetMeta
    license_spdx: str | None = None
    license_url: str | None = None
    open_access: bool = True
    files: tuple[RemoteFile, ...] = ()


def _text(s: str | None) -> str:
    """Repository descriptions are HTML; the catalog wants plain text."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _keywords(raw: list[str] | None) -> tuple[str, ...]:
    """Zenodo often stores 'a, b, c' as one keyword."""
    out: list[str] = []
    for k in raw or []:
        out += [p.strip() for p in k.split(",") if p.strip()]
    return tuple(dict.fromkeys(out))


def normalize_doi(s: str) -> str | None:
    s = unquote(s.strip())
    s = re.sub(r"^(doi:|https?://(dx\.)?doi\.org/)", "", s, flags=re.I)
    return s.lower() if re.match(r"^10\.\d{4,9}/\S+$", s) else None


class Resolver:
    """One instance per intake run; `client` is injectable so tests replay recorded responses."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def _json(self, url: str, **params: str | int) -> dict | list:
        r = self.client.get(url, params=params or None, follow_redirects=True)
        if r.status_code == 404:
            raise IntakeError(f"not found: {url}")
        r.raise_for_status()
        return r.json()

    def resolve(self, ref: str) -> list[RemoteRecord]:
        ref = ref.strip()
        if doi := normalize_doi(ref):
            return self.doi(doi)
        u = urlparse(ref)
        if u.scheme not in ("http", "https"):
            raise IntakeError(f"{ref!r} is not a DOI, a URL or a local path")
        host, path = u.netloc.lower(), u.path
        routes: list[tuple[str, Callable[[re.Match[str]], list[RemoteRecord]]]] = [
            (r"zenodo\.org/(?:records|record)/(\d+)", lambda m: [self.zenodo_record(m[1])]),
            (r"zenodo\.org/communities/([^/?#]+)", lambda m: self.zenodo_community(m[1])),
            (r"figshare\.com/.*collections/.*/(\d+)", lambda m: self.figshare_collection(m[1])),
            (
                r"figshare\.com/.*articles/.*?/(\d+)(?:/\d+)?/?$",
                lambda m: [self.figshare_article(m[1])],
            ),
        ]
        for pattern, route in routes:
            if m := re.search(pattern, host + path):
                return route(m)
        if "openaire.eu" in host:
            q = parse_qs(u.query)
            if pid := (q.get("pid") or q.get("doi") or [None])[0]:
                return self.resolve(pid)
            if oid := (q.get("id") or q.get("articleId") or [None])[0]:
                return self.openaire(oid)
            raise IntakeError(f"OpenAIRE URL without pid= or id=: {ref}")
        if "dataon.kisti.re.kr" in host:
            raise NeedsCredentials(
                "DataON serves files only after login and its OpenAPI needs a key; set one up before intake"
            )
        if path.lower().endswith(TABULAR):
            name = path.rsplit("/", 1)[-1]
            meta = DatasetMeta(title=name, identifiers=(f"url:{ref}",), landing_page=ref)
            return [
                RemoteRecord(
                    repository="web",
                    record_id=re.sub(r"[^A-Za-z0-9._-]+", "_", host + path).strip("_")[:80],
                    meta=meta,
                    files=(RemoteFile(name=name, url=ref),),
                )
            ]
        raise IntakeError(
            f"no resolver for {ref}; supported: DOI, Zenodo, figshare, OpenAIRE, file URLs"
        )

    def doi(self, doi: str) -> list[RemoteRecord]:
        if m := re.match(r"10\.5281/zenodo\.(\d+)$", doi):
            return [self.zenodo_record(m[1])]
        if m := re.match(r"10\.6084/m9\.figshare\.c\.(\d+)", doi):
            return self.figshare_collection(m[1])
        if m := re.match(r"10\.6084/m9\.figshare\.(\d+)", doi):
            return [self.figshare_article(m[1])]
        ra = self._json(f"{DOI_RA}/{doi}")
        agency = (ra[0] if isinstance(ra, list) and ra else {}).get("RA", "")
        if agency == "KISTI":
            raise NeedsCredentials(
                f"{doi} is registered by KISTI (DataON); DataON needs an API key or login to list and download files"
            )
        if agency != "DataCite":
            raise IntakeError(
                f"{doi} is registered by {agency or 'an unknown agency'}; only DataCite DOIs resolve"
            )
        attrs = self._json(f"{DATACITE}/{doi}")["data"]["attributes"]  # type: ignore[index]
        landing = attrs.get("url") or ""
        if landing and not landing.startswith(f"https://doi.org/{doi}"):
            try:
                return self.resolve(landing)
            except IntakeError:
                pass
        title = (attrs.get("titles") or [{}])[0].get("title")
        raise IntakeError(
            f"{doi} ({title or 'untitled'}) lands on {landing or 'no URL'}, a repository without a file API here; "
            "download the files and onboard the local path"
        )

    def zenodo_record(self, rid: str) -> RemoteRecord:
        z = self._json(f"{ZENODO}/records/{rid}")
        assert isinstance(z, dict)
        m = z.get("metadata", {})
        lic = (m.get("license") or {}).get("id")
        doi = z.get("doi") or m.get("doi")
        return RemoteRecord(
            repository="zenodo",
            record_id=str(z.get("id", rid)),
            meta=DatasetMeta(
                title=m.get("title") or z.get("title"),
                description=_text(m.get("description")),
                keywords=_keywords(m.get("keywords")),
                identifiers=tuple(x for x in (f"doi:{doi}" if doi else None, f"zenodo:{rid}") if x),
                landing_page=(z.get("links") or {}).get("self_html")
                or f"https://zenodo.org/records/{rid}",
            ),
            license_spdx=lic,
            open_access=m.get("access_right", "open") == "open",
            files=tuple(
                RemoteFile(
                    name=f["key"],
                    url=f["links"]["self"],
                    size=f.get("size"),
                    md5=(f.get("checksum") or "").removeprefix("md5:") or None,
                )
                for f in z.get("files", [])
            ),
        )

    def zenodo_community(self, slug: str, page_size: int = 100) -> list[RemoteRecord]:
        out: list[RemoteRecord] = []
        page = 1
        while True:
            res = self._json(f"{ZENODO}/records", communities=slug, size=page_size, page=page)
            assert isinstance(res, dict)
            hits = res.get("hits", {}).get("hits", [])
            out += [self.zenodo_record(str(h["id"])) for h in hits]
            if len(hits) < page_size:
                return out
            page += 1

    def figshare_article(self, aid: str) -> RemoteRecord:
        a = self._json(f"{FIGSHARE}/articles/{aid}")
        assert isinstance(a, dict)
        lic = a.get("license") or {}
        doi = a.get("doi")
        return RemoteRecord(
            repository="figshare",
            record_id=str(a.get("id", aid)),
            meta=DatasetMeta(
                title=a.get("title"),
                description=_text(a.get("description")),
                keywords=tuple(a.get("tags") or ()),
                identifiers=tuple(
                    x for x in (f"doi:{doi.lower()}" if doi else None, f"figshare:{aid}") if x
                ),
                landing_page=a.get("url_public_html"),
            ),
            license_spdx=(lic.get("name") or "").replace(" ", "-") or None,
            license_url=lic.get("url"),
            open_access=not a.get("is_embargoed", False) and not a.get("is_confidential", False),
            files=tuple(
                RemoteFile(
                    name=f["name"],
                    url=f["download_url"],
                    size=f.get("size"),
                    md5=f.get("computed_md5") or f.get("supplied_md5") or None,
                )
                for f in a.get("files", [])
            ),
        )

    def figshare_collection(self, cid: str, page_size: int = 100) -> list[RemoteRecord]:
        out: list[RemoteRecord] = []
        page = 1
        while True:
            arts = self._json(
                f"{FIGSHARE}/collections/{cid}/articles", page=page, page_size=page_size
            )
            assert isinstance(arts, list)
            out += [self.figshare_article(str(a["id"])) for a in arts]
            if len(arts) < page_size:
                return out
            page += 1

    def openaire(self, oid: str) -> list[RemoteRecord]:
        r = self._json(f"{OPENAIRE}/{oid}")
        assert isinstance(r, dict)
        dois = [p["value"] for p in r.get("pids", []) if p.get("scheme") == "doi"]
        if not dois:
            raise IntakeError(f"OpenAIRE record {oid} has no DOI to follow to a repository")
        return self.doi(dois[0].lower())
