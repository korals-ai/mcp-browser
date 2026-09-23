"""file_upload through the control a person would use.

Real sites hide the ``<input type=file>`` (it never gets a ref) behind a
button that opens the picker, so an input-only upload could not attach a file
on them at all. The driver clicks that button and answers the picker — and a
control that opens no picker must fail by name, never report "attached".
Checked against real Chromium on a hidden-input page; these pin the branches.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest

from src.browser_driver import PlaywrightDriver


class TimeoutError(Exception):  # the driver matches Playwright's class NAME, not its type
    pass


class _Chooser:
    def __init__(self) -> None:
        self.files: list[str] = []

    # `timeout` mirrors Playwright's signature; the fake never waits.
    async def set_files(self, paths: list[str], timeout: int) -> None:  # noqa: ASYNC109
        self.files = paths


class _Info:
    def __init__(self, chooser: _Chooser) -> None:
        self._chooser = chooser

    @property
    async def value(self) -> _Chooser:
        return self._chooser


class _Locator:
    def __init__(self, is_input: bool) -> None:
        self.is_input = is_input
        self.input_files: list[str] = []
        self.clicked = False

    async def evaluate(self, js: str) -> bool:
        return self.is_input

    async def set_input_files(self, paths: list[str], timeout: int) -> None:  # noqa: ASYNC109
        self.input_files = paths

    async def click(self, timeout: int) -> None:  # noqa: ASYNC109
        self.clicked = True


class _Page:
    def __init__(self, opens_picker: bool) -> None:
        self.opens_picker = opens_picker
        self.chooser = _Chooser()

    @asynccontextmanager
    async def expect_file_chooser(self, timeout: int) -> Any:  # noqa: ASYNC109
        yield _Info(self.chooser)
        if not self.opens_picker:
            raise TimeoutError("Timeout waiting for event 'filechooser'")


class _Tab:
    def __init__(self, page: _Page) -> None:
        self.page = page


def _driver(loc: _Locator, page: _Page, monkeypatch: pytest.MonkeyPatch) -> PlaywrightDriver:
    drv = object.__new__(PlaywrightDriver)
    tab = _Tab(page)
    monkeypatch.setattr(drv, "_active", lambda: tab)
    monkeypatch.setattr(drv, "_ref_locator", lambda _tab, _ref: loc)
    return drv


async def test_a_file_input_is_filled_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    loc, page = _Locator(is_input=True), _Page(opens_picker=False)
    await _driver(loc, page, monkeypatch).upload_files("e1", ["/w/a.pdf"])
    assert loc.input_files == ["/w/a.pdf"] and not loc.clicked


async def test_a_button_is_clicked_and_its_picker_answered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loc, page = _Locator(is_input=False), _Page(opens_picker=True)
    await _driver(loc, page, monkeypatch).upload_files("e2", ["/w/a.pdf"])
    assert loc.clicked and page.chooser.files == ["/w/a.pdf"]
    assert loc.input_files == []


async def test_a_control_that_opens_no_picker_fails_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loc, page = _Locator(is_input=False), _Page(opens_picker=False)
    with pytest.raises(ValueError, match="e3 is not a file input and clicking it opened no file"):
        await _driver(loc, page, monkeypatch).upload_files("e3", ["/w/a.pdf"])
    assert page.chooser.files == []
