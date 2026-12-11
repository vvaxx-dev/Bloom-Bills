"""Post-round ledger screen: itemized earnings, quota bill resolution, and next-round preview."""

import pygame

from . import gfx
from .formatting import fmt
from .gfx import Button
from .scene import Scene, TONE_COLORS, draw_topbar
from .serialization import safe_int as _safe_int
from .settings import ACCENT, BAD, BG, CANVAS_H, CANVAS_W, DIM, GOOD, PANEL_DARK, TEXT, WATER, WEED, WIN_QUOTAS


class SummaryScene(Scene):
    def on_enter(self):
        pending = bool(self.run.pending_bill)
        if pending:
            bill = self.run.pending_bill
            can_pay = self.run.money >= bill or getattr(self.run, "bill_waivers", 0) > 0
            label = "USE WAIVER" if self.run.money < bill and can_pay else "PAY $%s" % fmt(bill)
            self.pay_btn = Button(58, 150, 96, 20, label, self.pay_bill, color=(70, 130, 70))
            self.pay_btn.enabled = can_pay
            self.decline_btn = Button(166, 150, 96, 20, "DON'T PAY", self.decline_clicked, color=(150, 70, 60))
            self.next_btn = None
            self.buttons = [self.pay_btn, self.decline_btn]
        else:
            self.next_btn = Button(104, 150, 112, 20, "GO TO SHOP >", self.go_shop, color=(70, 130, 70))
            self.pay_btn = None
            self.decline_btn = None
            self.buttons = [self.next_btn]

    def pay_bill(self):
        ok, _ = self.run.pay_pending_bill()
        self.app.save_run()
        if ok:
            if self.run.won and not getattr(self.run, "endless", False) \
                    and not getattr(self.run, "retired", False):
                # The win is a choice: retire with the farm, or farm on forever.
                self.app.goto("victory")
                return
            self.go_shop()

    def decline_clicked(self):
        bill = self.run.pending_bill or (self.run.last_summary or {}).get("bill", 0)
        can_pay = self.run.money >= bill or getattr(self.run, "bill_waivers", 0) > 0
        if bill and can_pay and hasattr(self.app, "ask_confirm"):
            self.app.ask_confirm(
                "FORFEIT THIS RUN?",
                "YOU CAN AFFORD $%s! REFUSING TO PAY ENDS THE RUN." % fmt(bill),
                self.decline_bill,
                confirm_label="DON'T PAY",
                danger=True,
            )
        else:
            self.decline_bill()

    def decline_bill(self):
        self.run.decline_bill()
        self.app.finish_run()
        self.app.goto("gameover")

    def go_shop(self):
        if self.run.pending_bill:
            return
        self.run.enter_shop()
        self.app.save_run()
        self.app.goto("shop")
        if hasattr(self.app, "start_tutorial"):
            self.app.start_tutorial("shop")

    def on_key(self, key):
        if key in (pygame.K_SPACE, pygame.K_RETURN) and not self.run.pending_bill:
            self.go_shop()
        elif key == pygame.K_ESCAPE and hasattr(self.app, "open_pause"):
            self.app.open_pause()

    def draw(self, surf):
        run = self.run
        gfx.rect(surf, BG, 0, 0, CANVAS_W, CANVAS_H)
        draw_topbar(surf, run, "ROUND %d DONE" % run.round, mouse=self.mouse)
        summary = run.last_summary or {}

        lx, ly, lw, lh = 6, 20, 151, 124
        gfx.panel(surf, lx, ly, lw, lh, "ROUND %d BREAKDOWN" % summary.get("round", run.round), fill=(38, 33, 58))
        harvest = int(summary.get("harvest", 0))
        sale = int(summary.get("sale", 0))
        interest = int(summary.get("interest", 0))
        upkeep = int(summary.get("upkeep", 0))
        weed_fee = int(summary.get("weed_fee", 0))
        weed_count = int(summary.get("weeds", 0))
        upkeep_assessed = int(summary.get("upkeep_assessed", upkeep))
        weed_fee_assessed = int(summary.get("weed_fee_assessed", weed_fee))
        rate_pct = int(round(run.interest_rate() * 100))
        net = summary.get("net", harvest + sale + interest - upkeep - weed_fee)

        ry = ly + 16
        gfx.draw_text(surf, "HARVESTS", lx + 6, ry, DIM)
        gfx.draw_text(surf, "+$%s" % fmt(harvest), lx + lw - 6, ry, GOOD if harvest else DIM, align="right")
        ry += 9

        gfx.draw_text(surf, "PLANT SALES", lx + 6, ry, DIM)
        gfx.draw_text(surf, "+$%s" % fmt(sale), lx + lw - 6, ry, GOOD if sale else DIM, align="right")
        ry += 9

        int_lbl = ("INTEREST (%d%%)" % rate_pct) if rate_pct else "INTEREST"
        gfx.draw_text(surf, int_lbl, lx + 6, ry, DIM)
        gfx.draw_text(surf, "+$%s" % fmt(interest), lx + lw - 6, ry, ACCENT if interest else DIM, align="right")
        ry += 9

        if upkeep_assessed > 0:
            label = "CURSED PAID" if upkeep < upkeep_assessed else "CURSED UPKEEP"
            gfx.draw_text(surf, label, lx + 6, ry, BAD)
            gfx.draw_text(surf, "-$%s" % fmt(upkeep), lx + lw - 6, ry, BAD, align="right")
            ry += 9

        # Lawn rent is charged per weedy patch left standing at the buzzer, and
        # it has to appear here or the money just vanishes with no explanation.
        if weed_fee_assessed > 0:
            label = "LAWN PAID" if weed_fee < weed_fee_assessed else "LAWN RENT"
            gfx.draw_text(surf, "%s (%d PATCH%s)" % (
                label, weed_count, "" if weed_count == 1 else "ES"), lx + 6, ry, WEED)
            gfx.draw_text(surf, "-$%s" % fmt(weed_fee), lx + lw - 6, ry, BAD, align="right")
            ry += 9

        gfx.rect(surf, PANEL_DARK, lx + 6, ry + 1, lw - 12, 1)
        ry += 5

        net_prefix = "+$" if net >= 0 else "-$"
        gfx.draw_text(surf, "NET EARNED", lx + 6, ry, TEXT)
        gfx.draw_text(surf, net_prefix + fmt(abs(net)), lx + lw - 6, ry, GOOD if net >= 0 else BAD, align="right")
        ry += 10

        gfx.draw_text(surf, "TOTAL CASH", lx + 6, ry, TEXT)
        gfx.draw_text(surf, "$%s" % fmt(run.money), lx + lw - 6, ry, ACCENT, align="right")

        hazard_data = summary.get("hazards", {})
        if not isinstance(hazard_data, dict):
            hazard_data = {}
        hazard_labels = (
            ("crows", "CROWS ATE"), ("meteors", "METEORS"), ("starlit", "STARLIT"),
            ("weeds", "WEEDS"), ("aphids", "APHIDS"), ("sick", "SICK"),
            ("rot", "ROT"), ("hail", "HAIL HITS"), ("wither", "WITHERED"),
        )
        hazard_tokens = []
        for key, label in hazard_labels:
            count = max(0, _safe_int(hazard_data.get(key, 0), 0))
            if count:
                hazard_tokens.append("%s %s" % (label, fmt(count)))
        if not hazard_tokens:
            ledger_lines = ["NONE"]
        else:
            ledger_lines = []
            for token in hazard_tokens:
                candidate = (ledger_lines[-1] + " / " + token) if ledger_lines else token
                if gfx.text_width(candidate) <= lw - 12:
                    if ledger_lines:
                        ledger_lines[-1] = candidate
                    else:
                        ledger_lines.append(candidate)
                else:
                    ledger_lines.append(token)
            if len(ledger_lines) > 2:
                shown = ledger_lines[:2]
                hidden = len(ledger_lines) - 2
                shown[1] = gfx.fit_text(shown[1] + " / +%d MORE" % hidden, lw - 12)
                ledger_lines = shown

        ledger_y = ry + 7
        gfx.draw_text(surf, "HAZARD LEDGER", lx + 6, ledger_y, ACCENT)
        for i, line in enumerate(ledger_lines[:2]):
            gfx.draw_text(surf, gfx.fit_text(line, lw - 12), lx + 6, ledger_y + 7 * (i + 1), DIM)

        gfx.rect(surf, PANEL_DARK, lx + 6, ly + lh - 17, lw - 12, 1)
        gfx.draw_text(surf, "HEIRLOOMS EARNED:", lx + 6, ly + lh - 10, DIM)
        gfx.draw_text(surf, "+%d" % run.heirloom_reward(), lx + lw - 6, ly + lh - 10, ACCENT, align="right")

        rx, ry0, rw, rh = 163, 20, 151, 124
        pending = bool(run.pending_bill)
        gfx.panel(surf, rx, ry0, rw, rh, "BILL COLLECTOR" if pending else "QUOTA & NEXT ROUND", fill=(38, 33, 58))

        bp = run.bill_progress()
        paid_label = "BILLS PAID: %d" % run.quotas_paid
        if not getattr(run, "endless", False):
            paid_label += " / %d" % WIN_QUOTAS
        gfx.draw_text(surf, paid_label, rx + 6, ry0 + 16, TEXT)
        pips = min(run.quotas_paid, WIN_QUOTAS)
        for k in range(WIN_QUOTAS):
            px = rx + 6 + k * 17
            pcol = GOOD if k < pips else ((BAD if pending else ACCENT) if k == pips else PANEL_DARK)
            gfx.rect(surf, pcol, px, ry0 + 25, 14, 4)

        if pending:
            bill = run.pending_bill
            can_pay = run.money >= bill or getattr(run, "bill_waivers", 0) > 0
            if self.pay_btn is not None:
                self.pay_btn.enabled = can_pay
            frac = 1.0 if run.money >= bill else run.money / max(1, bill)

            gfx.draw_text(surf, "BILL #%d DUE" % bp["quota_index"], rx + 6, ry0 + 36, BAD if not can_pay else ACCENT)
            gfx.draw_text(surf, "$%s" % fmt(bill), rx + rw - 6, ry0 + 36, BAD, align="right")

            gfx.draw_text(surf, "YOUR CASH", rx + 6, ry0 + 47, DIM)
            gfx.draw_text(surf, "$%s" % fmt(run.money), rx + rw - 6, ry0 + 47, TEXT, align="right")

            gfx.bar(surf, rx + 6, ry0 + 57, rw - 12, 6, frac, GOOD if can_pay else BAD)

            if can_pay:
                waived = run.money < bill
                if self.pay_btn is not None:
                    self.pay_btn.label = "USE WAIVER" if waived else "PAY $%s" % fmt(bill)
                left_after = run.money if waived else run.money - bill
                gfx.draw_text(surf, "AFTER WAIVER" if waived else "AFTER PAYING",
                              rx + 6, ry0 + 69, DIM)
                gfx.draw_text(surf, "$%s" % fmt(left_after), rx + rw - 6, ry0 + 69, GOOD, align="right")
                if waived:
                    msg = "OLD INSURANCE CARD COVERS THIS BILL!"
                else:
                    msg = (
                        "PAY TO KEEP THE FARM!" if bp["quota_index"] > WIN_QUOTAS
                        else "PAY TO WIN THE FARM!" if bp["quota_index"] >= WIN_QUOTAS
                        else "QUOTA MET! PAY TO CONTINUE."
                    )
                gfx.draw_wrapped(surf, msg, rx + 6, ry0 + 86, rw - 12, GOOD)
            else:
                short = bill - run.money
                gfx.draw_text(surf, "SHORT BY", rx + 6, ry0 + 69, BAD)
                gfx.draw_text(surf, "-$%s" % fmt(short), rx + rw - 6, ry0 + 69, BAD, align="right")
                gfx.draw_wrapped(surf, "NOT ENOUGH FOR QUOTA. PRESS DON'T PAY TO END RUN.", rx + 6, ry0 + 84, rw - 12, BAD)
        else:
            qr = bp["quota_round"]
            nbill = bp["bill"]
            frac = bp["fraction"]
            pct = min(999, run.money * 100 // max(1, nbill))
            gfx.draw_text(surf, "NEXT BILL (R%d)" % qr, rx + 6, ry0 + 36, DIM)
            gfx.draw_text(surf, "$%s" % fmt(nbill), rx + rw - 6, ry0 + 36, ACCENT, align="right")
            gfx.bar(surf, rx + 6, ry0 + 46, rw - 12, 6, frac, GOOD if frac >= 1.0 else WATER)
            status_txt = (
                "QUOTA ALREADY MET! (%d%%)" % pct
                if frac >= 1.0 else "%d%% FUNDED ($%s TO GO)" % (pct, fmt(bp["shortfall"]))
            )
            gfx.draw_text(surf, status_txt, rx + 6, ry0 + 56, GOOD if frac >= 1.0 else DIM)

            gfx.rect(surf, PANEL_DARK, rx + 6, ry0 + 68, rw - 12, 1)
            nxt = run.round + 1
            tw = run.twist(nxt)
            tcol = BAD if tw.get("boss") else TONE_COLORS.get(tw.get("tone", "neutral"), TEXT)
            gfx.draw_text(surf, "UP NEXT: ROUND %d" % nxt, rx + 6, ry0 + 74, TEXT)
            gfx.draw_text(surf, gfx.fit_text(tw["name"].upper(), rw - 12), rx + 6, ry0 + 84, tcol)
            desc_lines = gfx.wrap(tw.get("short", tw["desc"]), rw - 12)
            for k, line in enumerate(desc_lines[:3]):
                gfx.draw_text(surf, line, rx + 6, ry0 + 94 + k * 7, DIM)

        self.draw_buttons(surf)
