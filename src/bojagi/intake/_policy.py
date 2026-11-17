"""Repository license -> may this be used for AI (training export)? A default, not legal advice: open licenses
without NC/ND clauses are allowed, everything else stays UNKNOWN until a person decides (ADR-003)."""

from bojagi.sources import AccessClass, AiUse, License, Source

ALLOWED = {
    "CC0-1.0",
    "CC-BY-4.0",
    "CC-BY-3.0",
    "CC-BY-SA-4.0",
    "CC-BY-SA-3.0",
    "ODBL-1.0",
    "PDDL-1.0",
    "MIT",
}

REPOSITORIES = {
    "zenodo": ("Zenodo", "https://zenodo.org"),
    "figshare": ("figshare", "https://figshare.com"),
    "web": ("Web URL", None),
}


def spdx(raw: str | None) -> str | None:
    """'cc-by-4.0', 'CC BY 4.0' and 'CC-BY 4.0' all name CC-BY-4.0."""
    return raw.strip().upper().replace(" ", "-") if raw and raw.strip() else None


def ai_use(license_id: str | None) -> AiUse:
    return AiUse.ALLOWED if license_id in ALLOWED else AiUse.UNKNOWN


def source_for(repository: str, license_spdx: str | None, license_url: str | None) -> Source:
    """A Source per record: the repository is the publisher, the record's own license is the terms."""
    title, homepage = REPOSITORIES.get(repository, (repository, None))
    lic = spdx(license_spdx)
    return Source(
        id=repository,
        title=title,
        homepage=homepage,
        access=AccessClass.PUBLIC,
        license=License(spdx=lic, url=license_url, ai_use=ai_use(lic)),
    )
