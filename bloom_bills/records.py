"""Profile-only daily records and the lifetime memorial garden."""

import pygame

from . import data, gfx
from .formatting import fmt
from .gfx import Button
from .index import plant_art_meta
from .scene import Scene
from .settings import ACCENT, BG, CANVAS_H, CANVAS_W, DIM, GOOD, PANEL_DARK, TEXT

DAILY_PER_PAGE = 5
MEMORIAL_PER_PAGE = 12


class RecordsScene(Scene):
    """Read-only payoff screens backed by the profile's existing ledgers."""

    def on_enter(self):
        self.tab = "records"
        self.page = 0
        self._daily_cache = None
        self._memorial_cache = None
        self.records_tab = Button(18, 22, 76, 14, "DAILY RECORDS", lambda: self.set_tab("records"))
        self.garden_tab = Button(98, 22, 100, 14, "MEMORIAL GARDEN", lambda: self.set_tab("garden"))
        self.back_btn = Button(257, 157, 50, 16, "BACK", lambda: self.app.goto("title"), color=(130, 70, 70))
        self.page_prev = Button(227, 157, 14, 16, "<", self.page_left, color=(96, 70, 140))
        self.page_next = Button(242, 157, 14, 16, ">", self.page_right, color=(96, 70, 140))
        self.buttons = [self.records_tab, self.garden_tab, self.page_prev, self.page_next, self.back_btn]
        self.sync()

    def set_tab(self, tab):
        if tab not in ("records", "garden"):
            return
        self.tab = tab
        self.page = 0
        self.sync()

    def daily_entries(self):
        """Sorted profile snapshot, cached for the lifetime of this read-only screen."""
        if self._daily_cache is not None:
            return self._daily_cache
        daily = self.app.profile.get("daily", {})
        if not isinstance(daily, dict):
            self._daily_cache = []
            return self._daily_cache
        entries = []
        for day, raw in daily.items():
            if not isinstance(day, str) or not isinstance(raw, dict):
                continue
            entries.append((day, raw))
        # The daily board ranks by depth first, then earned cash, then date.
        self._daily_cache = sorted(
            entries,
            key=lambda item: (
                max(0, _int(item[1].get("best_round", 0))),
                max(0, _int(item[1].get("best_earned", 0))),
                item[0],
            ),
            reverse=True,
        )
        return self._daily_cache

    def memorial_entries(self):
        """Lifetime harvested species snapshot, cached until leaving this screen."""
        if self._memorial_cache is not None:
            return self._memorial_cache
        harvested = self.app.profile.get("harvested", {})
        if not isinstance(harvested, dict):
            self._memorial_cache = []
            return self._memorial_cache
        ids = [
            sid for sid, value in harvested.items()
            if _int(value) > 0 and sid in data.PLANTS
        ]
        self._memorial_cache = sorted(ids, key=lambda sid: (
            data.rarity_rank(data.PLANTS[sid].get("rarity", "")),
            data.PLANTS[sid].get("name", sid).lower(), sid,
        ))
        return self._memorial_cache

    def _entries(self):
        return self.daily_entries() if self.tab == "records" else self.memorial_entries()

    def sync(self):
        entries = self._entries()
        per_page = DAILY_PER_PAGE if self.tab == "records" else MEMORIAL_PER_PAGE
        self.pages = max(1, (len(entries) + per_page - 1) // per_page)
        self.page = max(0, min(self.page, self.pages - 1))
        self.page_prev.enabled = self.page > 0
        self.page_next.enabled = self.page < self.pages - 1
        self.records_tab.active = self.tab == "records"
        self.garden_tab.active = self.tab == "garden"

    def page_left(self):
        self.page = max(0, self.page - 1)
        self.sync()

    def page_right(self):
        self.page = min(self.pages - 1, self.page + 1)
        self.sync()

    def on_key(self, key):
        if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.app.goto("title")
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.page_left()
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.page_right()
        elif key == pygame.K_TAB:
            self.set_tab("garden" if self.tab == "records" else "records")

    def on_wheel(self, dy):
        self.page_right() if dy < 0 else self.page_left()
        return True

    def draw(self, surf):
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        title = "DAILY RECORDS" if self.tab == "records" else "MEMORIAL GARDEN"
        gfx.draw_text(surf, title, 160, 6, ACCENT, scale=2, align="center")
        self.records_tab.draw(surf, self.mouse)
        self.garden_tab.draw(surf, self.mouse)
        if self.tab == "records":
            self.draw_records(surf)
        else:
            self.draw_garden(surf)
        gfx.draw_text(surf, "%d / %d" % (self.page + 1, self.pages), 217, 162, DIM, align="right")
        self.page_prev.draw(surf, self.mouse)
        self.page_next.draw(surf, self.mouse)
        self.back_btn.draw(surf, self.mouse)

    def draw_records(self, surf):
        profile = self.app.profile
        gfx.panel(surf, 5, 41, 310, 105, fill=(38, 33, 58))
        gfx.draw_text(surf, "BEST ROUND: %d" % max(0, _int(profile.get("best_round", 0))), 12, 47, ACCENT)
        gfx.draw_text(surf, "RUNS: %d" % max(0, _int(profile.get("runs", 0))), 115, 47, TEXT)
        gfx.draw_text(surf, "WINS: %d" % max(0, _int(profile.get("wins", 0))), 205, 47, GOOD)
        gfx.draw_text(surf, "DAILY SCOREBOARD - ROUNDS, THEN CASH", 12, 57, DIM)
        entries = self.daily_entries()
        start = self.page * DAILY_PER_PAGE
        shown = entries[start:start + DAILY_PER_PAGE]
        if not shown:
            gfx.draw_text(surf, "NO COMPLETED DAILY GARDENS YET.", 160, 94, DIM, align="center")
            gfx.draw_text(surf, "FINISH A DAILY RUN TO POST A LOCAL RECORD.", 160, 104, DIM, align="center")
            return
        for row, (day, result) in enumerate(shown):
            y = 67 + row * 15
            if row % 2 == 0:
                gfx.rect(surf, (32, 27, 50), 10, y - 1, 300, 14)
            round_no = max(0, _int(result.get("best_round", 0)))
            earned = max(0, _int(result.get("best_earned", 0)))
            attempts = max(0, _int(result.get("attempts", 0)))
            won = bool(result.get("won", False))
            gfx.draw_text(surf, "#%d" % (start + row + 1), 14, y + 2, ACCENT)
            gfx.draw_text(surf, day, 31, y + 2, TEXT)
            gfx.draw_text(surf, "R%d" % round_no, 119, y + 2, GOOD if won else TEXT)
            gfx.draw_text(surf, "$%s" % fmt(earned), 153, y + 2, ACCENT)
            gfx.draw_text(surf, "WON" if won else "", 222, y + 2, GOOD)
            gfx.draw_text(surf, "%d RUN%s" % (attempts, "" if attempts == 1 else "S"), 303, y + 2, DIM, align="right")
        gfx.draw_text(surf, "LOCAL PROFILE ONLY", 12, 148, DIM)

    def draw_garden(self, surf):
        entries = self.memorial_entries()
        gfx.panel(surf, 5, 41, 310, 105, fill=(38, 33, 58))
        gfx.draw_text(surf, "HARVESTED SPECIES: %d" % len(entries), 12, 46, ACCENT)
        gfx.draw_text(surf, "A LIFETIME GARDEN, GROWN ONE HARVEST AT A TIME.", 12, 54, DIM)
        shown = entries[self.page * MEMORIAL_PER_PAGE:(self.page + 1) * MEMORIAL_PER_PAGE]
        if not shown:
            gfx.draw_text(surf, "THE GARDEN IS WAITING FOR ITS FIRST HARVEST.", 160, 99, DIM, align="center")
            return
        for i, sid in enumerate(shown):
            col, row = i % 6, i // 6
            x, y = 9 + col * 50, 65 + row * 38
            sp = data.PLANTS[sid]
            count = max(0, _int(self.app.profile.get("harvested", {}).get(sid, 0)))
            gfx.rect(surf, (48, 42, 68), x, y, 48, 34)
            gfx.rect(surf, data.RARITY_COLORS.get(sp.get("rarity", "common"), DIM), x, y, 48, 1)
            art, subs = plant_art_meta(sid)
            gfx.draw_sprite(surf, art, x + 12, y + 2, 2, subs)
            gfx.draw_text(surf, "x%s" % fmt(count), x + 24, y + 27, GOOD, align="center")
            if gfx.inside(self.mouse, (x, y, 48, 34)):
                gfx.tooltip(surf, [
                    (sp.get("name", sid).upper(), data.RARITY_COLORS.get(sp.get("rarity", "common"), DIM)),
                    ("LIFETIME HARVESTS: %s" % fmt(count), GOOD),
                    ("RECORDED IN YOUR PROFILE.", DIM),
                ], self.mouse, 120)


def _int(value):
    if isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
