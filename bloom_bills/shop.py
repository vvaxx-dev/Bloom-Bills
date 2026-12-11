"""Between-round shop: relic offers, relic resale, plot expansion, rerolls, and forecast."""

import pygame

from . import data, gfx
from .formatting import fmt
from .gfx import Button
from .scene import Scene, TONE_COLORS, draw_topbar
from .settings import ACCENT, BAD, BG, CANVAS_H, CANVAS_W, DIM, GOOD, MAX_PLOTS, PANEL, PANEL_DARK, PANEL_LIGHT, TEXT

FORECAST_RECT = (152, 150, 98, 26)


class ShopScene(Scene):
    def on_enter(self):
        self.run.phase = "shop"
        self.msg = ""
        self.buy_buttons = [
            Button(9 + i * (104 if self.run.relic_offer_slots() == 3 else 78), 98, (90 if self.run.relic_offer_slots() == 3 else 68), 16, "", lambda i=i: self.buy_relic(i), color=(70, 130, 70))
            for i in range(self.run.relic_offer_slots())
        ]
        self.sell_buttons = []
        for i in range(self.run.relic_slots()):
            b = Button(6 + i * (62 if self.run.relic_slots() == 5 else 52), 141, (56 if self.run.relic_slots() == 5 else 46), 8, "", lambda i=i: self.sell_relic_clicked(i), color=(150, 70, 60))
            b.enabled = False
            self.sell_buttons.append(b)
        self.plot_btn = Button(4, 150, 88, 26, "", self.buy_plot)
        self.reroll_btn = Button(95, 150, 54, 26, "", self.reroll)
        self.next_btn = Button(253, 150, 63, 26, "NEXT\nROUND >", self.go, color=(70, 130, 70))
        self.buttons = self.buy_buttons + self.sell_buttons + [self.plot_btn, self.reroll_btn, self.next_btn]
        self.refresh()

    def forecast_lines(self):
        """Detailed next-round preview followed by two compact calendar entries."""
        rows = self.run.forecast_rows(self.run.round + 1, 3)
        first = rows[0]
        season, weather = first["season"], first["weather"]
        bill = ("BILL $%s" % fmt(first["bill"])) if first["bill"] else "NO BILL"
        turn = " SEASON TURN" if first["season_turn"] else ""
        color = BAD if weather.get("boss") else TONE_COLORS.get(weather.get("tone", "neutral"), TEXT)
        lines = [
            ("R%d %s%s | %s" % (first["round"], season["name"].upper(), turn, bill),
             season["color"] if first["season_turn"] else ACCENT),
            ("WEATHER: " + ("BOSS: " if weather.get("boss") else "") + weather["name"].upper(), color),
            (weather["desc"], TEXT),
        ]
        lore = data.twist_lore(self.run.twist_id(first["round"]))
        if lore:
            lines.append((lore, DIM))
        for row in rows[1:]:
            season, weather = row["season"], row["weather"]
            weather_label = weather["name"].upper() if weather else "WEATHER HIDDEN (ALMANAC)"
            bill = ("BILL $%s" % fmt(row["bill"])) if row["bill"] else "NO BILL"
            turn = " SEASON TURN" if row["season_turn"] else ""
            lines.append(("R%d %s%s | %s | %s" % (
                row["round"], season["name"].upper(), turn, weather_label, bill,
            ), season["color"] if row["season_turn"] else TEXT))
        lines.append(("* MARKS A SEASON TURN (EVERY NINTH ROUND).", GOOD))
        return lines

    def relic_display_order(self):
        """Original relic indices in rarity order, for the owned-relic row.

        The row is displayed sorted by rarity (then name); selling still
        acts on the original index into `run.relics`.
        """
        return sorted(
            range(len(self.run.relics)),
            key=lambda idx: (
                data.rarity_rank(data.RELICS[self.run.relics[idx]]["rarity"]),
                data.RELICS[self.run.relics[idx]]["name"].lower(),
                idx,
            ),
        )

    def refresh(self):
        run = self.run
        for i, b in enumerate(self.buy_buttons):
            rid = run.shop_offers[i] if i < len(run.shop_offers) else None
            if rid is None:
                b.label, b.enabled = "SOLD", False
            else:
                price = run.relic_offer_price(i)
                b.label = "TAKE FREE!" if i == run.free_offer else "BUY $" + fmt(price)
                b.enabled = run.money >= price and len(run.relics) < run.relic_slots()
        display_order = self.relic_display_order()
        for pos, b in enumerate(self.sell_buttons):
            if pos < len(display_order):
                rid = run.relics[display_order[pos]]
                refund = run.relic_refund(rid)
                b.label, b.enabled = "SELL $" + fmt(refund), True
            else:
                b.label, b.enabled = "", False
        if not run.can_buy_plot():
            self.plot_btn.label, self.plot_btn.enabled = "PLOTS\nMAXED", False
            self.plot_btn.color = PANEL_LIGHT
        elif run.next_plot_is_cellar():
            plot_price = run.plot_price()
            self.plot_btn.label = "CELLAR (%d/%d)\n$%s" % (len(run.cellar_plots), MAX_PLOTS, fmt(plot_price))
            self.plot_btn.color = (96, 70, 140)
            self.plot_btn.enabled = run.money >= plot_price
        else:
            plot_price = run.plot_price()
            self.plot_btn.label = "PLOT (%d/%d)\n$%s" % (len(run.plots), MAX_PLOTS, fmt(plot_price))
            self.plot_btn.color = PANEL_LIGHT
            self.plot_btn.enabled = run.money >= plot_price
        reroll_price = run.reroll_price()
        self.reroll_btn.label = "REROLL\n$" + fmt(reroll_price)
        self.reroll_btn.enabled = run.money >= reroll_price

    def sell_relic_clicked(self, pos):
        """Sell the relic shown at owned-row position `pos` (rarity order)."""
        order = self.relic_display_order()
        if not 0 <= pos < len(order):
            return
        i = order[pos]
        rid = self.run.relics[i]
        rel = data.RELICS[rid]
        refund = self.run.relic_refund(rid)
        if hasattr(self.app, "ask_confirm"):
            self.app.ask_confirm(
                "SELL %s?" % rel["name"].upper(),
                "SELL FOR $%s? THIS CANNOT BE UNDONE." % fmt(refund),
                lambda idx=i: self.sell_relic(idx),
                confirm_label="SELL",
                danger=True,
            )
        else:
            self.sell_relic(i)

    def sell_relic(self, i):
        ok, msg, _ = self.run.sell_relic(i)
        self.msg = msg
        if ok:
            self.app.save_run()
        self.refresh()

    def buy_relic(self, i):
        ok, msg = self.run.buy_relic(i)
        self.msg = msg
        if ok:
            self.app.save_run()
        self.refresh()

    def buy_plot(self):
        buying_cellar = self.run.next_plot_is_cellar()
        if self.run.buy_plot():
            self.msg = "NEW CELLAR PLOT!" if buying_cellar else "NEW PLOT!"
            self.app.save_run()
        self.refresh()

    def reroll(self):
        if self.run.reroll():
            self.msg = "FRESH STOCK."
            self.app.save_run()
        self.refresh()

    def go(self):
        self.run.start_next_round()
        self.app.save_run()
        self.app.goto("packs")

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            if hasattr(self.app, "open_pause"):
                self.app.open_pause()
            else:
                self.app.goto("title")

    def _relic_tooltip_lines(self, rid, extra_lines=()):
        rel = data.RELICS[rid]
        col = data.RARITY_COLORS[rel["rarity"]]
        lv = self.run.relic_level(rid)
        lines = [
            (rel["name"] + (" +%d" % lv if lv else ""), col),
            (rel["rarity"].upper(), col),
            (rel["desc"], TEXT),
        ]
        syn = data.synergy_text(rid)
        if syn:
            lines.append(("PAIRING: " + syn, GOOD))
        if rel.get("lore"):
            lines.append((rel["lore"], DIM))
        for step in rel.get("levels", [])[:lv]:
            lines.append((step["desc"], GOOD))
        for step in rel.get("levels", [])[lv:]:
            lines.append(("EVOLVES AT %d %sS" % (step["goal"], step["stat"].upper()), DIM))
        lines.extend(extra_lines)
        return lines

    def draw(self, surf):
        run = self.run
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        draw_topbar(surf, run, "SHOP", mouse=self.mouse)

        offer_hover = None
        card_w = 100 if run.relic_offer_slots() == 3 else 74
        card_step = 104 if run.relic_offer_slots() == 3 else 78
        for i in range(run.relic_offer_slots()):
            x, y = 4 + i * card_step, 18
            rid = run.shop_offers[i] if i < len(run.shop_offers) else None
            if rid is None:
                gfx.panel(surf, x, y, card_w, 98, fill=(36, 31, 56))
                gfx.draw_text(surf, "SOLD OUT", x + card_w // 2, y + 44, DIM, align="center")
                continue
            rel = data.RELICS[rid]
            col = data.RARITY_COLORS[rel["rarity"]]
            gfx.rect(surf, col, x, y, card_w, 98)
            gfx.rect(surf, PANEL, x + 1, y + 1, card_w - 2, 96)
            gfx.rect(surf, col, x + 5, y + 5, 16, 16)
            gfx.rect(surf, PANEL_DARK, x + 6, y + 6, 14, 14)
            gfx.draw_sprite(surf, rid, x + 7, y + 7)
            name = gfx.fit_text(rel["name"], card_w - 27, ellipsis="")
            gfx.draw_text(surf, name, x + 25, y + 6, TEXT)
            gfx.draw_text(surf, rel["rarity"], x + 25, y + 14, col)
            for line_no, line in enumerate(gfx.wrap(rel["desc"], card_w - 12)[:7]):
                gfx.draw_text(surf, line, x + 6, y + 26 + line_no * 7, TEXT)
            if i == run.free_offer:
                gfx.draw_text(surf, "LUCKY PENNY: FREE!", x + card_w // 2, y + 86, GOOD, align="center")
            if gfx.inside(self.mouse, (x, y, card_w, 78)):
                offer_hover = rid
        for b in self.buy_buttons:
            b.draw(surf, self.mouse)

        gfx.draw_text(surf, "YOUR RELICS %d/%d" % (len(run.relics), run.relic_slots()), 6, 119, DIM)
        if self.msg:
            gfx.draw_text(surf, self.msg, 314, 119, ACCENT, align="right")

        owned_hover = None
        display_order = self.relic_display_order()
        slot_w = 60 if run.relic_slots() == 5 else 50
        for pos in range(run.relic_slots()):
            x = 4 + pos * (slot_w + 2)
            slot_rect = (x, 125, slot_w, 24)
            gfx.rect(surf, PANEL_DARK, *slot_rect)
            if pos < len(display_order):
                orig = display_order[pos]
                rel = data.RELICS[run.relics[orig]]
                gfx.rect(surf, data.RARITY_COLORS[rel["rarity"]], x, 125, slot_w, 1)
                lines = gfx.wrap(rel["name"], slot_w - 2)
                if len(lines) > 2:
                    lines = [lines[0], gfx.fit_text(" ".join(lines[1:]), slot_w - 2)]
                for k, line in enumerate(lines[:2]):
                    gfx.draw_text(surf, line, x + slot_w // 2, 128 + k * 7, TEXT, align="center")
                self.sell_buttons[pos].draw(surf, self.mouse)
                if gfx.inside(self.mouse, slot_rect):
                    owned_hover = orig
            else:
                gfx.draw_text(surf, "EMPTY", x + slot_w // 2, 134, (70, 62, 96), align="center")

        fx, fy, fw, fh = FORECAST_RECT
        row = run.forecast_rows(run.round + 1, 1)[0]
        weather, season = row["weather"], row["season"]
        tcol = BAD if weather.get("boss") else TONE_COLORS.get(weather.get("tone", "neutral"), TEXT)
        gfx.panel(surf, fx, fy, fw, fh, fill=(38, 33, 58))
        gfx.rect(surf, tcol, fx, fy, 2, fh)
        gfx.draw_text(surf, "R%d" % row["round"], fx + 5, fy + 3, TEXT)
        gfx.draw_text(surf, ("*" if row["season_turn"] else "") + season["short"],
                      fx + 24, fy + 3, season["color"])
        if row["bill"]:
            gfx.draw_text(surf, "$" + fmt(row["bill"]), fx + fw - 4, fy + 3, BAD, align="right")
        else:
            gfx.draw_text(surf, "NO BILL", fx + fw - 4, fy + 3, GOOD, align="right")
        gfx.draw_text(surf, gfx.fit_text(weather["name"].upper(), fw - 10), fx + 5, fy + 11, tcol)
        sub = weather.get("short", weather["desc"])
        if weather["name"] == "Fair Weather":
            sub = "CALM SKIES"
        gfx.draw_text(surf, gfx.fit_text(sub, fw - 10), fx + 5, fy + 18, DIM)

        self.plot_btn.draw(surf, self.mouse)
        self.reroll_btn.draw(surf, self.mouse)
        self.next_btn.draw(surf, self.mouse)

        if gfx.inside(self.mouse, FORECAST_RECT):
            gfx.tooltip(surf, self.forecast_lines(), self.mouse, 118)
        elif owned_hover is not None:
            rid = run.relics[owned_hover]
            refund = run.relic_refund(rid)
            gfx.tooltip(
                surf,
                self._relic_tooltip_lines(rid, [("SELL REFUND: $%s" % fmt(refund), ACCENT)]),
                self.mouse, 110,
            )
        elif offer_hover is not None:
            gfx.tooltip(surf, self._relic_tooltip_lines(offer_hover), self.mouse, 110)
        elif self.plot_btn.hover(self.mouse):
            if not run.can_buy_plot():
                gfx.tooltip(surf, [
                    ("ALL PLOTS UNLOCKED", GOOD),
                    ("GARDEN %d/%d, CELLAR %d/%d." % (len(run.plots), MAX_PLOTS, len(run.cellar_plots), MAX_PLOTS), TEXT),
                ], self.mouse, 120)
            elif run.next_plot_is_cellar():
                gfx.tooltip(surf, [
                    ("CELLAR PLOT (%d/%d)" % (len(run.cellar_plots), MAX_PLOTS), ACCENT),
                    ("GARDEN IS FULL (%d/%d)." % (len(run.plots), MAX_PLOTS), GOOD),
                    ("EXPANDS THE SHADED CELLAR BED.", TEXT),
                ], self.mouse, 124)
            else:
                gfx.tooltip(surf, [
                    ("GARDEN PLOT (%d/%d)" % (len(run.plots), MAX_PLOTS), ACCENT),
                    ("UNLOCK CELLAR PLOTS AFTER %d/12." % MAX_PLOTS, DIM),
                ], self.mouse, 124)
