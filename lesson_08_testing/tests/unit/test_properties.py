"""
PROPERTY-BASED tests with Hypothesis.

Normal test:   "for THIS input, expect THAT output"     (you pick 3-4 examples)
Property test: "for ANY input like this, this rule always holds"
               Hypothesis generates hundreds of inputs - including weird ones
               you'd never think of (empty strings, unicode, "-", "--", ...)
               and, if a test fails, SHRINKS it to the simplest failing input.
"""
import re

import pytest
from fastapi import HTTPException
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter, ValidationError

from app.api.deps import PaginationParams, SortParams
from app.core.config import Settings
from app.schemas.item import CurrencyCode

ALLOWED = {"id", "name", "price", "created_at"}
sorter = SortParams(allowed=ALLOWED)
currency = TypeAdapter(CurrencyCode)
SETTINGS = Settings(default_page_size=10, max_page_size=100, _env_file=None)


# ---------------- SortParams ----------------
@given(field=st.sampled_from(sorted(ALLOWED)), descending=st.booleans())
def test_sort_accepts_every_allowed_field(field, descending):
    value = f"-{field}" if descending else field
    assert sorter(value) == (field, descending)


@given(value=st.text())
def test_sort_never_crashes_and_never_allows_unknown_fields(value):
    """Whatever a client sends: either a whitelisted field, or a clean 422. Never a 500."""
    try:
        field, _ = sorter(value)
    except HTTPException as e:
        assert e.status_code == 422
    else:
        assert field in ALLOWED


# ---------------- CurrencyCode ----------------
@given(code=st.from_regex(r"[A-Za-z]{3}", fullmatch=True))
def test_any_three_ascii_letters_are_a_valid_code_and_upper_cased(code):
    assert currency.validate_python(code) == code.upper()


@given(value=st.text().filter(lambda s: not re.fullmatch(r"[A-Za-z]{3}", s)))
def test_everything_else_is_rejected(value):
    with pytest.raises(ValidationError):
        currency.validate_python(value)


# ---------------- PaginationParams ----------------
@given(limit=st.integers(min_value=1, max_value=10_000), skip=st.integers(min_value=0, max_value=10**9))
def test_page_size_never_exceeds_the_maximum(limit, skip):
    try:
        page = PaginationParams(settings=SETTINGS, skip=skip, limit=limit)
    except HTTPException as e:
        assert limit > SETTINGS.max_page_size and e.status_code == 422
    else:
        assert 1 <= page.limit <= SETTINGS.max_page_size
        assert page.skip == skip
