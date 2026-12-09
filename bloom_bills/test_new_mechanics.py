"""Coverage for manual harvesting, relics, heirlooms, and interface details."""
import os
import tempfile
import unittest
from unittest.mock import patch

from . import data
from .state import Plot, Run


class HarvestTests(unittest.TestCase):
    def make_run(self, species="daisy", cellar=False):
        run = Run(seed=1)
        run.twist_id = lambda _rnd=None: "none"
        run.begin_round()
        run.cellar_unlocked = True
        (run.cellar_plots if cellar else run.plots)[0] = Plot(species)
        run.start_timer()
        return run

    def test_manual_maturity_harvest_and_reset_on_both_boards(self):
        for cellar, species in ((False, "daisy"), (True, "brown_mushroom")):
            with self.subTest(cellar=cellar):
                run = self.make_run(species, cellar)
                p = (run.cellar_plots if cellar else run.plots)[0]
                run.update(12)
                self.assertEqual(p.progress, data.PLANTS[species]["grow"])
                self.assertEqual(run.counters["harvest"], 0)
                self.assertTrue(run.harvest(0, cellar))
                self.assertEqual(p.progress, 0)
                self.assertEqual(p.mature_time, 0)
                self.assertFalse(run.harvest(0, cellar))
                self.assertEqual(run.counters["harvest"], 1)

    def test_auto_repeats_and_switching_harvests_ripe_plant(self):
        run = self.make_run()
        run.update(7)
        run.auto_harvest = True
        run.update(3)
        self.assertEqual(run.counters["harvest"], 1)
        self.assertAlmostEqual(run.plots[0].progress, 3)

    def test_crystal_time_is_elapsed_not_growth_and_resets(self):
        run = self.make_run("crystal_bloom")
        run.plots[0].progress = 24
        run.plots[0].water_left = 2
        run.update(3.7)  # 0.5s to maturity at double speed, 3.2s mature
        p = run.plots[0]
        self.assertAlmostEqual(p.mature_time, 3.2)
        self.assertEqual(run.harvest_value(0), 260)
        self.assertTrue(run.harvest(0))
        self.assertEqual(p.mature_time, 0)
        self.assertEqual(run.harvest_value(0), 200)
        self.assertEqual(Plot.from_dict(Plot("crystal_bloom", mature_time=3.5).to_dict()).mature_time, 3.5)

    def test_auto_crystal_has_no_wait_bonus(self):
        run = self.make_run("crystal_bloom")
        run.auto_harvest = True
        run.update(26)
        self.assertEqual(run.round_income, 200)
        self.assertEqual(run.plots[0].mature_time, 0)


class RelicTests(unittest.TestCase):
    def weather(self, kind):
        run = Run(seed=1)
        run.twist_id = lambda _rnd=None: kind
        run.relics = ["clear_skies"]
        run.begin_round()
        run.time_total = run.time_left = 20
        run.plots = [Plot("orchid") for _ in range(5)]
        run.start_timer()
        return run

    def test_clear_good_bad_boss_and_halfway_blight(self):
        for kind in ("sunny", "locusts", "blight", "crow_swarm", "hailstorm", "heatwave"):
            with self.subTest(kind=kind):
                run = self.weather(kind)
                with patch.object(run.rng, "random", return_value=0.49):
                    run.update(15)
                self.assertTrue(run.weather_cleared)
                self.assertEqual(run.twist()["name"], "Fair Weather")
                self.assertEqual(run.time_total, 20)
                self.assertEqual(sum(e["kind"] == "weather_clear" for e in run.events), 1)
                if kind == "blight":
                    self.assertFalse(any(e["kind"] == "wither" for e in run.events))
                if kind == "sunny":
                    self.assertAlmostEqual(run.plots[0].progress, 17.5)

    def test_failed_roll_only_once_and_no_relic_no_roll(self):
        run = self.weather("sunny")
        with patch.object(run.rng, "random", return_value=0.50) as roll:
            run.update(10)
            run.update(1)
            self.assertEqual(roll.call_count, 1)
        self.assertFalse(run.weather_cleared)
        self.assertEqual(run.twist()["growth"], 1.25)
        run = self.weather("sunny")
        run.relics = []
        with patch.object(run.rng, "random") as roll:
            run.update(11)
            roll.assert_not_called()

    def test_choose_one_plant_in_cellar_and_growth_yield(self):
        run = Run(seed=1)
        run.twist_id = lambda _rnd=None: "none"
        run.relics = ["chosen_bloom"]
        run.begin_round()
        run.cellar_unlocked = True
        run.cellar_plots[0] = Plot("brown_mushroom")
        run.plots[0] = Plot("daisy")
        self.assertTrue(run.choose_plant(0, True))
        self.assertFalse(run.choose_plant(0))
        self.assertEqual(run.harvest_value(0, True), 6)
        self.assertEqual(run.harvest_value(0), 2)
        self.assertAlmostEqual(run.plot_growth_speed(0, True), 0.75 * 1.5)
        run.start_timer()
        run.update(2)
        self.assertAlmostEqual(run.cellar_plots[0].progress, 2 * 0.75 * 1.5)
        run.remove_plant(0, True)
        self.assertFalse(run.choose_plant(0))
        run.begin_round()
        run.plots[0] = Plot("daisy")
        self.assertTrue(run.choose_plant(0))

    def test_cabinet_slots_discount_and_save(self):
        run = Run(seed=1)
        price = run.relic_price("green_thumb")
        run.perks["relics"] = 1
        self.assertEqual(run.relic_price("green_thumb"), int(price * 0.85))
        run.perks["relics"] = 2
        self.assertEqual(run.relic_slots(), 6)
        run.relics = data.RELIC_ORDER[:5]
        run.shop_offers = [data.RELIC_ORDER[5]]
        run.money = 1000000
        self.assertTrue(run.buy_relic(0)[0])
        self.assertEqual(len(Run.from_dict(run.to_dict()).relics), 6)
        run.perks["relics"] = 3
        run.roll_offers()
        self.assertEqual(len(run.shop_offers), 4)
        self.assertEqual(len(set(run.shop_offers)), 4)
        self.assertEqual(len(Run.from_dict(run.to_dict()).shop_offers), 4)

    def test_upgrading_parked_shop_adds_offer_without_reroll(self):
        run = Run(seed=3, perks={"relics": 2})
        run.enter_shop()
        before = list(run.shop_offers)
        run.buy_heirloom("relics", 10000)
        self.assertEqual(run.shop_offers[:3], before)
        self.assertEqual(len(run.shop_offers), 4)
        self.assertEqual(len(set(run.shop_offers)), 4)

    def test_weather_reset_before_next_forecast(self):
        run = self.weather("sunny")
        with patch.object(run.rng, "random", return_value=0):
            run.update(10)
        self.assertEqual(run.twist()["growth"], 1)
        run.start_next_round()
        self.assertEqual(run.twist()["growth"], 1.25)

    def test_plant_pairings_require_a_dedicated_garden(self):
        run = Run(seed=1)
        run.twist_id = lambda _rnd=None: "none"
        run.relics = ["green_thumb", "biodiversity", "stock_market"]
        run.plots = [Plot("daisy") for _ in range(3)] + [Plot() for _ in range(9)]
        self.assertNotIn("green_thumb", run.active_synergy_ids())
        run.plots[3] = Plot("daisy")
        self.assertIn("green_thumb", run.active_synergy_ids())

        run.plots = [Plot(s) for s in
                     ("daisy", "tomato", "sunflower", "cactus", "pumpkin")] \
            + [Plot() for _ in range(7)]
        self.assertNotIn("biodiversity", run.active_synergy_ids())
        run.plots[5] = Plot("orchid")
        self.assertIn("biodiversity", run.active_synergy_ids())

        run.relics = ["stock_market"]
        run.plots = [Plot("pumpkin"), Plot("cranberries")] \
            + [Plot() for _ in range(10)]
        self.assertNotIn("stock_market", run.active_synergy_ids())
        run.plots[2] = Plot("queen_night")
        self.assertIn("stock_market", run.active_synergy_ids())

    def test_pairing_descriptions_state_their_plant_counts(self):
        from . import gfx

        for rid, syn in data.RELIC_SYNERGIES.items():
            with self.subTest(relic=rid):
                self.assertGreaterEqual(syn["min"], 2)
                self.assertIn(str(syn["min"]), syn["desc"])
                self.assertLessEqual(len(gfx.wrap(syn["desc"], 136)), 2)
                self.assertTrue(all(gfx.text_width(line) <= 102
                                    for line in gfx.wrap(syn["desc"], 102)))

class InterfaceTests(unittest.TestCase):
    def test_settings_and_selection_shop_interactions(self):
        from .app import App
        from .round import plot_rect
        from .save import SaveManager
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"BLOOM_SAVE_DIR": tmp}):
            app = App()
            self.assertFalse(app.settings_cfg["auto_harvest"])
            app.open_settings()
            button = app.settings_modal.harvest_btn
            app.handle_click((button.x + 2, button.y + 2))
            self.assertTrue(SaveManager().load_profile()["settings"]["auto_harvest"])
            app.settings_modal.close()
            app.new_run()
            app.run.relics = ["chosen_bloom"]
            app.goto("round")
            app.run.plots[0] = Plot("daisy")
            app.handle_click((248, 49))
            self.assertTrue(app.scene.choose_mode)
            x, y, w, h = plot_rect(0)
            app.handle_click((x + w // 2, y + h // 2))
            self.assertTrue(app.run.is_chosen(0))
            app.run.start_timer()
            app.run.plots[0].progress = data.PLANTS["daisy"]["grow"]
            app.handle_click((x + w // 2, y + h // 2))
            self.assertEqual(app.run.counters["harvest"], 1)
            self.assertEqual(app.run.plots[0].progress, 0)
            app.scene.draw(app.canvas)
            app.run.perks["relics"] = 3
            app.run.enter_shop()
            app.goto("shop")
            self.assertEqual(len(app.scene.buy_buttons), 4)
            self.assertEqual(len(app.scene.sell_buttons), 6)
            app.run.money = 1000000
            app.scene.refresh()
            fourth = app.scene.buy_buttons[3]
            rid = app.run.shop_offers[3]
            app.handle_click((fourth.x + 2, fourth.y + 2))
            self.assertIn(rid, app.run.relics)
            app.scene.draw(app.canvas)
            app.goto("shelf")
            app.scene.draw(app.canvas)

    def test_long_hud_labels_fit_the_canvas(self):
        from . import gfx
        from .settings import CANVAS_W

        for tid, twist in data.TWISTS.items():
            with self.subTest(twist=tid):
                self.assertTrue(twist.get("short"))
                self.assertLessEqual(gfx.text_width(twist["short"]), CANVAS_W - 10)
        for rid, relic in data.RELICS.items():
            with self.subTest(relic=rid):
                self.assertLessEqual(gfx.text_width(gfx.fit_text(relic["name"], 68)), 68)

class CellarPlotBuyabilityTests(unittest.TestCase):
    def test_cellar_plots_unlock_for_purchase_after_12_garden_plots_and_persist(self):
        from .settings import CELLAR_PLOTS, MAX_PLOTS
        run = Run(seed=7)
        run.money = 10**12

        while len(run.plots) < MAX_PLOTS:
            self.assertFalse(run.next_plot_is_cellar())
            self.assertTrue(run.buy_plot())
        self.assertEqual(len(run.plots), MAX_PLOTS)
        self.assertEqual(len(run.cellar_plots), CELLAR_PLOTS)
        self.assertTrue(run.can_buy_plot())
        self.assertTrue(run.next_plot_is_cellar())

        while len(run.cellar_plots) < MAX_PLOTS:
            self.assertTrue(run.buy_plot())
        self.assertTrue(run.cellar_unlocked)
        self.assertEqual(len(run.cellar_plots), MAX_PLOTS)
        self.assertFalse(run.can_buy_plot())
        self.assertFalse(run.buy_plot())

        restored = Run.from_dict(run.to_dict())
        self.assertEqual(len(restored.plots), MAX_PLOTS)
        self.assertEqual(len(restored.cellar_plots), MAX_PLOTS)
        self.assertTrue(restored.cellar_unlocked)

    def test_shop_scene_offers_cellar_plots_after_garden_is_full(self):
        from .app import App
        from .settings import MAX_PLOTS
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"BLOOM_SAVE_DIR": tmp}):
            app = App()
            app.new_run()
            run = app.run
            run.money = 10**12
            run.plots = [Plot() for _ in range(MAX_PLOTS - 1)]
            run.enter_shop()
            app.goto("shop")
            self.assertIn("PLOT (11/12)", app.scene.plot_btn.label)

            btn = app.scene.plot_btn
            app.handle_click((btn.x + 4, btn.y + 4))
            self.assertEqual(len(run.plots), MAX_PLOTS)
            self.assertIn("CELLAR (4/12)", app.scene.plot_btn.label)
            self.assertTrue(app.scene.plot_btn.enabled)

            app.handle_click((btn.x + 4, btn.y + 4))
            self.assertEqual(len(run.cellar_plots), 5)
            self.assertEqual(app.scene.msg, "NEW CELLAR PLOT!")
            self.assertIn("CELLAR (5/12)", app.scene.plot_btn.label)


class HeirloomArtworkTests(unittest.TestCase):
    def test_every_heirloom_has_distinct_12x12_artwork_and_renders_on_shelf_and_pause(self):
        from . import gfx
        from .app import App
        from .sprites_data import GRIDS, PALETTE

        seen_art = set()
        for key in data.PERK_ORDER:
            perk = data.PERKS[key]
            art_id = perk["art"]
            self.assertIn(art_id, GRIDS)
            self.assertNotIn(art_id, seen_art)
            seen_art.add(art_id)
            rows = GRIDS[art_id]
            self.assertEqual(len(rows), 12)
            self.assertTrue(all(len(row) == 12 for row in rows))
            self.assertTrue(set("".join(rows)) <= set(PALETTE) | {"."})
            self.assertTrue(perk.get("lore"))
            self.assertEqual(gfx.sprite(art_id, 1).get_size(), (12, 12))

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"BLOOM_SAVE_DIR": tmp}):
            app = App()
            app.profile["heirlooms"] = 50
            app.profile["perks"] = {"cash": 2, "plots": 1, "relics": 1}
            app.goto("shelf")
            app.scene.update(0.5)
            app.mouse = (40, app.scene.ROW_Y + 6)
            app.scene.draw(app.canvas)
            self.assertEqual(len(data.PERK_ORDER), 8)
            self.assertEqual(app.scene.pages, 2)
            self.assertEqual(app.scene.visible_keys(), data.PERK_ORDER[:5])
            app.scene.set_page(1)
            self.assertEqual(app.scene.visible_keys(), data.PERK_ORDER[5:])
            app.scene.draw(app.canvas)

            app.new_run()
            app.goto("round")
            app.open_pause()
            self.assertEqual(app.pause_modal.heirloom_pages, 2)
            self.assertEqual(app.pause_modal.visible_heirlooms(), data.PERK_ORDER[:5])
            app.pause_modal.on_wheel(-1)
            self.assertEqual(app.pause_modal.visible_heirlooms(), data.PERK_ORDER[5:])
            app.pause_modal.draw(app.canvas, (180, 75))


class ShovelSpriteAndCursorTests(unittest.TestCase):
    def test_shovel_sprite_and_cursor_switch_in_shovel_mode(self):
        import pygame
        from . import gfx
        from .app import App
        from .sprites_data import GRIDS

        shovel_rows = GRIDS["shovel"]
        self.assertEqual((len(shovel_rows[0]), len(shovel_rows)), (12, 12))
        chars = set("".join(shovel_rows))
        self.assertTrue({"w", "d", "D", "b", "B"} <= chars)
        self.assertNotEqual(shovel_rows[11][0], ".")

        s_normal = pygame.Surface((40, 40), pygame.SRCALPHA)
        s_shovel = pygame.Surface((40, 40), pygame.SRCALPHA)
        gfx.draw_cursor(s_normal, (16, 20), "cursor")
        gfx.draw_cursor(s_shovel, (16, 20), "shovel")
        self.assertNotEqual(pygame.image.tobytes(s_normal, "RGBA"), pygame.image.tobytes(s_shovel, "RGBA"))
        self.assertGreater(s_shovel.get_at((16, 20)).a, 0)

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"BLOOM_SAVE_DIR": tmp}):
            app = App()
            app.new_run()
            app.goto("round")
            self.assertEqual(app.cursor_kind(), "cursor")
            app.scene.toggle_shovel()
            self.assertTrue(app.scene.shovel_mode)
            self.assertEqual(app.cursor_kind(), "shovel")
            app.open_pause()
            self.assertEqual(app.cursor_kind(), "cursor")


class PlantSpriteAnimationTests(unittest.TestCase):
    def test_family_styles_and_animated_frames_move_cleanly(self):
        import pygame
        from . import gfx

        self.assertEqual(gfx.plant_anim_style("daisy", data.PLANTS["daisy"], "daisy"), "flower")
        self.assertEqual(gfx.plant_anim_style("venus_flytrap", data.PLANTS["venus_flytrap"], "venus_flytrap"), "carnivore")
        self.assertEqual(gfx.plant_anim_style("mycelium", data.PLANTS["mycelium"], "mycelium"), "mushroom")
        self.assertEqual(gfx.plant_anim_style("wheat", data.PLANTS["wheat"], "wheat"), "reed")
        self.assertEqual(gfx.plant_anim_style("cactus", data.PLANTS["cactus"], "cactus"), "cactus")
        self.assertEqual(gfx.plant_anim_style("pumpkin", data.PLANTS["pumpkin"], "pumpkin"), "crop")
        self.assertEqual(gfx.plant_anim_style("daisy", data.PLANTS["daisy"], "seed"), "seed")

        for sid in ("daisy", "venus_flytrap", "mycelium", "wheat", "pumpkin"):
            sp = data.PLANTS[sid]
            style = gfx.plant_anim_style(sid, sp, sid)
            frames = set()
            for step in range(8):
                surf = pygame.Surface((36, 36), pygame.SRCALPHA)
                anim = gfx.plant_anim(0.15 + step * 0.22, index=0, style=style, started=True, ripe=True, speed=1.3)
                gfx.draw_sprite(surf, sid, 6, 6, 2, sp.get("subs"), anim=anim)
                frames.add(pygame.image.tobytes(surf, "RGBA"))
            self.assertGreater(len(frames), 1, sid)


class CrittersAndFoliageTests(unittest.TestCase):
    def test_critter_progression_from_insects_to_woodland_to_aliens(self):
        from . import ambient

        r1 = ambient.choose_critter_roster(1, seed=3, cellar=False)
        self.assertTrue(r1)
        self.assertTrue(all(ambient.CRITTER_SPECIES[c]["tier"] == "insect" for c in r1))

        r24 = ambient.choose_critter_roster(24, seed=3, cellar=False)
        self.assertIn("mouse", r24)
        self.assertIn("rabbit", r24)

        r100 = ambient.choose_critter_roster(100, seed=3, cellar=False)
        self.assertIn("alien", r100)
        self.assertIn("ufo", r100)
        self.assertIn("void", r100)

    def test_seasonal_foliage_and_weather_stay_below_topbar(self):
        import pygame
        from . import ambient
        from .round import plot_rect

        rects = [plot_rect(i) for i in range(4)]
        for rnd, twist_name, cellar in (
            (1, "rain", False),
            (10, "drought", False),
            (18, "gale", False),
            (26, "frost", False),
            (100, "eclipse", False),
            (24, "none", True),
        ):
            run = Run(seed=9)
            run.round = rnd
            run.twist_id = lambda _r=None, tw=twist_name: tw
            amb = ambient.GardenAmbient(run)
            for _ in range(10):
                amb.update(0.12, run, cellar=cellar)
            surf = pygame.Surface((320, 180))
            surf.fill((0, 0, 0))
            amb.draw_foliage(surf, run, cellar=cellar, plot_rects=rects)
            amb.draw_foreground(surf, run, cellar=cellar)

            # Topbar region y=0..13 must remain completely untouched.
            top_lit = sum(
                1 for y in range(14) for x in range(320)
                if surf.get_at((x, y))[:3] != (0, 0, 0)
            )
            self.assertEqual(top_lit, 0)
            board_lit = sum(
                1 for y in range(32, 148) for x in range(244)
                if surf.get_at((x, y))[:3] != (0, 0, 0)
            )
            self.assertGreater(board_lit, 20)


class RoadmapBossTests(unittest.TestCase):
    def pinned(self, twist, round_number=9):
        run = Run(seed=17)
        run.round = round_number
        run.twist_id = lambda _rnd=None, value=twist: value
        run.begin_round()
        run.start_timer()
        run.time_total = run.time_left = 60.0
        return run

    def test_queen_bee_only_allows_honey_plants_to_work(self):
        run = self.pinned("queen_bee", round_number=36)
        run.plots = [Plot("daisy"), Plot("tomato")]
        run.update(2.0)
        self.assertGreater(run.plots[0].progress, 0.0)
        self.assertEqual(run.plots[1].progress, 0.0)
        self.assertFalse(run.plant_disabled(0))
        self.assertTrue(run.plant_disabled(1))
        self.assertFalse(run.can_water(1))

    def test_autumn_ghost_swaps_and_restarts_two_plants(self):
        run = self.pinned("ghost", round_number=27)
        run.plots = [Plot("daisy", progress=2.0), Plot("tomato", progress=3.0)]
        run.update(5.0)
        self.assertEqual([p.species for p in run.plots], ["tomato", "daisy"])
        self.assertEqual([p.progress for p in run.plots], [0.0, 0.0])
        swaps = [event for event in run.events if event["kind"] == "ghost_swap"]
        self.assertEqual(len(swaps), 1)
        self.assertEqual({swaps[0]["plot"], swaps[0]["other_plot"]}, {0, 1})

    def test_ghosts_in_the_rotating_roster_are_autumn_only(self):
        run = Run(seed=1)
        ghost_rounds = [rnd for rnd in range(9, 9 * 41, 9) if run.twist_id(rnd) == "ghost"]
        self.assertTrue(ghost_rounds)
        self.assertTrue(all(data.season(rnd)["name"] == "Autumn" for rnd in ghost_rounds))
        self.assertIn("queen_bee", data.BOSS_TWISTS)

        # The restriction is metadata-driven rather than an accidental result
        # of the current roster order.
        with patch.object(data, "BOSS_TWISTS", ["ghost", "crow_swarm"]):
            self.assertEqual(run.twist_id(9), "crow_swarm")
            self.assertEqual(run.twist_id(27), "ghost")

    def test_first_round_is_always_fair_weather(self):
        self.assertTrue(all(Run(seed=seed).twist_id(1) == "none" for seed in range(50)))


class RoadmapAmbientTests(unittest.TestCase):
    def test_critter_cap_and_offscreen_visits(self):
        import random
        from . import ambient

        for rnd in (1, 18, 24, 45, 100, 999):
            self.assertLessEqual(ambient.target_critter_count(rnd), ambient.MAX_ONSCREEN_CRITTERS)
            self.assertLessEqual(len(ambient.choose_critter_roster(rnd, seed=4)), 3)

        critter = ambient.Critter("ant", random.Random(2))
        critter.axis = "x"
        critter.x = float(ambient.BOARD_LEFT)
        critter.y = float(ambient.LANE_YS[1])
        critter.dir = -1.0
        critter.leaving = True
        critter.pause = 0.0
        critter.update(2.0, random.Random(3))
        self.assertLess(critter.x, ambient.BOARD_LEFT)
        self.assertTrue(critter.offscreen)
        self.assertGreater(critter.away, 0.0)

    def test_surface_lanes_have_no_scattered_foliage(self):
        import pygame
        from . import ambient

        run = Run(seed=3)
        manager = ambient.GardenAmbient(run)
        surf = pygame.Surface((320, 180))
        surf.fill((0, 0, 0))
        manager.draw_foliage(surf, run, cellar=False, plot_rects=[(4, 36, 56, 34)])
        self.assertEqual(
            sum(surf.get_at((x, y))[:3] != (0, 0, 0) for y in range(180) for x in range(320)),
            0,
        )

    def test_each_season_has_dedicated_topbar_art(self):
        from .sprites_data import GRIDS

        arts = [season["art"] for season in data.SEASONS]
        self.assertEqual(len(set(arts)), 4)
        self.assertTrue(all(art in GRIDS for art in arts))


class GardenIndexTests(unittest.TestCase):
    def make_scene(self):
        from .index import IndexScene

        class AppStub:
            profile = {"perks": {}, "harvested": {}, "heirlooms": 0}
            run = None
            mouse = (-1, -1)

            def goto(self, _name):
                pass

        scene = IndexScene(AppStub())
        scene.on_enter()
        return scene

    def test_garden_index_has_two_top_sections_and_nested_subsections(self):
        from .index import CATEGORIES, SECTIONS, UPGRADE_SUBSECTIONS

        scene = self.make_scene()
        self.assertEqual(SECTIONS, [("plants", "PLANTS"), ("upgrades", "UPGRADES")])
        self.assertEqual(scene.section, "plants")
        self.assertEqual(scene.subsections(), CATEGORIES)
        self.assertEqual(len(scene.section_buttons), 2)
        self.assertEqual(len(scene.subsection_buttons), len(CATEGORIES))

        scene.set_section("upgrades")
        self.assertEqual(scene.section, "upgrades")
        self.assertEqual(scene.subsections(), UPGRADE_SUBSECTIONS)
        self.assertEqual(
            [sid for sid, _label in scene.subsections()],
            ["relics", "heirlooms"],
        )
        self.assertEqual(len(scene.subsection_buttons), 2)

    def test_upgrade_subsections_contain_every_relic_and_heirloom(self):
        scene = self.make_scene()
        scene.set_section("upgrades")
        scene.set_subsection("relics")
        self.assertEqual(scene.entry_type, "relics")
        self.assertEqual(scene.entries(), data.RELIC_ORDER)
        scene.set_subsection("heirlooms")
        self.assertEqual(scene.entry_type, "heirlooms")
        self.assertEqual(scene.entries(), data.PERK_ORDER)


class SeasonTopbarTests(unittest.TestCase):
    """The run topbar is tinted by the season the round falls in."""

    def test_topbar_is_tinted_per_season(self):
        import pygame
        from .scene import draw_topbar

        surf = pygame.Surface((320, 180))
        fills, trims = [], []
        for rnd in (1, 10, 19, 28):
            run = Run(seed=1)
            run.round = rnd
            draw_topbar(surf, run)
            fills.append(tuple(surf.get_at((2, 2)))[:3])
            trims.append(tuple(surf.get_at((160, 13)))[:3])
        self.assertEqual(len(set(fills)), 4)
        self.assertEqual(len(set(trims)), 4)
        for rnd, fill, trim in zip((1, 10, 19, 28), fills, trims):
            season = data.season(rnd)
            self.assertEqual(fill, season["bar"])
            self.assertEqual(trim, season["trim"])

    def test_every_season_declares_a_dark_bar_for_light_text(self):
        for season in data.SEASONS:
            with self.subTest(season=season["name"]):
                bar, trim = season["bar"], season["trim"]
                self.assertLess(max(bar), 90)          # dark enough behind TEXT ink
                self.assertLess(sum(bar), 180)
                self.assertGreater(max(trim), 80)      # the rule still reads as a colour
                self.assertNotEqual(bar, trim)

    def test_topbar_fill_changes_when_the_season_turns_over(self):
        import pygame
        from .scene import draw_topbar

        surf = pygame.Surface((320, 180))
        run = Run(seed=1)
        run.round = 9
        draw_topbar(surf, run)
        last_spring = tuple(surf.get_at((2, 2)))[:3]
        run.round = 10
        draw_topbar(surf, run)
        self.assertNotEqual(tuple(surf.get_at((2, 2)))[:3], last_spring)


class CrowWeightingTests(unittest.TestCase):
    """Crazy Crows roll a weighted victim: mutants are a less appealing meal."""

    def test_twist_carries_the_mutant_weight(self):
        twist = data.TWISTS["crow_swarm"]
        self.assertAlmostEqual(twist["crow_mutant_weight"], 0.8)
        self.assertIn("mutant", twist["desc"].lower())

    def test_mutants_are_picked_less_often_than_plain_crops(self):
        from collections import Counter

        run = Run(seed=7)
        run.round = 9
        run.begin_round()
        run.plots = [Plot("sunflower_gold"), Plot("daisy"), Plot("daisy")]
        picks = Counter(run.crow_pick([0, 1, 2]) for _ in range(4000))
        mutant_share = picks[0] / 4000
        self.assertLess(mutant_share, 1 / 3)
        self.assertAlmostEqual(mutant_share, 0.8 / 2.8, delta=0.03)
        self.assertGreater(picks[1] + picks[2], picks[0])

    def test_a_zero_weight_spares_mutants_entirely(self):
        run = Run(seed=7)
        run.round = 9
        run.begin_round()
        run.plots = [Plot("sunflower_gold"), Plot("daisy")]
        twist = dict(data.TWISTS["crow_swarm"], crow_mutant_weight=0.0)
        self.assertEqual({run.crow_pick([0, 1], twist) for _ in range(200)}, {1})

    def test_crow_still_eats_a_mixed_garden_all_round(self):
        run = Run(seed=3)
        run.round = 9
        run.begin_round()
        run.started = True
        run.time_total = run.time_left = 24.0
        run.plots = [Plot("sunflower_gold")] + [Plot("daisy") for _ in range(7)]
        eaten = []
        for _ in range(24):
            run.update(1.0)
            eaten.extend(ev["name"] for ev in run.events if ev["kind"] == "eaten")
            run.events.clear()
            run.plots = [Plot("sunflower_gold")] + [Plot("daisy") for _ in range(7)]
        self.assertEqual(len(eaten), 4)          # one every 6s
        self.assertIn("Daisy", eaten)


class SeedSellingTests(unittest.TestCase):
    """Unplanted seeds can be sold back for a slice of the plant's sale value."""

    def make_run(self):
        run = Run(seed=1)
        run.seeds = {"daisy": 3, "orchid": 2}
        return run

    def test_price_tracks_the_plants_end_of_round_sale_value(self):
        run = self.make_run()
        self.assertEqual(run.seed_price("daisy"), max(1, int(data.PLANTS["daisy"]["sell"] * 0.25)))
        self.assertEqual(run.seed_price("orchid"), int(data.PLANTS["orchid"]["sell"] * 0.25))
        self.assertGreater(run.seed_price("orchid"), run.seed_price("daisy"))
        self.assertGreaterEqual(run.seed_price("daisy"), 1)
        self.assertEqual(run.seed_price("not_a_plant"), 0)

    def test_sell_one_then_sell_the_rest(self):
        run = self.make_run()
        unit = run.seed_price("daisy")
        money = run.money
        ok, msg, refund = run.sell_seed("daisy")
        self.assertTrue(ok)
        self.assertEqual(refund, unit)
        self.assertEqual(run.seeds["daisy"], 2)
        self.assertEqual(run.money, money + unit)
        self.assertIn("Daisy", msg)

        ok, _msg, refund = run.sell_seed("daisy", 99)      # clamped to what you own
        self.assertTrue(ok)
        self.assertEqual(refund, unit * 2)
        self.assertNotIn("daisy", run.seeds)
        self.assertEqual(run.money, money + unit * 3)

    def test_cannot_sell_seeds_you_do_not_own(self):
        run = self.make_run()
        money = run.money
        ok, _, refund = run.sell_seed("tomato")
        self.assertFalse(ok)
        self.assertEqual(refund, 0)
        ok, _, refund = run.sell_seed("not_a_plant")
        self.assertFalse(ok)
        self.assertEqual(run.money, money)

    def test_a_seed_is_never_worth_more_than_growing_it(self):
        run = self.make_run()
        for sid, sp in data.PLANTS.items():
            with self.subTest(plant=sid):
                self.assertLessEqual(run.seed_price(sid), sp["sell"])
                self.assertGreaterEqual(run.seed_price(sid), 1)

    def test_selling_does_not_touch_planted_crops(self):
        run = self.make_run()
        run.begin_round()
        run.plots[0] = Plot("daisy")
        run.sell_seed("daisy", 3)
        self.assertEqual(run.plots[0].species, "daisy")


class PackSeedSellSceneTests(unittest.TestCase):
    """Seed resale lives on the packs screen: pick a shelf tile, sell one or all."""

    def make_scene(self):
        from types import SimpleNamespace
        from importlib import import_module

        toasts = []
        app = SimpleNamespace(
            run=Run(seed=1), mouse=(-1, -1),
            toast=lambda text, *a: toasts.append(text),
            save_run=lambda: None,
            toasts=toasts,
        )
        PacksScene = import_module(".packs", __package__).PacksScene
        scene = PacksScene(app)
        scene.on_enter()
        return scene, app

    def test_sell_strip_follows_the_highlighted_seed(self):
        scene, _app = self.make_scene()
        run = scene.run
        run.seeds["daisy"] = 3
        scene.pick_seed("daisy")
        scene._sync_sell_buttons()
        self.assertTrue(scene.sell_one_btn.enabled)
        self.assertTrue(scene.sell_all_btn.enabled)
        self.assertIn("$" + str(run.seed_price("daisy")), scene.sell_one_btn.label)

        scene.seed_selected = None          # nothing picked
        scene._sync_sell_buttons()
        self.assertFalse(scene.sell_one_btn.enabled)
        self.assertFalse(scene.sell_all_btn.enabled)
        self.assertEqual(scene.sell_one_btn.label, "SELL 1")

    def test_sell_strip_sells_one_then_the_whole_stack(self):
        scene, app = self.make_scene()
        run = scene.run
        run.seeds = {"daisy": 3}
        money = run.money
        unit = run.seed_price("daisy")

        scene.pick_seed("daisy")
        scene._sync_sell_buttons()
        scene.sell_one()
        self.assertEqual(run.seeds["daisy"], 2)
        self.assertEqual(run.money, money + unit)

        scene._sync_sell_buttons()
        scene.sell_all()
        self.assertNotIn("daisy", run.seeds)
        self.assertEqual(run.money, money + unit * 3)
        self.assertIsNone(scene.seed_selected)
        self.assertTrue(app.toasts)

    def test_clicking_a_shelf_tile_picks_that_seed(self):
        scene, _app = self.make_scene()
        sid = data.PLANT_ORDER[0]
        scene.run.seeds[sid] = 2
        x, y, w, h = scene.seed_rect(0)
        self.assertTrue(scene.on_click((x + w // 2, y + h // 2)))
        self.assertEqual(scene.seed_selected, sid)

    def test_selling_without_a_pick_says_so(self):
        scene, app = self.make_scene()
        scene.sell_one()
        self.assertTrue(any("PICK A SEED" in text for text in app.toasts))
        self.assertEqual(scene.run.money, Run(seed=1).money)

    def test_sell_strip_buttons_sit_inside_the_seed_panel(self):
        import pygame
        from .packs import SEED_BOX, SELL_ALL_BTN, SELL_ONE_BTN

        scene, _app = self.make_scene()
        scene.run.seeds["daisy"] = 2
        scene.pick_seed("daisy")
        pygame.init()
        surf1 = pygame.Surface((320, 180))
        scene.draw(surf1)
        for rect in (SELL_ONE_BTN, SELL_ALL_BTN):
            x, y, w, h = rect
            self.assertGreaterEqual(x, SEED_BOX[0])
            self.assertLessEqual(x + w, SEED_BOX[0] + SEED_BOX[2])
            self.assertLessEqual(y + h, SEED_BOX[1] + SEED_BOX[3],
                                 "the sell strip must not run off the seed panel")
            inside = {tuple(surf1.get_at((px, py)))[:3]
                      for py in range(y + 2, y + h - 2) for px in range(x + 2, x + w - 2, 7)}
            self.assertGreater(len(inside), 1)


class ProjectedSaleTests(unittest.TestCase):
    def test_projected_sale_matches_end_round_across_plots_cellar_and_hazards(self):
        run = Run(seed=19)
        run.round = 4
        run.begin_round()
        run.cellar_unlocked = True
        run.plots[0] = Plot("pumpkin", progress=data.PLANTS["pumpkin"]["grow"] * 0.5)
        run.plots[1] = Plot("daisy", progress=data.PLANTS["daisy"]["grow"], sick=True)
        run.plots[2] = Plot("tomato", progress=data.PLANTS["tomato"]["grow"] * 0.8, aphids=True)
        run.plots[3] = Plot("sunflower", progress=data.PLANTS["sunflower"]["grow"] * 0.6, starlit=True)
        run.cellar_plots[0] = Plot("brown_mushroom", progress=data.PLANTS["brown_mushroom"]["grow"])

        expected = run.projected_sale()
        self.assertGreater(expected, 0)
        summary = run.end_round()
        self.assertEqual(summary["sale"], expected)

    def test_projected_sale_includes_compost_heap_and_stock_market(self):
        run = Run(seed=5)
        run.relics = ["compost", "stock_market"]
        run.begin_round()
        run.plots[0] = Plot("pumpkin", progress=data.PLANTS["pumpkin"]["grow"])
        run.plots[1] = Plot("daisy", progress=data.PLANTS["daisy"]["grow"])
        run.start_timer()
        run.stock_species = "pumpkin"

        # Outside final 10s: Stock Market applies, Compost Heap does not yet.
        run.time_left = 25.0
        sale_mid, compost_mid, stock_mid = run.projected_sale_info()
        self.assertFalse(compost_mid)
        self.assertEqual(stock_mid, "pumpkin")
        self.assertEqual(sale_mid, data.PLANTS["pumpkin"]["sell"] * 2 + data.PLANTS["daisy"]["sell"])

        # Inside final 10s: both Compost Heap (x2) and Stock Market (x2) stack and match end_round.
        run.time_left = 8.0
        sale_late, compost_late, stock_late = run.projected_sale_info()
        self.assertTrue(compost_late)
        self.assertEqual(stock_late, "pumpkin")
        self.assertEqual(sale_late, sale_mid * 2)
        summary = run.end_round()
        self.assertEqual(summary["sale"], sale_late)

    def test_end_early_popup_freezes_round_and_renders_sale_projection(self):
        import os
        import tempfile
        import pygame
        from . import gfx
        from .app import App

        old = os.environ.get("BLOOM_SAVE_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOOM_SAVE_DIR"] = tmp
            try:
                pygame.init()
                app = App()
                app.new_run(seed=11)
                app.dialogue_modal = None
                app.run.relics = ["compost", "stock_market"]
                app.goto("round")
                app.dialogue_modal = None
                app.run.plots[0] = Plot("pumpkin", progress=data.PLANTS["pumpkin"]["grow"])
                app.run.start_timer()
                app.run.stock_species = "pumpkin"
                app.run.time_left = 5.0

                # Even with confirmations turned off, END EARLY opens the frozen projection popup.
                app.settings_cfg["confirmations"] = False
                app.scene.toggle_clock()
                self.assertIsNotNone(app.confirm_modal)
                self.assertFalse(app.run.finished)

                # While the popup is open, ticking does not advance the round or change the number.
                frozen_time = app.run.time_left
                app.tick(0.5)
                self.assertEqual(app.run.time_left, frozen_time)

                drawn = []
                orig_dt = gfx.draw_text

                def spy_dt(surf, text, x, y, *args, **kwargs):
                    drawn.append((str(text), x, y))
                    return orig_dt(surf, text, x, y, *args, **kwargs)

                gfx.draw_text = spy_dt
                try:
                    surf = pygame.Surface((320, 180))
                    app.scene.draw(surf)
                    self.assertFalse(any(t.startswith("SALE NOW:") for t, _x, _y in drawn), drawn)
                    drawn.clear()
                    app.confirm_modal.draw(surf, (-1, -1))
                finally:
                    gfx.draw_text = orig_dt

                modal_blob = " | ".join(t for t, _x, _y in drawn)
                expected_sale = app.run.projected_sale()
                self.assertIn("SALE IF ENDED NOW: +$%d" % expected_sale, modal_blob)
                self.assertIn("COMPOST HEAP", modal_blob)
                self.assertIn("STOCK MARKET", modal_blob)
                self.assertIn("PROJECTED CASH:", modal_blob)

                # Confirming ends the round and liquidates for the exact projected sale.
                app.handle_key(pygame.K_RETURN)
                self.assertIsNone(app.confirm_modal)
                self.assertTrue(app.run.finished)
                summary = app.run.end_round()
                self.assertEqual(summary["sale"], expected_sale)
            finally:
                if old is None:
                    os.environ.pop("BLOOM_SAVE_DIR", None)
                else:
                    os.environ["BLOOM_SAVE_DIR"] = old


class SeasonalRulesTests(unittest.TestCase):
    def test_spring_boosts_mutation_chance(self):
        spring = Run(seed=1)
        spring.round = 1
        summer = Run(seed=1)
        summer.round = 10
        self.assertEqual(spring.season_name(), "Spring")
        self.assertEqual(summer.season_name(), "Summer")
        self.assertAlmostEqual(spring.mutation_chance() - summer.mutation_chance(), 0.10)

    def test_summer_dries_water_faster_and_boosts_market_day_odds(self):
        spring = Run(seed=3)
        spring.round = 1
        spring.twist_id = lambda _r=None: "none"
        spring.begin_round()
        spring.plots[0] = Plot("daisy")
        spring.start_timer()
        spring.water(0)
        spring.update(4.0)

        summer = Run(seed=3)
        summer.round = 10
        summer.twist_id = lambda _r=None: "none"
        summer.begin_round()
        summer.plots[0] = Plot("daisy")
        summer.start_timer()
        summer.water(0)
        summer.update(4.0)

        # After 4s, Summer evaporates 4 / 0.75 = 5.333s vs Spring's 4.0s.
        self.assertLess(summer.plots[0].water_left, spring.plots[0].water_left)
        self.assertAlmostEqual(summer.water_dry_rate(), 1.0 / 0.75)

        summer_markets = sum(
            1 for s in range(1, 400)
            if Run(seed=s).twist_id(11) == "market"
        )
        spring_markets = sum(
            1 for s in range(1, 400)
            if Run(seed=s).twist_id(2) == "market"
        )
        self.assertGreater(summer_markets, spring_markets)

    def test_autumn_boosts_harvest_value_and_crossbreed_rate(self):
        spring = Run(seed=8)
        spring.round = 2
        spring.twist_id = lambda _r=None: "none"
        spring.plots[0] = Plot("pumpkin")

        autumn = Run(seed=8)
        autumn.round = 19
        autumn.twist_id = lambda _r=None: "none"
        autumn.plots[0] = Plot("pumpkin")

        self.assertEqual(autumn.season_name(), "Autumn")
        self.assertGreater(autumn.harvest_value(0), spring.harvest_value(0))
        self.assertAlmostEqual(autumn.season_factors()["crossbreed_mult"], 1.3)

        # Roll crossbreeding many times with a 0.20 base recipe: Autumn lands ~1.3x as often.
        def count_crosses(rnd):
            hits = 0
            for s in range(1, 500):
                r = Run(seed=s)
                r.round = rnd
                r.twist_id = lambda _r=None: "none"
                r.plots[0] = Plot("venus_flytrap")
                r.plots[1] = Plot("tomato")
                if r._roll_crossbreed(0) == "maneater_tomato":
                    hits += 1
            return hits

        self.assertGreater(count_crosses(19), count_crosses(2))

    def test_winter_slows_growth_extends_water_bans_frost_and_clamps_bounds(self):
        winter = Run(seed=12)
        winter.round = 28
        winter.twist_id = lambda _r=None: "none"
        self.assertEqual(winter.season_name(), "Winter")
        self.assertAlmostEqual(winter.growth_speed(), 0.90)

        spring = Run(seed=12)
        spring.round = 1
        spring.twist_id = lambda _r=None: "none"
        self.assertAlmostEqual(winter.water_time(), spring.water_time() * 1.5)

        # Frost never rolls in Winter (rounds 28..36), including quota rounds 30 & 33.
        for s in range(1, 500):
            r = Run(seed=s)
            for rnd in range(28, 37):
                self.assertNotEqual(r.twist_id(rnd), "frost")

        # Combined weather + season growth stays clamped in [0.5, 2.5].
        drought_winter = Run(seed=12)
        drought_winter.round = 28
        drought_winter.twist_id = lambda _r=None: "drought"
        self.assertGreaterEqual(drought_winter.growth_speed(), 0.5)


class ShareableAndDailySeedTests(unittest.TestCase):
    def test_parse_seed_and_daily_seed_are_deterministic(self):
        from .state import daily_seed_for, parse_seed

        self.assertIsNone(parse_seed(""))
        self.assertIsNone(parse_seed("   "))
        self.assertEqual(parse_seed("12345"), 12345)
        self.assertEqual(parse_seed("MARIGOLD"), parse_seed("marigold"))
        self.assertGreater(parse_seed("MARIGOLD"), 0)

        r1 = Run(seed="MARIGOLD")
        r2 = Run(seed="marigold")
        self.assertEqual(r1.seed, r2.seed)
        self.assertEqual(r1.seed_label, "MARIGOLD")
        r1.grant_round_packs()
        r2.grant_round_packs()
        self.assertEqual(r1.packs, r2.packs)
        self.assertEqual([r1.twist_id(k) for k in range(1, 15)],
                         [r2.twist_id(k) for k in range(1, 15)])

        d1 = daily_seed_for("2026-12-07")
        d2 = daily_seed_for("2026-12-07")
        d3 = daily_seed_for("2026-12-08")
        self.assertEqual(d1, d2)
        self.assertNotEqual(d1, d3)

    def test_daily_garden_ignores_perks_and_persists_best_result_defensively(self):
        import os
        import tempfile
        import pygame
        from .app import App

        old = os.environ.get("BLOOM_SAVE_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOOM_SAVE_DIR"] = tmp
            try:
                pygame.init()
                app = App()
                app.profile["perks"] = {"plots": 3, "yield": 5}
                app.start_daily_run("2026-12-07")
                self.assertEqual(app.run.daily_date, "2026-12-07")
                self.assertEqual(app.run.perks, {})
                self.assertEqual(len(app.run.plots), 4)

                # Simulate finishing the daily run and check profile["daily"].
                app.run.round = 9
                app.run.total_earned = 4200
                app.run.dead = True
                app.finish_run()
                rec = app.profile["daily"]["2026-12-07"]
                self.assertEqual(rec["best_round"], 9)
                self.assertEqual(rec["best_earned"], 4200)
                self.assertEqual(rec["attempts"], 1)

                # Corrupt/junky daily entries in profile.json are cleaned on load.
                raw = app.saves._read_json(app.saves.profile_path)
                raw["daily"]["bad-date"] = {"best_round": 99}
                raw["daily"]["2026-12-06"] = "not-a-dict"
                raw["daily"]["2026-12-07"]["best_round"] = -50
                app.saves.save_profile(raw)
                loaded = app.saves.load_profile()
                self.assertNotIn("bad-date", loaded["daily"])
                self.assertNotIn("2026-12-06", loaded["daily"])
                self.assertEqual(loaded["daily"]["2026-12-07"]["best_round"], 0)
            finally:
                if old is None:
                    os.environ.pop("BLOOM_SAVE_DIR", None)
                else:
                    os.environ["BLOOM_SAVE_DIR"] = old

    def test_seed_modal_and_seed_labels_render_on_title_packs_and_pause(self):
        import os
        import tempfile
        import pygame
        from . import gfx
        from .app import App

        old = os.environ.get("BLOOM_SAVE_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOOM_SAVE_DIR"] = tmp
            try:
                pygame.init()
                app = App()
                # Clicking NEW RUN on TitleScene opens SeedInputModal with only START and CANCEL.
                app.handle_click((app.scene.new_btn.x + 5, app.scene.new_btn.y + 5))
                self.assertIsNotNone(app.seed_modal)
                self.assertEqual([b.label for b in app.seed_modal.buttons], ["START", "CANCEL"])

                # Submitting while blank starts a random unseeded run.
                app.handle_click((app.seed_modal.start_btn.x + 5, app.seed_modal.start_btn.y + 5))
                self.assertIsNone(app.seed_modal)
                self.assertEqual(app.scene_name, "packs")
                self.assertEqual(app.run.seed_label, str(app.run.seed))

                # Typing a custom seed and pressing Enter starts a deterministic seeded run.
                app.saves.clear_run()
                app.run = None
                app.goto("title")
                app.handle_click((app.scene.new_btn.x + 5, app.scene.new_btn.y + 5))
                self.assertIsNotNone(app.seed_modal)
                for ch in "GARDEN7":
                    app.handle_key(getattr(pygame, "K_" + ch.lower(), pygame.K_7), ch)
                app.handle_key(pygame.K_RETURN)
                self.assertIsNone(app.seed_modal)
                self.assertEqual(app.scene_name, "packs")
                self.assertEqual(app.run.seed_label, "GARDEN7")

                # Close any tutorial modal and verify PacksScene + PauseModal render the seed.
                app.dialogue_modal = None
                drawn = []
                orig_dt = gfx.draw_text

                def spy_dt(surf, text, x, y, *args, **kwargs):
                    drawn.append(str(text))
                    return orig_dt(surf, text, x, y, *args, **kwargs)

                gfx.draw_text = spy_dt
                try:
                    surf = pygame.Surface((320, 180))
                    app.scene.draw(surf)
                    self.assertTrue(any("SEED: GARDEN7" in t for t in drawn), drawn)
                    drawn.clear()
                    app.open_pause()
                    app.pause_modal.draw(surf, (-1, -1))
                    self.assertTrue(any("GARDEN7" in t for t in drawn), drawn)
                finally:
                    gfx.draw_text = orig_dt
            finally:
                if old is None:
                    os.environ.pop("BLOOM_SAVE_DIR", None)
                else:
                    os.environ["BLOOM_SAVE_DIR"] = old

    def test_daily_save_reload_and_shelf_keep_daily_run_perk_free(self):
        import os
        import tempfile
        import pygame
        from .app import App

        old = os.environ.get("BLOOM_SAVE_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOOM_SAVE_DIR"] = tmp
            try:
                pygame.init()
                app = App()
                app.profile["heirlooms"] = 50
                app.profile["perks"] = {"cash": 1}
                app.start_daily_run("2026-12-07")
                self.assertEqual(app.run.perks, {})

                # Buying a perk on ShelfScene while a daily run is active upgrades
                # profile["perks"] without mutating the active daily run or wiping perks.
                app.goto("shelf")
                app.scene.buy("plots")
                self.assertEqual(app.profile["perks"]["plots"], 1)
                self.assertEqual(app.profile["perks"]["cash"], 1)
                self.assertEqual(app.run.perks, {})

                # Continuing the saved daily run keeps it perk-free and preserves daily_date.
                app.run = None
                app.continue_run()
                self.assertEqual(app.run.daily_date, "2026-12-07")
                self.assertEqual(app.run.perks, {})

                # Finishing the daily run keeps profile["perks"] intact.
                app.run.dead = True
                app.finish_run()
                self.assertEqual(app.profile["perks"]["plots"], 1)
                self.assertEqual(app.profile["perks"]["cash"], 1)
            finally:
                if old is None:
                    os.environ.pop("BLOOM_SAVE_DIR", None)
                else:
                    os.environ["BLOOM_SAVE_DIR"] = old

    def test_unicode_digits_and_invalid_calendar_dates_are_handled_safely(self):
        from .state import parse_seed

        # Non-ASCII digits hash cleanly instead of taking the ASCII integer fast-path.
        self.assertIsInstance(parse_seed("١٢٣"), int)
        self.assertGreater(parse_seed("١٢٣"), 0)

        # Invalid calendar dates in run.json are ignored rather than accepted as daily_date.
        bad = Run.from_dict({"seed": 42, "daily_date": "2026-99-99", "seed_label": "HELLO\nWORLD"})
        self.assertIsNone(bad.daily_date)
        self.assertEqual(bad.seed, 42)
        self.assertNotIn("\n", bad.seed_label)

    def test_end_early_popup_fits_all_lines_with_upkeep_weeds_and_long_species(self):
        import types
        import pygame
        from . import gfx
        from .overlays import ConfirmModal
        from .round import RoundScene

        pygame.init()
        run = Run(seed=3)
        run.relics = ["compost", "stock_market", "collector"]
        run.begin_round()
        run.plots = [
            Plot("queen_night", progress=1.0),
            Plot("devil_ivy", progress=1.0),
            Plot("daisy", progress=1.0),
            Plot("tomato", progress=1.0),
        ]
        run.plots[2].weed = True
        run.start_timer()
        run.stock_species = "queen_night"
        run.time_left = 6.0

        app = types.SimpleNamespace(run=run, mouse=(-1, -1), settings_cfg={})
        rs = RoundScene(app)
        details = rs.end_early_details()
        modal = ConfirmModal(
            app, "END ROUND EARLY?",
            "0:06 LEFT ON THE CLOCK. UNRIPE PLANTS SELL PARTIALLY.",
            lambda: None, confirm_label="END ROUND", details=details,
        )
        drawn = []
        orig_dt = gfx.draw_text

        def spy(s, text, x, y, color, scale=1, align="left", shadow=None):
            w = orig_dt(s, text, x, y, color, scale=scale, align=align, shadow=shadow)
            x0 = x - w // 2 if align == "center" else (x - w if align == "right" else x)
            drawn.append((str(text), x0, y, x0 + w, y + 5 * scale))
            return w

        gfx.draw_text = spy
        try:
            surf = pygame.Surface((320, 180))
            modal.draw(surf, (-1, -1))
        finally:
            gfx.draw_text = orig_dt

        bx, by, bw, bh = modal.box
        self.assertGreaterEqual(by, 0)
        self.assertLessEqual(by + bh, 180)
        for txt, x0, y0, x1, y1 in drawn:
            self.assertGreaterEqual(x0, bx, txt)
            self.assertLessEqual(x1, bx + bw, txt)
            if txt not in ("END ROUND", "CANCEL"):
                self.assertLessEqual(y1, modal.confirm_btn.y, txt)
        self.assertTrue(any("UPKEEP / WEEDS:" in t for t, *_ in drawn), drawn)

    def test_pause_and_gameover_new_run_open_seed_modal_and_daily_pause_notes_perks_off(self):
        import os
        import tempfile
        import pygame
        from . import gfx
        from .app import App

        old = os.environ.get("BLOOM_SAVE_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOOM_SAVE_DIR"] = tmp
            try:
                pygame.init()
                app = App()
                app.profile["perks"] = {"cash": 2}
                app.start_daily_run("2026-12-07")
                app.dialogue_modal = None
                app.open_pause()

                drawn = []
                orig_dt = gfx.draw_text

                def spy(surf, text, x, y, *args, **kwargs):
                    drawn.append(str(text))
                    return orig_dt(surf, text, x, y, *args, **kwargs)

                gfx.draw_text = spy
                try:
                    surf = pygame.Surface((320, 180))
                    app.pause_modal.draw(surf, (-1, -1))
                finally:
                    gfx.draw_text = orig_dt
                self.assertIn("DAILY: NO PERKS", drawn)
                self.assertIn("DAILY: PERKS OFF", drawn)

                # Clicking NEW RUN in PauseModal confirms, then opens SeedInputModal.
                app.pause_modal.new_run_clicked()
                self.assertIsNotNone(app.confirm_modal)
                app.confirm_modal._do_confirm()
                self.assertIsNotNone(app.seed_modal)
                for ch in "PAUSESEED":
                    app.seed_modal.on_key(getattr(pygame, "K_" + ch.lower()), ch)
                app.seed_modal.on_key(pygame.K_RETURN)
                self.assertIsNone(app.pause_modal)
                self.assertIsNone(app.seed_modal)
                self.assertEqual(app.run.seed_label, "PAUSESEED")
                self.assertIsNone(app.run.daily_date)

                # GameOverScene NEW RUN button also opens SeedInputModal.
                app.run.dead = True
                app.finish_run()
                app.goto("gameover")
                app.handle_click((app.scene.new_btn.x + 5, app.scene.new_btn.y + 5))
                self.assertIsNotNone(app.seed_modal)
            finally:
                if old is None:
                    os.environ.pop("BLOOM_SAVE_DIR", None)
                else:
                    os.environ["BLOOM_SAVE_DIR"] = old

    def test_topbar_season_rect_covers_wide_labels_and_round_sidebar_shows_effective_water_time(self):
        import types
        import pygame
        from . import gfx
        from .round import RoundScene
        from .scene import draw_topbar, draw_topbar_tooltip, topbar_season_rect

        pygame.init()
        surf = pygame.Surface((320, 180))

        # Season hover hit-box dynamically tracks the exact drawn width of label + season chip:
        # narrower than 88 on single-digit rounds (not bleeding into empty bar) and >88 on wide labels.
        run = Run(seed=9)
        run.round = 1
        draw_topbar(surf, run)
        narrow_rect = topbar_season_rect()
        self.assertLess(narrow_rect[2], 70)
        run.round = 1000
        draw_topbar(surf, run, label="ROUND 1000 DONE")
        rect = topbar_season_rect()
        self.assertGreater(rect[2], narrow_rect[2])
        self.assertGreater(rect[2], 88)

        drawn = []
        orig_dt = gfx.draw_text

        def spy(s, text, x, y, *args, **kwargs):
            drawn.append(str(text))
            return orig_dt(s, text, x, y, *args, **kwargs)

        gfx.draw_text = spy
        try:
            draw_topbar_tooltip(surf, (rect[2] - 2, 6), run)
            self.assertTrue(any(run.season()["name"].upper() in t for t in drawn), drawn)

            # Summer (round 10, calm weather: water_mult=0.9, dry_mult=1.25) shows real seconds (~7.2s).
            drawn.clear()
            srun = Run(seed=5)
            srun.round = 10
            srun.twist_id = lambda _rnd=None: "none"
            srun.begin_round()
            app = types.SimpleNamespace(run=srun, mouse=(-1, -1), settings_cfg={},
                                        toast=lambda *a, **k: None, goto=lambda *a, **k: None)
            rs = RoundScene(app)
            rs.on_enter()
            rs.draw(surf)
            expected = "WATER %gs" % round(srun.water_time() / srun.water_dry_rate(), 2)
            self.assertIn(expected, drawn)
        finally:
            gfx.draw_text = orig_dt

    def test_gfx_text_and_wrap_caches_evict_fifo_without_wiping_recent_entries(self):
        import pygame
        from . import gfx

        pygame.init()
        saved_text = dict(gfx._text_cache)
        saved_wrap = dict(gfx._wrap_cache)
        try:
            gfx._text_cache.clear()
            for i in range(gfx._TEXT_CACHE_MAX + 10):
                gfx._text_surface("LINE_%d" % i, (255, 255, 255), 1)
            self.assertEqual(len(gfx._text_cache), gfx._TEXT_CACHE_MAX)
            self.assertIn(("LINE_%d" % (gfx._TEXT_CACHE_MAX + 9), (255, 255, 255), 1), gfx._text_cache)
            self.assertNotIn(("LINE_0", (255, 255, 255), 1), gfx._text_cache)

            gfx._wrap_cache.clear()
            for i in range(gfx._WRAP_CACHE_MAX + 5):
                lines = gfx.wrap("WORD_%d EXTRA WORDS" % i, 80, 1)
                lines.append("MUTATED")
            self.assertEqual(len(gfx._wrap_cache), gfx._WRAP_CACHE_MAX)
            # Mutating a returned list must not corrupt the cached tuple.
            fresh = gfx.wrap("WORD_%d EXTRA WORDS" % (gfx._WRAP_CACHE_MAX + 4), 80, 1)
            self.assertNotIn("MUTATED", fresh)
        finally:
            gfx._text_cache.clear()
            gfx._text_cache.update(saved_text)
            gfx._wrap_cache.clear()
            gfx._wrap_cache.update(saved_wrap)



