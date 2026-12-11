"""Regression coverage for the Almanac outlook, hazard ledger, and profile payoff screens."""

import unittest
from unittest.mock import patch

import pygame

from . import data, gfx
from .index import plant_art_meta
from .sprites_data import GRIDS
from .state import Run
from .test_balance import AppTestCase


class AlmanacForecastTests(unittest.TestCase):
    def test_three_round_calendar_and_weather_gate(self):
        run = Run(seed=29)
        rows = run.forecast_rows(8, 3)
        self.assertEqual([row["round"] for row in rows], [8, 9, 10])
        self.assertIsInstance(rows[0]["weather"], dict)
        self.assertIsNone(rows[1]["weather"])
        self.assertIsNone(rows[2]["weather"])
        self.assertFalse(rows[0]["season_turn"])
        self.assertFalse(rows[1]["season_turn"])
        self.assertTrue(rows[2]["season_turn"])
        self.assertEqual(rows[0]["season"]["name"], "Spring")
        self.assertEqual(rows[2]["season"]["name"], "Summer")
        self.assertTrue(rows[1]["bill"] > 0)

        first_round = run.forecast_rows(1, 3)
        self.assertEqual(first_round[0]["weather"]["name"], "Fair Weather")
        self.assertTrue(all(row["weather"] is None for row in first_round[1:]))
        boss = run.forecast_rows(9, 1)[0]["weather"]
        self.assertTrue(boss["boss"], "the free next-round forecast must include boss warnings")

        run.relics = ["almanac"]
        revealed = run.forecast_rows(8, 3)
        self.assertTrue(all(isinstance(row["weather"], dict) for row in revealed))
        self.assertEqual(
            [row["weather"]["name"] for row in revealed],
            [run.twist(row["round"])["name"] for row in revealed],
        )

    def test_forecast_horizon_is_bounded_and_empty_is_valid(self):
        run = Run(seed=4)
        self.assertEqual(run.forecast_rows(4, 0), [])
        self.assertEqual(len(run.forecast_rows(4, 100)), 3)

    def test_round_hazard_tallies_survive_to_summary_after_event_queue_clear(self):
        run = Run(seed=6)
        for _ in range(3):
            run._emit("eaten", name="Daisy")
        run._emit("meteor", stardust=True, name="")
        run._emit("meteor", destroyed=True, name="Tomato")
        run._emit("weed", plot=0)
        run.events.clear()  # the round scene consumes notifications continuously

        summary = run.end_round()
        self.assertEqual(summary["hazards"]["crows"], 3)
        self.assertEqual(summary["hazards"]["meteors"], 2)
        self.assertEqual(summary["hazards"]["starlit"], 1)
        self.assertEqual(summary["hazards"]["weeds"], 1)
        self.assertEqual(Run.from_dict(run.to_dict()).last_summary["hazards"], summary["hazards"])


class ProfilePayoffTests(AppTestCase):
    def test_title_link_tabs_and_back_navigation(self):
        self.app.goto("title")
        button = self.app.scene.records_btn
        button.click((button.x + 2, button.y + 2))
        self.assertEqual(self.app.scene_name, "records")
        self.app.scene.garden_tab.click((self.app.scene.garden_tab.x + 2, self.app.scene.garden_tab.y + 2))
        self.assertEqual(self.app.scene.tab, "garden")
        self.app.scene.back_btn.click((self.app.scene.back_btn.x + 2, self.app.scene.back_btn.y + 2))
        self.assertEqual(self.app.scene_name, "title")

        self.app.last_result = {"round": 1, "quotas_paid": 0, "total_earned": 0}
        self.app.goto("gameover")
        button = self.app.scene.records_btn
        button.click((button.x + 2, button.y + 2))
        self.assertEqual(self.app.scene_name, "records")

    def test_records_and_memorial_are_read_only_profile_views(self):
        self.app.profile.update({
            "best_round": 18,
            "runs": 4,
            "wins": 1,
            "daily": {
                "2026-12-08": {"best_round": 12, "best_earned": 800, "won": False, "attempts": 2, "seed": 7},
                "2026-12-09": {"best_round": 15, "best_earned": 1200, "won": True, "attempts": 1, "seed": 8},
            },
            "harvested": {"daisy": 11, "tomato": 2, "daisy_shiny": 1},
        })
        before = {
            key: self.app.profile[key].copy()
            for key in ("daily", "harvested")
        }
        self.app.goto("records")
        self.app.scene.draw(self.app.canvas)
        self.assertEqual([day for day, _ in self.app.scene.daily_entries()], ["2026-12-09", "2026-12-08"])

        self.app.scene.set_tab("garden")
        self.app.scene.draw(self.app.canvas)
        garden_ids = self.app.scene.memorial_entries()
        self.assertEqual(set(garden_ids), {"daisy", "tomato", "daisy_shiny"})
        self.assertEqual(self.app.profile["daily"], before["daily"])
        self.assertEqual(self.app.profile["harvested"], before["harvested"])

    def test_empty_records_and_garden_render_cleanly(self):
        self.app.goto("records")
        self.app.scene.draw(self.app.canvas)
        self.app.scene.set_tab("garden")
        self.app.scene.draw(self.app.canvas)
        self.assertEqual(self.app.scene.pages, 1)
        self.assertEqual(self.app.scene.memorial_entries(), [])

    def test_packs_and_shop_show_free_weather_then_almanac_outlook(self):
        self.app.new_run()
        self.app.run.round = 8
        self.app.run.twist_id = lambda _rnd=None: "disease"
        pack_scene = self.app.scene
        locked = " ".join(text for text, _color in pack_scene.forecast_lines())
        self.assertIn("DISEASE", locked)
        self.assertIn("R10 SUMMER SEASON TURN", locked)
        self.assertIn("R9 SPRING", locked)
        self.assertIn("BILL $7500", locked)

        self.app.run.relics = ["almanac"]
        revealed = " ".join(text for text, _color in pack_scene.forecast_lines())
        self.assertNotIn("WEATHER HIDDEN (ALMANAC)", revealed)
        self.assertIn("R10 SUMMER SEASON TURN | DISEASE", revealed)
        pack_scene.draw(self.app.canvas)

        self.app.run.relics = []
        self.app.run.enter_shop()
        self.app.goto("shop")
        shop_scene = self.app.scene
        shop_locked = " ".join(text for text, _color in shop_scene.forecast_lines())
        self.assertIn("WEATHER HIDDEN (ALMANAC)", shop_locked)
        self.assertIn("R10 SUMMER SEASON TURN", shop_locked)
        self.app.run.relics = ["almanac"]
        shop_revealed = " ".join(text for text, _color in shop_scene.forecast_lines())
        self.assertNotIn("WEATHER HIDDEN (ALMANAC)", shop_revealed)
        shop_scene.draw(self.app.canvas)
        from unittest.mock import patch
        painted = []
        real_draw_text = gfx.draw_text

        def spy(surf, text, x, y, *args, **kwargs):
            painted.append(str(text))
            return real_draw_text(surf, text, x, y, *args, **kwargs)

        with patch.object(gfx, "draw_text", side_effect=spy):
            shop_scene.draw(self.app.canvas)
        self.assertIn("DISEASE", painted, "the chip keeps the readable full next-weather name")

    def test_almanac_tooltip_stays_under_canvas_line_limit(self):
        self.app.new_run()
        self.app.run.relics = ["almanac"]
        self.app.run.twist_id = lambda _rnd=None: "meteor_shower"
        self.app.run.round = 20
        lines = self.app.scene.forecast_lines()
        rendered_lines = sum(len(gfx.wrap(text, 112)) for text, _color in lines)
        self.assertLessEqual(rendered_lines, (180 - 10) // 7)
        self.assertTrue(lines[-1][0].startswith("ROUND TIME"))

    def test_next_round_boss_warning_is_visible_without_almanac(self):
        self.app.new_run()
        self.app.run.round = 8
        self.app.run.twist_id = lambda _rnd=None: "crow_swarm"
        lines = [text for text, _color in self.app.scene.forecast_lines()]
        self.assertIn("BOSS: CRAZY CROWS!", lines)

    def test_next_round_ban_warning_is_not_almanac_gated(self):
        self.app.new_run()
        run = self.app.run
        run.round = 2
        run.twist_id = lambda _rnd=None: "frost"
        run.seeds["cactus"] = 1
        scene = self.app.scene
        scene.ensure_seed_visible("cactus")
        order = scene.visible_seed_order()
        rect = scene.seed_rect(order.index("cactus"))
        self.app.mouse = (rect[0] + 2, rect[1] + 2)
        shown = []
        with patch.object(gfx, "tooltip", side_effect=lambda _surf, lines, *_a, **_k: shown.extend(lines)):
            scene.draw(self.app.canvas)
        self.assertTrue(any("BANNED BY FROST" in text for text, _color in shown))

    def test_mutant_memorial_art_and_input_paging(self):
        self.app.profile["harvested"] = {sid: 1 for sid in data.MUTANTS}
        self.app.goto("records")
        scene = self.app.scene
        scene.set_tab("garden")
        self.assertGreater(scene.pages, 1)
        for sid in data.MUTANTS:
            art, subs = plant_art_meta(sid)
            self.assertIn(art, GRIDS, (sid, art))
            sprite = gfx.sprite(art, 2, subs)
            self.assertEqual(sprite.get_size(), (24, 24), sid)
        scene.on_wheel(-1)
        self.assertEqual(scene.page, 1)
        scene.on_key(pygame.K_BACKSPACE)
        self.assertEqual(self.app.scene_name, "title")

    def test_daily_footer_is_below_last_row_and_backspace_works(self):
        self.app.profile["daily"] = {
            "2026-12-%02d" % day: {"best_round": day, "best_earned": day * 100}
            for day in range(1, 7)
        }
        self.app.goto("records")
        scene = self.app.scene
        scene.page_right()
        self.assertEqual(scene.page, 1)
        painted = []
        real_draw_text = gfx.draw_text

        def spy(surf, text, x, y, *args, **kwargs):
            painted.append((str(text), y))
            return real_draw_text(surf, text, x, y, *args, **kwargs)

        with patch.object(gfx, "draw_text", side_effect=spy):
            scene.draw(self.app.canvas)
        footer_y = next(y for text, y in painted if text == "LOCAL PROFILE ONLY")
        self.assertGreaterEqual(footer_y, 140)
        scene.on_key(pygame.K_BACKSPACE)
        self.assertEqual(self.app.scene_name, "title")
