"""The device-request issue form takes a proposal from the Add a device page (#1998).

The page on portrayal.dev opens this form with a link, and GitHub fills a
form's fields from query parameters named by the fields' ids, and a dropdown by
the words of one of its options. So the ids and the option below are an
interface between two repositories: `site/add/request.js` in
roc-ops/portrayal-site holds the same list (`FORM_FIELDS`, `INTENT`), and its
`tests/add/request.test.mjs` pins them there. Change both together.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "device-request.yml"

# what the page fills, by field id
FILLED = ["device", "sources", "intent", "notes"]
INTENT = "I built a proposal on portrayal.dev and attach its zip"


def fields():
    return {f["id"]: f for f in yaml.safe_load(FORM.read_text())["body"] if "id" in f}


def test_the_form_has_every_field_the_add_a_device_page_fills():
    form = fields()
    assert [i for i in FILLED if i not in form] == []
    assert form["device"]["type"] == "input"
    # the page sends several lines of sources and of notes
    assert form["sources"]["type"] == "textarea" and form["notes"]["type"] == "textarea"


def test_the_form_can_say_that_a_proposal_from_the_page_is_attached():
    intent = fields()["intent"]
    assert intent["type"] == "dropdown"
    assert INTENT in intent["attributes"]["options"]
    # and the two answers it had are still there for a request made by hand
    assert {"I am modelling it, this issue claims it", "Requesting only"} <= set(intent["attributes"]["options"])


def test_the_form_says_what_the_zip_holds_and_that_no_vendor_document_is_attached():
    notes = " ".join(fields()["notes"]["attributes"]["description"].split())
    assert "portrayal.dev" in notes and "zip" in notes
    assert "no vendor document" in notes
    # an issue is public: the form says the chat is in the zip only when the sender chose to put it there
    assert "typed in the chat" in notes and "only when" in notes
    # a field the page does not fill must not be required, or the visitor is stopped at a form they cannot finish
    required = [i for i, f in fields().items() if (f.get("validations") or {}).get("required")]
    assert [i for i in required if i not in FILLED and i != "hardware"] == []
    assert "hardware" in required      # the one question only the visitor can answer
