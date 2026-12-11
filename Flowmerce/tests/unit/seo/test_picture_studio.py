"""The picture studio (services/picture_studio.py): one picture at a time, made again or changed by a person's words."""
from __future__ import annotations

import pytest

from flowmerce.modules.seo.services import picture_studio


def test_change_prompt_edits_the_first_picture_and_keeps_products_exact():
    p = picture_studio._change_prompt("A buffet at dusk.", "Warmer light, fewer candles", [{"title": "Navy Blue Stripe Table Runner", "url": "x"}],
                                      {"ratio": "4:3"})
    assert p.startswith("Edit the FIRST attached picture")
    assert "Warmer light, fewer candles" in p and "Navy Blue Stripe Table Runner" in p and "look exactly like" in p
    assert "A buffet at dusk." not in p and "aspect ratio 4:3" in p      # the old description is not sent again (2026-12-05)
    assert "never a plain or invented fabric" in p


def test_section_text_reads_only_its_own_section():
    body = "<h2>One</h2><p>First part.</p><h2>Two &amp; more</h2><p>Second <b>part</b>.</p><h2>Three</h2><p>No.</p>"
    assert picture_studio._section_text(body, "One") == "First part."
    assert picture_studio._section_text(body, "two &amp; more") == "Second part ."
    assert picture_studio._section_text(body, "Missing") == ""


def test_a_product_outside_the_store_is_refused(monkeypatch):
    from flowmerce.modules.seo.util import HttpError
    monkeypatch.setattr(picture_studio, "get", lambda *a, **k: None)
    with pytest.raises(HttpError) as e:
        picture_studio.chosen_products("cpc", ["A runner we do not sell"])
    assert e.value.status == 400 and "not a product of this store" in e.value.message


@pytest.mark.parametrize("body", [{"slot": "", "mode": "remake"}, {"slot": "text:", "mode": "remake"}, {"slot": "featured", "mode": "x"},
                                  {"slot": "featured", "mode": "change", "instruction": "", "baseUrl": "https://a/b.jpg"},
                                  {"slot": "featured", "mode": "change", "instruction": "brighter", "baseUrl": ""}])
def test_bad_requests_are_refused_before_anything_is_spent(monkeypatch, body):
    from flowmerce.modules.seo.util import HttpError
    monkeypatch.setattr(picture_studio, "get", lambda *a, **k: {"id": 1, "brand_id": "ridhi"})
    with pytest.raises(HttpError) as e:
        picture_studio.make({"id": "u"}, 1, body)
    assert e.value.status == 400
