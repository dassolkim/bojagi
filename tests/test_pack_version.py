"""A pack's content and its version move together (the 9dcc346 class of bug: output changed, build id did not)."""

from bojagi.domains.bio import PACK

# version -> content digest. Changing units, null markers, targets, endpoints or functions? Bump the version in
# src/bojagi/domains/bio/_recipes.py and add a row here.
BIO_CONTENT = {
    "7": "d41e669e893a4dfb",
    "8": "5bbef8aada102344",
    "9": "6c5d69d8e73bf9b1",
}


def test_bio_pack_content_matches_its_version() -> None:
    got = PACK.content_digest()
    assert BIO_CONTENT.get(PACK.version) == got, (
        f"bio pack content is {got} but version {PACK.version} records {BIO_CONTENT.get(PACK.version)}: "
        "bump the pack version and record the new digest"
    )
