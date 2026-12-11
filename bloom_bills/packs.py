"""Pre-round preparation screen: open seed packs, buy extra packs, and preview weather."""

import pygame

from . import data, gfx
from .formatting import fmt
from .gfx import Button
from .scene import Scene, TONE_COLORS, draw_topbar
from .settings import ACCENT, BAD, BG, CANVAS_H, CANVAS_W, DIM, GOOD, PANEL_DARK, TEXT, WATER
from .state import format_seed_badge

SEED_COLS, SEED_ROWS = 4, 2
SEEDS_PER_PAGE = SEED_COLS * SEED_ROWS

PACK_COLS, PACK_ROWS = 6, 2
PACKS_PER_PAGE = PACK_COLS * PACK_ROWS

BUY_COLS, BUY_ROWS = 2, 2
BUYS_PER_PAGE = BUY_COLS * BUY_ROWS

PACKS_BOX = (4, 18, 100, 106)
REVEAL_BOX = (108, 18, 208, 74)
FORECAST_BOX = (108, 95, 208, 29)
# The bottom row is four pixels taller than it used to be so the seed shelf can
# carry a resale strip under its two rows of tiles. All three panels keep the
# same bottom edge, which is what makes them line up.
SEED_BOX = (4, 124, 138, 52)
BUY_BOX = (146, 124, 126, 52)
GO_BTN = (276, 124, 40, 52)
PAGER_Y = 131
PAGER_H = 9

# Seed resale: highlight a seed on the shelf, then the strip under it sells one
# or the whole stack for a quarter of what the grown plant would fetch. Buying
# happens here anyway, so unwanted seeds turn into cash before the round starts
# instead of cluttering the tray mid-round.
SEED_TILE_H = 14
SELL_Y = SEED_BOX[1] + 43
SELL_ONE_BTN = (SEED_BOX[0] + 2, SELL_Y, 66, 8)
SELL_ALL_BTN = (SEED_BOX[0] + 70, SELL_Y, 66, 8)


class PacksScene(Scene):
    def on_enter(self):
        self.run.phase = "packs"
        self.reveal = None
        self.reveal_t = 0.0
        self.seed_page = 0
        self.pack_page = 0
        self.buy_page = 0
        self.seed_selected = None
        self.pack_rects = []
        self.buy_rects = []
        self._buy_buttons = []

        bx, by, bw, _bh = PACKS_BOX
        self.open_btn = Button(bx + 6, by + 66, bw - 12, 15, "OPEN PACK", self.open_pack, color=(70, 130, 70))
        self.go_btn = Button(*GO_BTN, "START ROUND >", self.go, color=(70, 130, 70))

        sx, _sy, sw, _sh = SEED_BOX
        self.sell_one_btn = Button(*SELL_ONE_BTN, "SELL 1", self.sell_one, color=(150, 70, 60))
        self.sell_all_btn = Button(*SELL_ALL_BTN, "SELL ALL", self.sell_all, color=(150, 70, 60))
        self.seed_left = Button(sx + sw - 24, PAGER_Y - 4, 8, 8, "<", self.page_left)
        self.seed_right = Button(sx + sw - 12, PAGER_Y - 4, 8, 8, ">", self.page_right)

        ux, _uy, uw, _uh = BUY_BOX
        self.buy_up = Button(ux + uw - 24, PAGER_Y, 8, PAGER_H, "^", self.buy_page_up)
        self.buy_down = Button(ux + uw - 12, PAGER_Y, 8, PAGER_H, "V", self.buy_page_down)

        self.pack_up = Button(bx + bw - 24, by + 4, 8, PAGER_H, "^", self.pack_page_up)
        self.pack_down = Button(bx + bw - 12, by + 4, 8, PAGER_H, "V", self.pack_page_down)

        self.buttons = [
            self.open_btn, self.go_btn, self.sell_one_btn, self.sell_all_btn,
            self.seed_left, self.seed_right,
            self.pack_up, self.pack_down, self.buy_up, self.buy_down,
        ]
        self.refresh()
        self.announce_season()
        # Moss talks on the packs screen and nowhere else: it is the one screen a
        # player is guaranteed to look at before a round, and it has no clock.
        if hasattr(self.app, "start_story"):
            self.app.start_story()

    def shelf_order(self):
        """Seed shelf order: rarity order, with mystery crossbreeds hidden.

        An undiscovered, unowned crossbreed never appears on the shelf (its
        name is a secret for the Garden Index to keep); the moment one is
        found, its seeds join the shelf in rarity order like any other.
        """
        found = set(getattr(self.app, "profile", {}).get("discovered_crossbreeds", []))
        run = getattr(self, "run", None)
        if run is not None:
            found.update(getattr(run, "discovered_crossbreeds", set()))
        found.update(
            sid for sid, n in getattr(self.app, "profile", {}).get("harvested", {}).items() if n
        )
        order = []
        for sid in data.PLANT_ORDER:
            if data.PLANTS[sid].get("crossbreed") and sid not in found \
                    and not (run is not None and run.seeds.get(sid, 0) > 0):
                continue
            order.append(sid)
        return order

    @property
    def seed_pages(self):
        return max(1, (len(self.shelf_order()) + SEEDS_PER_PAGE - 1) // SEEDS_PER_PAGE)

    def page_left(self):
        self.seed_page = max(0, self.seed_page - 1)

    def page_right(self):
        self.seed_page = min(self.seed_pages - 1, self.seed_page + 1)

    def on_wheel(self, dy):
        """Page whichever shelf lies under the cursor, defaulting to the seed shelf."""
        down = dy < 0
        target = self.wheel_target()
        if target == "packs":
            self.pack_page_down() if down else self.pack_page_up()
        elif target == "buy":
            self.buy_page_down() if down else self.buy_page_up()
        else:
            self.page_right() if down else self.page_left()

    def wheel_target(self):
        if gfx.inside(self.mouse, PACKS_BOX):
            return "packs"
        if gfx.inside(self.mouse, BUY_BOX):
            return "buy"
        return "seeds"

    @property
    def pack_pages(self):
        return max(1, (len(self.run.packs) + PACKS_PER_PAGE - 1) // PACKS_PER_PAGE)

    def pack_page_up(self):
        self.pack_page = max(0, self.pack_page - 1)

    def pack_page_down(self):
        self.pack_page = min(self.pack_pages - 1, self.pack_page + 1)

    def visible_packs(self):
        self.pack_page = max(0, min(self.pack_page, self.pack_pages - 1))
        start = self.pack_page * PACKS_PER_PAGE
        return [(kind, start + i) for i, kind in enumerate(self.run.packs[start:start + PACKS_PER_PAGE])]

    def pack_rect(self, i):
        x, y = PACKS_BOX[0] + 5, PACKS_BOX[1] + 14
        return (x + (i % PACK_COLS) * 14, y + (i // PACK_COLS) * 14, 12, 12)

    @property
    def buy_buttons(self):
        return self._buy_buttons

    @property
    def buy_pages(self):
        kinds = self.run.unlocked_packs()
        return max(1, (len(kinds) + BUYS_PER_PAGE - 1) // BUYS_PER_PAGE)

    def buy_page_up(self):
        self.buy_page = max(0, self.buy_page - 1)

    def buy_page_down(self):
        self.buy_page = min(self.buy_pages - 1, self.buy_page + 1)

    def buy_slot_rect(self, i):
        x, y = BUY_BOX[0] + 5, BUY_BOX[1] + 18
        return (x + (i % BUY_COLS) * 60, y + (i // BUY_COLS) * 16, 56, 15)

    def visible_buys(self):
        kinds = self.run.unlocked_packs()
        if len(kinds) != len(self.buy_buttons):
            self.setup_buy_buttons()
        self.buy_page = max(0, min(self.buy_page, self.buy_pages - 1))
        start = self.buy_page * BUYS_PER_PAGE
        return [(kind, self.buy_buttons[start + i]) for i, kind in enumerate(kinds[start:start + BUYS_PER_PAGE])]

    def setup_buy_buttons(self):
        self._buy_buttons = []
        for i, kind in enumerate(self.run.unlocked_packs()):
            b = Button(0, 0, 0, 0, "", lambda k=kind: self.buy(k))
            b.kind = kind
            b.slot = i
            self._buy_buttons.append(b)
        self.place_buy_buttons()

    def pack_lines(self, kind, index=None):
        pack = data.PACKS[kind]
        ids, weights = self.run.pack_weights(kind)
        weight_map = dict(zip(ids, weights))
        total = sum(weights) or 1.0
        lines = [(pack["name"].upper() + ":", DIM)]
        luck = self.run._effects_product("pack_luck") * pack.get("luck", 1.0)
        if luck > 1.0:
            lines.append(("RARE SEEDS x%g LIKELIER" % round(luck, 2), ACCENT))
        for sid in data.sort_by_rarity(ids):
            w = weight_map[sid]
            sp = data.PLANTS[sid]
            lines.append(("%s %d%%" % (sp["name"], round(100 * w / total)), data.RARITY_COLORS[sp["rarity"]]))
        if index == 0:
            lines.append(("NEXT TO OPEN", ACCENT))
        return lines

    def seed_rect(self, i):
        return (
            SEED_BOX[0] + 6 + (i % SEED_COLS) * 33,
            SEED_BOX[1] + 13 + (i // SEED_COLS) * (SEED_TILE_H + 1),
            32,
            SEED_TILE_H,
        )

    def visible_seed_order(self):
        start = self.seed_page * SEEDS_PER_PAGE
        return self.shelf_order()[start:start + SEEDS_PER_PAGE]

    def pick_seed(self, sid):
        """Highlight one seed on the shelf so the resale strip knows its target."""
        if self.run.seeds.get(sid, 0) <= 0:
            self.seed_selected = None
            self.app.toast("NO %s SEEDS - OPEN A PACK" % data.PLANTS[sid]["name"].upper())
            return False
        self.seed_selected = sid
        self.ensure_seed_visible(sid)
        return True

    def ensure_seed_visible(self, sid):
        """Turn the shelf to the page that holds `sid`, so a pick is never hidden."""
        order = self.shelf_order()
        if sid in order:
            self.seed_page = order.index(sid) // SEEDS_PER_PAGE

    def sell_target(self):
        """The seed the resale strip acts on: whatever is highlighted on the shelf."""
        sid = self.seed_selected
        if not sid:
            return None, 0, 0
        return sid, self.run.seeds.get(sid, 0), self.run.seed_price(sid)

    def _sync_sell_buttons(self):
        """Refresh the strip from the highlighted seed; returns (seed, owned, unit price)."""
        sid, owned, price = self.sell_target()
        self.sell_one_btn.enabled = owned > 0
        self.sell_all_btn.enabled = owned > 0
        self.sell_one_btn.label = ("SELL 1 $" + fmt(price)) if owned else "SELL 1"
        self.sell_all_btn.label = ("SELL ALL $" + fmt(price * owned)) if owned else "SELL ALL"
        return sid, owned, price

    def sell_seed(self, all_of=False):
        """Sell one seed, or the whole stack, from the highlighted shelf tile."""
        sid, owned, _price = self.sell_target()
        if not sid or owned <= 0:
            self.app.toast("PICK A SEED IN YOUR SEEDS FIRST")
            return
        ok, msg, _refund = self.run.sell_seed(sid, owned if all_of else 1)
        if not ok:
            return
        self.app.toast(msg, 2.5)
        if hasattr(self.app, "save_run"):
            self.app.save_run()
        if self.run.seeds.get(sid, 0) <= 0:
            self.seed_selected = None
        self.refresh()

    def sell_one(self):
        self.sell_seed(all_of=False)

    def sell_all(self):
        sid, owned, price = self.sell_target()
        if not sid or owned <= 0:
            self.sell_seed(all_of=True)
            return
        sp = data.PLANTS[sid]
        risky = owned > 1 or sp["rarity"] in ("rare", "legendary", "exquisite")
        if risky and hasattr(self.app, "ask_confirm"):
            self.app.ask_confirm(
                "SELL ALL SEEDS?",
                "SELL %s %s SEED%s FOR $%s?" % (
                    fmt(owned), sp["name"].upper(), "" if owned == 1 else "S", fmt(price * owned),
                ),
                lambda: self.sell_seed(all_of=True),
                confirm_label="SELL ALL",
                danger=True,
            )
        else:
            self.sell_seed(all_of=True)

    def forecast_lines(self):
        """Explain the free next-round weather and summarize the following calendar."""
        rows = self.run.forecast_rows(self.run.round, 3)
        first = rows[0]
        season = first["season"]
        weather = first["weather"]
        bill = ("BILL $%s" % fmt(first["bill"])) if first["bill"] else "NO BILL"
        turn = " SEASON TURN" if first["season_turn"] else ""
        weather_color = BAD if weather.get("boss") else TONE_COLORS.get(weather.get("tone", "neutral"), TEXT)
        lines = [
            ("ROUND %d WEATHER | %s%s | %s" % (
                first["round"], season["name"].upper(), turn, bill,
            ), season["color"] if first["season_turn"] else ACCENT),
            (("BOSS: " if weather.get("boss") else "") + weather["name"].upper(), weather_color),
            (weather["desc"], TEXT),
        ]
        lore = data.twist_lore(self.run.twist_id(first["round"]))
        if lore:
            lines.append((lore, DIM))
        for row in rows[1:]:
            season = row["season"]
            weather = row["weather"]
            weather_label = weather["name"].upper() if weather else "WEATHER HIDDEN (ALMANAC)"
            bill = ("BILL $%s" % fmt(row["bill"])) if row["bill"] else "NO BILL"
            turn = " SEASON TURN" if row["season_turn"] else ""
            lines.append(("R%d %s%s | %s | %s" % (
                row["round"], season["name"].upper(), turn, weather_label, bill,
            ), season["color"] if row["season_turn"] else TEXT))
        if first["season"].get("rule"):
            lines.append(("SEASON RULE: " + first["season"]["rule"], first["season"]["color"]))
        lines.append(("ROUND TIME: %dS" % self.run.round_time(), DIM))
        return lines

    def announce_season(self):
        run = self.run
        if data.is_new_season(run.round):
            season = run.season()
            rule = (" - " + season["rule"]) if season.get("rule") else ""
            self.app.toast("SEASON %d: %s%s" % (run.season_number(), season["name"].upper(), rule), 3.2)

    def refresh(self):
        run = self.run
        self.visible_packs()
        self.visible_buys()
        self.open_btn.enabled = bool(run.packs)
        for b in self.buy_buttons:
            price = run.pack_price(b.kind)
            b.label = "%s\n$%s" % (data.PACKS[b.kind]["short"], fmt(price))
            b.enabled = run.money >= price
        self._sync_sell_buttons()
        self.sync_pagers()

    def sync_pagers(self):
        self.pack_up.enabled = self.pack_page > 0
        self.pack_down.enabled = self.pack_page < self.pack_pages - 1
        self.buy_up.enabled = self.buy_page > 0
        self.buy_down.enabled = self.buy_page < self.buy_pages - 1
        self.seed_left.enabled = self.seed_page > 0
        self.seed_right.enabled = self.seed_page < self.seed_pages - 1

    def open_pack(self):
        result = self.run.open_pack()
        if result:
            self.reveal = result
            self.reveal_t = 0.0
            self.app.save_run()
            self.refresh()

    def buy(self, kind):
        if self.run.buy_pack(kind):
            self.app.save_run()
            self.refresh()

    def go(self):
        self.app.goto("round")
        if hasattr(self.app, "start_tutorial"):
            self.app.start_tutorial("round")

    def on_click(self, pos):
        self.place_buy_buttons()
        if super().on_click(pos):
            return True
        for _kind, b in self.visible_buys():
            if b.click(pos):
                return True
        for i, sid in enumerate(self.visible_seed_order()):
            if gfx.inside(pos, self.seed_rect(i)):
                self.pick_seed(sid)
                return True
        return False

    def place_buy_buttons(self):
        """Position active-page buy buttons and park inactive-page buttons off-canvas."""
        for b in self.buy_buttons:
            if b.slot // BUYS_PER_PAGE == self.buy_page:
                b.x, b.y, b.w, b.h = self.buy_slot_rect(b.slot % BUYS_PER_PAGE)
            else:
                b.x, b.y, b.w, b.h = -9999, -9999, 1, 1

    def on_key(self, key):
        if key in (pygame.K_SPACE, pygame.K_RETURN):
            if self.run.packs:
                self.open_pack()
            else:
                self.go()
        elif key == pygame.K_ESCAPE:
            if hasattr(self.app, "open_pause"):
                self.app.open_pause()
            else:
                self.app.goto("title")
        elif key == pygame.K_LEFT:
            self.page_left()
        elif key == pygame.K_RIGHT:
            self.page_right()
        elif key == pygame.K_UP:
            self.pack_page_up()
            self.buy_page_up()
        elif key == pygame.K_DOWN:
            self.pack_page_down()
            self.buy_page_down()
        elif pygame.K_1 <= key <= pygame.K_8:
            order = self.visible_seed_order()
            idx = key - pygame.K_1
            if idx < len(order):
                self.pick_seed(order[idx])

    def update(self, dt):
        self.reveal_t += dt
        self.sync_pagers()

    def draw(self, surf):
        run = self.run
        twist = run.twist(run.round)
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        draw_topbar(surf, run, mouse=self.mouse)

        gfx.panel(surf, *PACKS_BOX, "YOUR PACKS")
        self.pack_rects = []
        for i, (kind, index) in enumerate(self.visible_packs()):
            r = self.pack_rect(i)
            gfx.draw_sprite(surf, "pack", r[0], r[1], 1, gfx.pack_subs(data.PACKS[kind]))
            if gfx.inside(self.mouse, r):
                gfx.rect(surf, ACCENT, r[0] - 1, r[1] - 1, r[2] + 2, 1)
                gfx.rect(surf, ACCENT, r[0] - 1, r[1] + r[3], r[2] + 2, 1)
            self.pack_rects.append((kind, index, r))
        n = len(run.packs)
        pages = self.pack_pages
        gfx.draw_text(surf, "%d PACK%s" % (n, "" if n == 1 else "S"), 10, 62, TEXT if n else DIM)
        if pages > 1:
            self.pack_up.draw(surf, self.mouse)
            self.pack_down.draw(surf, self.mouse)
            gfx.draw_text(surf, "%d/%d" % (self.pack_page + 1, pages), 88, 62, DIM, align="right")
        elif not n:
            gfx.draw_text(surf, "NONE YET", 88, 62, DIM, align="right")
        self.open_btn.draw(surf, self.mouse)
        seed_badge = (
            run.seed_display(compact=True) if hasattr(run, "seed_display")
            else format_seed_badge(
                seed=run.seed,
                seed_label=getattr(run, "seed_label", str(run.seed)),
                daily_date=getattr(run, "daily_date", None),
                compact=True,
            )
        )
        gfx.draw_text(
            surf, gfx.fit_text(seed_badge, PACKS_BOX[2] - 8),
            PACKS_BOX[0] + PACKS_BOX[2] // 2, PACKS_BOX[1] + 85, DIM, align="center",
        )
        seed_chip_rect = (PACKS_BOX[0] + 4, PACKS_BOX[1] + 83, PACKS_BOX[2] - 8, 9)

        gfx.panel(surf, *REVEAL_BOX, "JUST OPENED")
        if self.reveal:
            kind, seeds = self.reveal
            pack = data.PACKS[kind]
            gfx.draw_text(surf, pack["name"], 311, 22, pack["color"], align="right")
            for i, sid in enumerate(seeds):
                appear = i * 0.3
                if self.reveal_t < appear:
                    continue
                hop = max(0, int(6 - (self.reveal_t - appear) * 30))
                sp = data.PLANTS[sid]
                col = data.RARITY_COLORS[sp["rarity"]]
                x, y = 114 + i * 66, 32 - hop
                gfx.rect(surf, col, x, y, 62, 54)
                gfx.rect(surf, PANEL_DARK, x + 1, y + 1, 60, 52)
                anim = gfx.plant_anim(
                    self.reveal_t, index=i,
                    style=gfx.plant_anim_style(sid, sp, sid),
                    started=True,
                )
                gfx.draw_sprite(surf, sid, x + 19, y + 4, 2, anim=anim)
                name_lines = gfx.wrap(sp["name"], 58)
                if len(name_lines) <= 1:
                    gfx.draw_text(surf, gfx.fit_text(sp["name"], 58), x + 31, y + 32, TEXT, align="center")
                    gfx.draw_text(surf, sp["rarity"], x + 31, y + 41, col, align="center")
                else:
                    if len(name_lines) > 2:
                        name_lines = [name_lines[0], gfx.fit_text(" ".join(name_lines[1:]), 58)]
                    gfx.draw_text(surf, name_lines[0], x + 31, y + 30, TEXT, align="center")
                    gfx.draw_text(surf, name_lines[1], x + 31, y + 37, TEXT, align="center")
                    gfx.draw_text(surf, sp["rarity"], x + 31, y + 45, col, align="center")
        else:
            gfx.draw_text(surf, "OPEN A PACK TO SEE", 212, 48, DIM, align="center")
            gfx.draw_text(surf, "WHAT YOU GET", 212, 58, DIM, align="center")

        fx, fy, fw, fh = FORECAST_BOX
        rows = run.forecast_rows(run.round, 3)
        gfx.panel(surf, fx, fy, fw, fh, fill=(38, 33, 58))
        gfx.rect(surf, ACCENT if run.weather_forecast_unlocked() else DIM, fx, fy, 3, fh)
        for i, row in enumerate(rows):
            season = row["season"]
            y = fy + 3 + i * 8
            round_label = gfx.fit_text("R%d" % row["round"], 18)
            gfx.draw_text(surf, round_label, fx + 6, y, TEXT)
            season_label = ("*" if row["season_turn"] else "") + season["short"]
            season_x = fx + max(21, 6 + gfx.text_width(round_label) + 3)
            gfx.draw_text(surf, season_label, season_x, y,
                          season["color"] if row["season_turn"] else DIM)
            bill_label = "$" + fmt(row["bill"]) if row["bill"] else "NO BILL"
            bill_width = 31 if row["bill"] else 28
            bill_x = fx + fw - 4
            gfx.draw_text(surf, gfx.fit_text(bill_label, bill_width), bill_x, y,
                          BAD if row["bill"] else GOOD, align="right")
            weather = row["weather"]
            weather_text = (("BOSS " if weather.get("boss") else "") + weather["name"].upper()) if weather else "WEATHER HIDDEN"
            weather_color = (
                BAD if weather and weather.get("boss") else
                TONE_COLORS.get(weather.get("tone", "neutral"), TEXT) if weather else DIM
            )
            weather_left = fx + 48
            weather_right = bill_x - bill_width - 3
            weather_width = max(12, weather_right - weather_left)
            gfx.draw_text(surf, gfx.fit_text(weather_text, weather_width), weather_left, y, weather_color)

        gfx.panel(surf, *SEED_BOX, "YOUR SEEDS")
        target, owned, price = self._sync_sell_buttons()
        seed_hover = None
        for i, sid in enumerate(self.visible_seed_order()):
            r = self.seed_rect(i)
            count = run.seeds.get(sid, 0)
            picked = sid == target
            gfx.rect(surf, ACCENT if picked else PANEL_DARK, *r)
            gfx.rect(surf, (54, 47, 80) if count else (36, 31, 56), r[0] + 1, r[1] + 1, r[2] - 2, r[3] - 2)
            gfx.draw_sprite(surf, sid, r[0] + 1, r[1] + 1, 1)
            count_num = fmt(count)
            badge = "x" + count_num
            if gfx.text_width(badge) > 16:
                badge = gfx.fit_text(count_num, 16, ellipsis="")
            gfx.draw_text(surf, badge, r[0] + 15, r[1] + 4, TEXT if count else DIM)
            if gfx.inside(self.mouse, r):
                seed_hover = sid
        self.sell_one_btn.draw(surf, self.mouse)
        self.sell_all_btn.draw(surf, self.mouse)
        if self.seed_pages > 1:
            self.seed_left.draw(surf, self.mouse)
            self.seed_right.draw(surf, self.mouse)
            gfx.draw_text(
                surf, "%d/%d" % (self.seed_page + 1, self.seed_pages),
                SEED_BOX[0] + SEED_BOX[2] - 30, SEED_BOX[1] + 4, DIM, align="right",
            )

        gfx.panel(surf, *BUY_BOX, "PACKS FOR SALE")
        self.place_buy_buttons()
        self.buy_rects = []
        for i, (kind, b) in enumerate(self.visible_buys()):
            b.draw(surf, self.mouse)
            self.buy_rects.append((kind, self.buy_slot_rect(i)))
        if self.buy_pages > 1:
            self.buy_up.draw(surf, self.mouse)
            self.buy_down.draw(surf, self.mouse)
            gfx.draw_text(
                surf, "%d/%d" % (self.buy_page + 1, self.buy_pages),
                BUY_BOX[0] + BUY_BOX[2] - 30, BUY_BOX[1] + 4, DIM, align="right",
            )

        self.go_btn.draw(surf, self.mouse)

        for kind, index, r in self.pack_rects:
            if gfx.inside(self.mouse, r):
                gfx.tooltip(surf, self.pack_lines(kind, index), self.mouse, 96)
                return
        for kind, r in self.buy_rects:
            if gfx.inside(self.mouse, r):
                gfx.tooltip(surf, self.pack_lines(kind), self.mouse, 96)
                return
        if gfx.inside(self.mouse, seed_chip_rect):
            if getattr(run, "daily_date", None):
                lines = [
                    ("DAILY GARDEN (%s)" % run.daily_date, ACCENT),
                    ("SEED #%d - NO HEIRLOOM PERKS." % run.seed, TEXT),
                    ("RESULTS SAVE LOCALLY IN PROFILE.JSON.", DIM),
                ]
            else:
                lines = [
                    ("GARDEN SEED: %s" % getattr(run, "seed_label", str(run.seed)), ACCENT),
                    ("NUMERIC SEED #%d" % run.seed, TEXT),
                    ("ENTER THIS SEED ON NEW RUN TO SHARE.", DIM),
                ]
            gfx.tooltip(surf, lines, self.mouse, 118)
            return
        if gfx.inside(self.mouse, FORECAST_BOX):
            gfx.tooltip(surf, self.forecast_lines(), self.mouse, 120)
            return
        if self.sell_one_btn.hover(self.mouse) or self.sell_all_btn.hover(self.mouse):
            lines = [("SELL SEEDS", ACCENT)]
            if owned:
                lines.append(("%s: $%s EACH, %d OWNED" % (data.PLANTS[target]["name"], fmt(price), owned), GOOD))
                lines.append(("SELL ALL: $" + fmt(price * owned), ACCENT))
                lines.append(("A QUARTER OF THE GROWN PLANT'S VALUE.", DIM))
            else:
                lines.append(("PICK A SEED ON THE SHELF FIRST.", DIM))
            gfx.tooltip(surf, lines, self.mouse, 112)
            return
        if seed_hover:
            sp = data.PLANTS[seed_hover]
            rcol = data.RARITY_COLORS[sp["rarity"]]
            lines = [
                (sp["name"], rcol),
                ("%s - %gS GROW" % (sp["rarity"].upper(), sp["grow"]), DIM),
                ("HARVEST $%s / SELL $%s" % (fmt(sp["yield"]), fmt(sp["sell"])), GOOD),
                ("SEED RESALE: $%s EACH" % fmt(run.seed_price(seed_hover)), ACCENT),
            ]
            if run.seeds.get(seed_hover, 0) > 0:
                lines.append(("CLICK IT TO PICK IT, THEN SELL", DIM))
            if sp.get("crossbreed"):
                lines.append(("CROSSBREED - NO PACK SELLS IT", ACCENT))
            if "nocturnal" in sp["tags"]:
                lines.append(("NOCTURNAL: CELLAR OR ECLIPSE", WATER))
            if sp.get("upkeep"):
                lines.append(("CURSED: -$%s X ROUND UPKEEP" % fmt(sp["upkeep"]), BAD))
            if sp.get("aura") == "jealous":
                lines.append(("JEALOUS: OTHERS -50%", BAD))
            if sp.get("pays", True) is False:
                lines.append(("PAYS NOTHING ITSELF", ACCENT))
            if sp.get("note"):
                lines.append((sp["note"], GOOD))
            lore = data.plant_lore(seed_hover)
            if lore:
                lines.append((lore, DIM))
            if twist["ban"] and twist["ban"] in sp["tags"]:
                lines.append(("BANNED BY %s THIS ROUND!" % twist["name"].upper(), BAD))
            gfx.tooltip(surf, lines, self.mouse, 112)
