"""Title screen with run entry points, lifetime stats, garden index, and settings."""

import pygame

from . import gfx
from .formatting import fmt
from .gfx import Button
from .scene import Scene
from .settings import ACCENT, BG, CANVAS_H, CANVAS_W, DIM, GOOD, TEXT
from .state import daily_date_str, daily_seed_for
from .tutorial import PREMISE


class TitleScene(Scene):
    def on_enter(self):
        self.profile = self.app.profile
        self.has_run = bool(self.app.saves.load_run())
        self.continue_btn = Button(110, 78, 100, 16, "CONTINUE", self.app.continue_run, color=(70, 130, 70))
        self.continue_btn.enabled = self.has_run
        self.new_btn = Button(110, 97, 100, 16, "NEW RUN", self.new_run_clicked)
        self.daily_btn = Button(110, 116, 100, 16, "DAILY GARDEN", self.daily_clicked, color=(56, 108, 128))
        self.shelf_btn = Button(
            110, 135, 100, 16, "HEIRLOOM SHELF", lambda: self.app.goto("shelf"), color=(96, 70, 140),
        )
        self.quit_btn = Button(110, 154, 100, 16, "QUIT", self.quit_clicked, color=(150, 70, 60))
        self.book_btn = Button(
            12, 126, 48, 42, "INDEX", lambda: self.app.goto("index"),
            color=(112, 72, 48), icon="book", icon_scale=2,
        )
        self.records_btn = Button(
            260, 126, 48, 42, "RECORDS", lambda: self.app.goto("records"),
            color=(56, 108, 128),
        )
        self.cog_btn = Button(
            295, 7, 19, 19, "", self.app.open_settings,
            icon="cog", chromeless=True, hover_subs=gfx.COG_HOVER_SUBS,
        )
        self.guide_btn = Button(12, 7, 48, 19, "GUIDE", self.app.open_guide, color=(70, 130, 70))
        self.buttons = [
            self.continue_btn, self.new_btn, self.daily_btn, self.shelf_btn, self.quit_btn,
            self.book_btn, self.records_btn, self.cog_btn, self.guide_btn,
        ]

    def draw(self, surf):
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        gfx.draw_text(surf, "BLOOM & BILLS", 160, 29, ACCENT, scale=2, align="center")
        # The whole pitch on the title screen, so a new player knows what the
        # garden is for before Moss starts explaining how to water it.
        gfx.draw_text(surf, gfx.fit_text(PREMISE, CANVAS_W - 20), 160, 46, DIM, align="center")
        gfx.draw_text(surf, "HEIRLOOMS: %d" % self.profile["heirlooms"], 160, 56, ACCENT, align="center")
        gfx.draw_text(
            surf,
            "BEST ROUND: %d   RUNS: %d" % (self.profile["best_round"], self.profile["runs"]),
            160, 66, DIM, align="center",
        )
        self.draw_buttons(surf)
        if self.book_btn.hover(self.mouse):
            gfx.tooltip(surf, [
                ("GARDEN INDEX", ACCENT),
                ("PLANTS & UPGRADES", TEXT),
                ("RELICS + HEIRLOOMS", DIM),
            ], self.mouse, 120)
        elif self.records_btn.hover(self.mouse):
            gfx.tooltip(surf, [
                ("DAILY RECORDS", ACCENT),
                ("YOUR LOCAL SCOREBOARD", TEXT),
                ("MEMORIAL GARDEN: LIFETIME HARVESTS", DIM),
            ], self.mouse, 124)
        elif self.daily_btn.hover(self.mouse):
            today = daily_date_str()
            rec = self.profile.get("daily", {}).get(today)
            lines = [
                ("DAILY GARDEN (%s UTC)" % today, ACCENT),
                ("SHARED SEED #%d - NO PERKS." % daily_seed_for(today), TEXT),
            ]
            if rec:
                status = "DEED WON!" if rec.get("won") else "BEST R%d" % rec.get("best_round", 0)
                lines.append(("%s ($%s)" % (status, fmt(rec.get("best_earned", 0))), GOOD))
            else:
                lines.append(("NOT PLAYED TODAY YET.", DIM))
            lines.append(("LOCAL RECORD ONLY (RUN.JSON IS PLAIN JSON).", DIM))
            gfx.tooltip(surf, lines, self.mouse, 132)
        elif self.new_btn.hover(self.mouse):
            gfx.tooltip(surf, [
                ("NEW GARDEN RUN", ACCENT),
                ("ENTER A CUSTOM SEED OR LEAVE BLANK FOR RANDOM.", TEXT),
            ], self.mouse, 124)
        elif self.cog_btn.hover(self.mouse):
            gfx.tooltip(surf, [("SETTINGS", ACCENT)], (self.cog_btn.x - 46, self.cog_btn.y + 13), 44)

    def on_key(self, key):
        if key in (pygame.K_SPACE, pygame.K_RETURN):
            if self.continue_btn.enabled:
                self.app.continue_run()
            else:
                self.app.new_run()

    def new_run_clicked(self):
        if self.has_run:
            self.app.ask_confirm(
                "START A NEW RUN?",
                "YOUR SAVED RUN WILL BE OVERWRITTEN.",
                self.app.open_seed_prompt,
                confirm_label="CHOOSE SEED",
                danger=True,
            )
        else:
            self.app.open_seed_prompt()

    def daily_clicked(self):
        if self.has_run:
            self.app.ask_confirm(
                "START DAILY GARDEN?",
                "YOUR SAVED RUN WILL BE OVERWRITTEN.",
                self.app.start_daily_run,
                confirm_label="PLAY DAILY",
                danger=True,
            )
        else:
            self.app.start_daily_run()

    def quit_clicked(self):
        self.app.ask_confirm(
            "QUIT GAME?",
            "EXIT BLOOM & BILLS?",
            self.app.quit,
            confirm_label="QUIT",
            danger=True,
        )
