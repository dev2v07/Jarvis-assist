"""Rendered regression test: a reply being generated must look like a final one.

The "glass frame" bug: while Jarvis was typing, the incoming bubble was dimmed
to 70% opacity and the typing indicator added its own 10px/14px padding, so
the textured bubble showed up as a translucent oversized frame that snapped
solid when the answer completed.  This test renders chat.html in headless
Chromium and compares computed styles of a processing bubble and a sent one.
"""

from __future__ import annotations

import unittest
from pathlib import Path

CHAT_HTML = Path(__file__).resolve().parents[1] / "assets" / "CHAT" / "chat.html"

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional dev dependency
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class ProcessingBubbleRenderTest(unittest.TestCase):
    def test_processing_bubble_matches_final_bubble(self):
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch()
            except Exception as error:  # pragma: no cover - no browser binary
                self.skipTest(f"chromium unavailable: {type(error).__name__}")
            try:
                page = browser.new_page(viewport={"width": 700, "height": 400})
                page.goto(CHAT_HTML.as_uri())
                page.wait_for_function("typeof window.loadMessages === 'function'")
                styles = page.evaluate(
                    """() => {
                        loadMessages([
                          {id:'done', role:'assistant', content:'Готово.', status:'sent',
                           created_at:'2026-11-24T12:00:01'},
                          {id:'wip', role:'assistant', content:'[Processing...]', status:'processing',
                           created_at:'2026-11-24T12:00:02'},
                          {id:'stream', role:'assistant', content:'[Processing...]', status:'processing',
                           created_at:'2026-11-24T12:00:03'},
                        ]);
                        // Same payload the Qt controller sends for stream deltas.
                        updateMessage({id:'stream', role:'assistant', content:'Правильно, сэр',
                                       status:'processing', attachments:[], reactions:[]});
                        const pick = (id) => document.querySelector(`.message[data-id="${id}"] .message-content`);
                        const indicator = document.querySelector('.message[data-id="wip"] .typing-indicator');
                        const done = getComputedStyle(pick('done'));
                        const wip = getComputedStyle(pick('wip'));
                        const ind = getComputedStyle(indicator);
                        const stream = pick('stream');
                        const before = (el) => getComputedStyle(el, '::before').backgroundImage;
                        return {
                          streamClass: stream.parentElement.className,
                          doneBefore: before(pick('done')), streamBefore: before(stream),
                          streamOpacity: getComputedStyle(stream).opacity,
                          doneOpacity: done.opacity, wipOpacity: wip.opacity,
                          donePadding: done.padding, wipPadding: wip.padding,
                          indicatorPadding: ind.paddingTop + ' ' + ind.paddingLeft,
                        };
                    }"""
                )
            finally:
                browser.close()
        self.assertEqual(styles["wipOpacity"], styles["doneOpacity"])
        self.assertEqual(styles["wipPadding"], styles["donePadding"])
        self.assertEqual(styles["indicatorPadding"], "0px 0px")
        # The streamed bubble must not switch to the textured "agent" style.
        self.assertNotIn("agent", styles["streamClass"])
        self.assertEqual(styles["streamBefore"], styles["doneBefore"])
        self.assertEqual(styles["streamOpacity"], styles["doneOpacity"])


if __name__ == "__main__":
    unittest.main()
