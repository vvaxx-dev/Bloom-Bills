"""End-of-run summary screen and the permanent Heirloom Shelf upgrade shop."""

import math

import pygame

from . import data, gfx
from .formatting import fmt
from .gfx import Button
from .scene import Scene
from .settings import ACCENT, BG, CANVAS_H, CANVAS_W, DIM, GOOD, PANEL_DARK, TEXT
from .state import format_seed_badge


class GameOverScene(Scene):
    def on_enter(self):
        self.shelf_btn = Button(100, 112, 120, 13, "HEIRLOOM SHELF", lambda: self.app.goto("shelf"), color=(96, 70, 140))
        self.records_btn = Button(100, 126, 120, 13, "DAILY RECORDS / GARDEN", lambda: self.app.goto("records"), color=(56, 108, 128))
        self.new_btn = Button(100, 140, 120, 13, "NEW RUN", self.new_run_clicked, color=(70, 130, 70))
        self.title_btn = Button(100, 154, 120, 13, "BACK TO TITLE", lambda: self.app.goto("title"), color=(130, 70, 70))
        self.buttons = [self.shelf_btn, self.records_btn, self.new_btn, self.title_btn]

    def new_run_clicked(self):
        if hasattr(self.app, "open_seed_prompt"):
            self.app.open_seed_prompt()
        else:
            self.app.new_run()

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            self.app.goto("title")
        elif key in (pygame.K_SPACE, pygame.K_RETURN):
            self.app.new_run()

    def draw(self, surf):
        gfx.rect(surf, (30, 22, 36), 0, 0, CANVAS_W, CANVAS_H)
        result = self.app.last_result or {}
        won = bool(result.get("won"))
        cause = result.get("cause", "")
        endless_loss = won and bool(result.get("endless")) and not bool(result.get("retired"))
        clean_win = won and cause != "snail" and not endless_loss
        if cause == "snail":
            headline = "THE ETERNAL SNAIL CAUGHT YOU"
        elif clean_win:
            headline = "THE FARM IS YOURS"
        else:
            headline = "THE BILL COLLECTOR CAME"
        gfx.draw_text(surf, headline, 160, 14, GOOD if clean_win else ACCENT, scale=2, align="center")
        gfx.draw_text(
            surf,
            "ROUNDS: %s   BILLS PAID: %s" % (result.get("round", 0), result.get("quotas_paid", 0)),
            160, 38, TEXT, align="center",
        )
        seed_info = format_seed_badge(
            seed=result.get("seed"),
            seed_label=result.get("seed_label"),
            daily_date=result.get("daily_date"),
            include_numeric=bool(result.get("daily_date")),
        )
        earned_line = "EARNED: $%s" % fmt(result.get("total_earned", 0))
        if seed_info:
            earned_line += "   " + seed_info
        gfx.draw_text(surf, gfx.fit_text(earned_line, CANVAS_W - 16), 160, 49, TEXT, align="center")
        if clean_win:
            gfx.draw_text(surf, "EVERY BILL PAID. THE BILL COLLECTOR GIVES UP.", 160, 64, GOOD, align="center")
        elif result.get("new_best"):
            note = "NEW BEST ROUND! (DEED ALREADY WON)" if won else "NEW BEST ROUND!"
            gfx.draw_text(surf, note, 160, 64, ACCENT, align="center")
        elif won:
            gfx.draw_text(surf, "ENDLESS ENDED - DEED ALREADY WON.", 160, 64, ACCENT, align="center")
        else:
            gfx.draw_text(surf, "BEST ROUND: %d" % self.app.profile["best_round"], 160, 64, DIM, align="center")
        # Moss closes the ledger in one line, kept short so it cannot compete
        # with the headline above it.
        if cause == "snail":
            epitaph = "MOSS: I TOLD YOU TO KEEP STILL AROUND THAT SNAIL."
        elif clean_win:
            epitaph = "MOSS: NOW GO AND DO THE ROWS PROPERLY."
        elif endless_loss:
            epitaph = "MOSS: YOU ALREADY OWNED THE PLACE. GOOD PUSH."
        else:
            epitaph = "MOSS: SHE'D HAVE CROPPED THE OTHER PLOTS AND PAID IT ANYWAY."
        gfx.draw_text(surf, gfx.fit_text(epitaph, CANVAS_W - 16), 160, 71, DIM, align="center")

        gfx.rect(surf, PANEL_DARK, 50, 78, 220, 1)
        gfx.draw_text(surf, "HEIRLOOMS EARNED THIS RUN", 160, 82, DIM, align="center")
        gain_txt = "+%d" % result.get("heirlooms", 0)
        gain_w = gfx.text_width(gain_txt, scale=2)
        badge_x = 160 - (gain_w + 13) // 2
        gfx.draw_sprite(surf, "heirloom_crest", badge_x, 91, 1)
        gfx.draw_text(surf, gain_txt, badge_x + 13, 91, ACCENT, scale=2)
        gfx.draw_text(surf, "BANKED: %d" % self.app.profile["heirlooms"], 160, 105, GOOD, align="center")
        self.draw_buttons(surf)


class ShelfScene(Scene):
    """Meta-progression shop spending banked heirlooms on permanent run perks."""

    ROW_Y = 27
    ROW_H = 23
    ROWS_PER_PAGE = 5

    def on_enter(self):
        self.msg = ""
        self.t = 0.0
        self.page = 0
        self.pages = max(1, math.ceil(len(data.PERK_ORDER) / self.ROWS_PER_PAGE))
        self.buy_buttons = []
        for i, key in enumerate(data.PERK_ORDER):
            b = Button(
                214, self.ROW_Y + (i % self.ROWS_PER_PAGE) * self.ROW_H + 1, 100, 20, "",
                lambda k=key: self.buy(k), color=(70, 130, 70),
            )
            b.key = key
            self.buy_buttons.append(b)
        self.page_prev = Button(244, 144, 18, 11, "<", lambda: self.set_page(self.page - 1),
                                color=(96, 70, 140))
        self.page_next = Button(298, 144, 18, 11, ">", lambda: self.set_page(self.page + 1),
                                color=(96, 70, 140))
        self.back_btn = Button(126, 156, 68, 18, "BACK", lambda: self.app.goto("title"), color=(70, 130, 70))
        self.set_page(0)
        self.refresh()

    def set_page(self, page):
        self.page = max(0, min(self.pages - 1, int(page)))
        start = self.page * self.ROWS_PER_PAGE
        visible = self.buy_buttons[start:start + self.ROWS_PER_PAGE]
        self.page_prev.enabled = self.page > 0
        self.page_next.enabled = self.page < self.pages - 1
        self.buttons = visible + [self.page_prev, self.page_next, self.back_btn]

    def visible_keys(self):
        start = self.page * self.ROWS_PER_PAGE
        return data.PERK_ORDER[start:start + self.ROWS_PER_PAGE]

    def on_wheel(self, dy):
        self.set_page(self.page + (1 if dy < 0 else -1))
        return True

    def update(self, dt):
        self.t = getattr(self, "t", 0.0) + dt

    def profile_level(self, key):
        return int(self.app.profile["perks"].get(key, 0))

    def level(self, key):
        if self.run and not getattr(self.run, "daily_date", None):
            return self.run.perk(key)
        return self.profile_level(key)

    def cost(self, key):
        return data.perk_cost(key, self.level(key))

    def refresh(self):
        banked = self.app.profile["heirlooms"]
        for b in self.buy_buttons:
            perk = data.PERKS[b.key]
            level = self.level(b.key)
            if level >= perk["max"]:
                b.label, b.enabled = "MAXED", False
            else:
                price = self.cost(b.key)
                b.label = "BUY %d" % price
                b.enabled = banked >= price

    def buy(self, key):
        live_run = self.run and not getattr(self.run, "daily_date", None)
        if live_run:
            ok, msg, cost = self.run.buy_heirloom(key, self.app.profile["heirlooms"])
        else:
            ok, msg, cost = self._buy_on_profile(key)
        self.msg = msg.upper()
        if ok:
            bank = self.app.profile
            bank["heirlooms"] = max(0, bank["heirlooms"] - cost)
            if live_run:
                bank["perks"] = dict(self.run.perks)
                self.app.save_run()
            self.app.saves.save_profile(bank)
        self.refresh()

    def _buy_on_profile(self, key):
        perk = data.PERKS[key]
        level = self.profile_level(key)
        if level >= perk["max"]:
            return False, "Already maxed.", 0
        cost = self.cost(key)
        if self.app.profile["heirlooms"] < cost:
            return False, "Not enough heirlooms.", cost
        self.app.profile["perks"] = dict(self.app.profile["perks"], **{key: level + 1})
        return True, "%s is level %d!" % (perk["name"], level + 1), cost

    def on_key(self, key):
        if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.app.goto("title")
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.set_page(self.page - 1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.set_page(self.page + 1)

    def draw(self, surf):
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        gfx.draw_sprite(surf, "heirloom_crest", 6, 3, 1)
        gfx.draw_text(surf, "HEIRLOOM SHELF", 19, 4, ACCENT, scale=2)
        gfx.draw_text(surf, "BANKED: %d" % self.app.profile["heirlooms"], 314, 5, ACCENT, align="right")
        gfx.draw_text(surf, "PERMANENT. THEY COME WITH YOU INTO EVERY RUN.", 6, 19, DIM)
        if self.msg:
            gfx.draw_text(surf, self.msg, 314, 19, GOOD, align="right")

        tip = None
        start = self.page * self.ROWS_PER_PAGE
        for row, key in enumerate(self.visible_keys()):
            row_y = self.ROW_Y + row * self.ROW_H
            self.draw_row(surf, start + row, key, row_y)
            if gfx.inside(self.mouse, (4, row_y, 208, self.ROW_H)):
                tip = self.heirloom_tooltip(key)

        gfx.draw_text(surf, "EARN: +1/ROUND, +3/BILL.", 6, 145, DIM)
        gfx.draw_text(surf, "%d/%d" % (self.page + 1, self.pages), 280, 146, TEXT, align="center")
        self.page_prev.draw(surf, self.mouse)
        self.page_next.draw(surf, self.mouse)
        self.back_btn.draw(surf, self.mouse)
        if tip:
            gfx.tooltip(surf, tip, self.mouse, 186)

    def draw_row(self, surf, idx, key, y):
        perk = data.PERKS[key]
        level = self.level(key)
        owned = level > 0
        hovered = gfx.inside(self.mouse, (4, y, 208, self.ROW_H))
        col = perk.get("color", ACCENT)
        fill = (46, 40, 70) if hovered else (38, 33, 58)
        gfx.panel(surf, 4, y, 312, 23, fill=fill)
        gfx.rect(surf, col if owned else (66, 58, 92), 4, y, 2, 23)

        # Relic-style framed 12x12 heirloom artwork badge.
        frame_col = col if (owned or hovered) else (82, 72, 112)
        gfx.rect(surf, frame_col, 9, y + 3, 16, 16)
        gfx.rect(surf, PANEL_DARK, 10, y + 4, 14, 14)
        bob = 0
        if hovered:
            bob = -1
        elif owned and getattr(self, "t", 0.0) > 0:
            bob = int(round(math.sin(self.t * 2.6 + idx * 1.1) * 0.6))
        gfx.draw_sprite(surf, perk["art"], 11, y + 5 + bob, 1)

        tx = 29
        gfx.draw_text(surf, perk["name"], tx, y + 3, col if owned else TEXT)
        gfx.draw_text(surf, "%d/%d" % (level, perk["max"]), 208, y + 3, GOOD if owned else DIM, align="right")
        if key == "relics":
            gfx.draw_text(surf, "HAVE " + self.heirloom_now(key) if owned else perk["desc"],
                          tx, y + 9, GOOD if owned else DIM)
            if level < perk["max"]:
                gfx.draw_text(surf, "> " + self.heirloom_now(key, level + 1), tx, y + 16, ACCENT)
        else:
            x = tx
            if owned:
                x += gfx.draw_text(surf, "HAVE " + self.heirloom_now(key), x, y + 9, GOOD) + 7
            if level < perk["max"]:
                gfx.draw_text(surf, "> " + self.heirloom_now(key, level + 1), x, y + 9, ACCENT)
            gfx.draw_text(surf, perk["desc"], tx, y + 16, DIM)
        self.buy_buttons[idx].draw(surf, self.mouse)

    def heirloom_tooltip(self, key):
        perk = data.PERKS[key]
        level = self.level(key)
        col = perk.get("color", ACCENT)
        lines = [
            ("%s (%d/%d)" % (perk["name"], level, perk["max"]), col),
            (perk.get("lore", perk["desc"]), TEXT),
            ("NOW: " + (self.heirloom_now(key) if level > 0 else "UNOWNED"), GOOD if level > 0 else DIM),
        ]
        if level < perk["max"]:
            lines.append(("NEXT: %s (%d HEIRLOOMS)" % (self.heirloom_now(key, level + 1), self.cost(key)), ACCENT))
        else:
            lines.append(("MAXED OUT!", GOOD))
        return lines

    def heirloom_now(self, key, level=None):
        return data.perk_text(key, self.level(key) if level is None else level)
