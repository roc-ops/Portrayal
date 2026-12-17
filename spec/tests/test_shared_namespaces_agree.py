"""The shared namespaces (`std/`, `common/`, `generic/`) are written down in
Python once (proposal_components.SHARED, which components_catalogue.py
imports) and twice more in the kit, which cannot import Python: the parts
check's `SHARED_NAMESPACES` and the rack export's manufacturer rule. A new
shared namespace added to one and not the others would let a proposal bring a
shared part, or credit one to a vendor; this holds them to one list."""
import re
from pathlib import Path

from portrayal import components_catalogue, proposal_components

ROOT = Path(__file__).resolve().parents[2]


def js_list(path, pattern):
    """The quoted strings of the one array literal `pattern` finds in `path`."""
    m = re.search(pattern, (ROOT / path).read_text())
    assert m, f"{path}: {pattern} not found; the copy moved, so point this test at it"
    return re.findall(r"'([^']+)'", m.group(1))


def test_the_kit_parts_check_names_the_same_shared_namespaces():
    got = js_list("kit/proposal-parts.js", r"export const SHARED_NAMESPACES = \[([^\]]*)\]")
    assert got == list(proposal_components.SHARED)


def test_the_rack_export_credits_no_vendor_for_the_same_shared_namespaces():
    got = js_list("kit/rack/export-data.js", r"if \(!comp \|\| \[([^\]]*)\]\.includes\(comp\.ns\)\)")
    assert sorted(got) == sorted(proposal_components.SHARED)


def test_the_catalogue_reads_the_python_list_rather_than_its_own():
    assert components_catalogue.SHARED is proposal_components.SHARED
