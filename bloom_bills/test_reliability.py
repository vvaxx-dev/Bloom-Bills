"""Regression tests for persistence, recovery, and edge-case accounting."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame

from . import data
from .app import App
from .formatting import clock
from .save import SaveManager
from .state import Plot, Run
from .summary import SummaryScene


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"BLOOM_SAVE_DIR": self.tmp.name})
        self.env.start()
        self.saves = SaveManager()

    def tearDown(self):
        pygame.quit()
        self.env.stop()
        self.tmp.cleanup()

    def test_legacy_run_id_is_stable_and_new_ids_are_distinct(self):
        snapshot = Run(seed=7).to_dict()
        del snapshot["run_id"]
        self.assertEqual(Run.from_dict(snapshot).run_id, Run.from_dict(snapshot).run_id)
        self.assertNotEqual(Run(seed=7).run_id, Run(seed=7).run_id)

    def test_completed_run_is_not_credited_again_after_interrupted_clear(self):
        app = App()
        app.new_run()
        app.run.round = 5
        # Existing run.json is intentionally left in its pre-completion state.
        with patch.object(app.saves, "clear_run", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                app.finish_run()
        credited = app.saves.load_profile()
        self.assertEqual(credited["runs"], 1)
        self.assertGreater(credited["heirlooms"], 0)
        restarted = App()
        restarted.continue_run()
        self.assertIsNone(restarted.run)
        self.assertEqual(restarted.profile["runs"], 1)
        self.assertEqual(restarted.profile["heirlooms"], credited["heirlooms"])
        self.assertFalse(restarted.saves.run_path.exists())

    def test_interrupted_legacy_run_completion_is_idempotent(self):
        legacy = Run(seed=42).to_dict()
        legacy.pop("run_id")
        self.saves.save_run(legacy)
        app = App()
        app.continue_run()
        with patch.object(app.saves, "clear_run", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                app.finish_run()
        restarted = App()
        restarted.continue_run()
        self.assertEqual(restarted.profile["runs"], 1)
        self.assertIsNone(restarted.run)

    def test_failed_profile_write_keeps_run_and_does_not_credit_memory(self):
        app = App()
        app.new_run()
        with patch.object(app.saves, "save_profile", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                app.finish_run()
        self.assertIsNotNone(app.run)
        self.assertEqual(app.profile["runs"], 0)
        self.assertTrue(app.saves.run_path.exists())
        app.finish_run()
        self.assertEqual(app.profile["runs"], 1)

    def test_retry_after_failed_run_cleanup_does_not_double_credit(self):
        app = App()
        app.new_run()
        app.run.dead = True
        with patch.object(app.saves, "clear_run", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                app.finish_run()
        app.save_error = OSError("disk full")
        app.retry_saves()
        self.assertIsNone(app.save_error)
        self.assertIsNone(app.run)
        self.assertEqual(app.profile["runs"], 1)
        self.assertEqual(app.scene_name, "gameover")

    def test_failed_read_is_not_reclassified_as_corruption(self):
        self.saves.run_path.write_text('{}', encoding='utf-8')
        with patch.object(Path, 'read_text', side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):
                self.saves.load_run()
        self.assertTrue(self.saves.run_path.exists())
        self.assertFalse(self.saves.run_path.with_name('run.json.bak').exists())

    def test_corrupt_backups_never_overwrite_previous_backup(self):
        for contents in ('broken one', 'broken two'):
            self.saves.run_path.write_text(contents, encoding='utf-8')
            self.assertIsNone(self.saves.load_run())
        self.assertEqual((self.saves.folder / 'run.json.bak').read_text(), 'broken one')
        self.assertEqual((self.saves.folder / 'run.json.bak.1').read_text(), 'broken two')

    def test_bad_shapes_and_nonfinite_values_do_not_destroy_run(self):
        raw = Run(seed=1).to_dict()
        raw.update({'plots': None, 'cellar_plots': {}, 'packs': [{}, 'garden'],
                    'relics': [[]], 'stock_species': [], 'crossbreeds_found': [{}],
                    'money': float('inf'), 'seed': float('inf'),
                    'last_summary': {'sale': [], 'net': float('nan')},
                    'perks': {'cash': 1000000}})
        run = Run.from_dict(raw)
        self.assertEqual(run.money, 0)
        self.assertEqual(run.packs, ['garden'])
        self.assertEqual(run.last_summary['sale'], 0)
        self.assertEqual(run.last_summary['net'], 0)
        self.assertEqual(run.perks['cash'], data.PERKS['cash']['max'])
        self.assertEqual(len(run.plots), 4)

    def test_nonfinite_nested_unknown_fields_are_safe_to_save(self):
        self.saves.profile_path.write_text('{"future": {"value": NaN}}')
        profile = self.saves.load_profile()
        self.saves.save_profile(profile)
        self.assertIsNone(self.saves.load_profile()['future']['value'])
        raw = Run(seed=1).to_dict()
        raw['last_summary'] = {'future': [float('inf')]}
        self.saves.save_run(Run.from_dict(raw).to_dict())
        self.assertEqual(self.saves.load_run()['last_summary']['future'], [None])

    def test_nonfinite_rng_cache_is_discarded_before_next_save(self):
        raw = Run(seed=1).to_dict()
        raw['rng'][2] = float('nan')
        run = Run.from_dict(raw)
        self.saves.save_run(run.to_dict())
        self.assertIsNone(self.saves.load_run()['rng'][2])

    def test_unexpected_loader_error_never_replaces_the_run(self):
        app = App()
        app.new_run()
        original = app.saves.run_path.read_bytes()
        with patch('bloom_bills.app.Run.from_dict', side_effect=RuntimeError('bug')):
            with self.assertRaises(RuntimeError):
                app.continue_run()
        self.assertEqual(app.saves.run_path.read_bytes(), original)

    def test_profile_nonfinite_and_invalid_perks_are_sanitized(self):
        self.saves.profile_path.write_text(json.dumps({
            'heirlooms': float('inf'), 'perks': {'cash': 999999, 'unknown': 1},
            'harvested': {'daisy': float('nan')},
            'settings': {'confirmations': 'false', 'scale': float('inf')},
        }))
        profile = self.saves.load_profile()
        self.assertEqual(profile['heirlooms'], 0)
        self.assertEqual(profile['perks'], {'cash': data.PERKS['cash']['max']})
        self.assertEqual(profile['harvested'], {})
        self.assertTrue(profile['settings']['confirmations'])
        self.assertEqual(profile['settings']['scale'], 6)

    def test_failed_atomic_write_does_not_replace_previous_save(self):
        self.saves.save_run({'money': 10})
        with patch('bloom_bills.save.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.saves.save_run({'money': 20})
        self.assertEqual(self.saves.load_run(), {'money': 10})
        self.assertEqual(list(self.saves.folder.glob('*.tmp')), [])

    def test_main_loop_reports_io_error_without_discarding_run(self):
        app = App()
        app.new_run()
        calls = []
        def tick(_dt):
            calls.append(1)
            if len(calls) == 1:
                raise OSError('disk full')
            self.assertIsNotNone(app.save_error)
            self.assertIsNotNone(app.run)
            app.quit()
        with patch.object(app, 'tick', side_effect=tick):
            app.main_loop()
        self.assertEqual(len(calls), 2)

    def test_retry_restores_new_run_screen_after_save_failure(self):
        app = App()
        with patch.object(app.saves, 'save_run', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                app.new_run()
        app.save_error = OSError('disk full')
        app.retry_saves()
        self.assertIsNone(app.save_error)
        self.assertEqual(app.scene_name, 'packs')
        self.assertIsNotNone(app.saves.load_run())

    def test_retry_refreshes_summary_after_interrupted_bill_payment(self):
        app = App()
        app.new_run()
        app.run.round = 3
        app.run.money = 300
        app.after_round()
        with patch.object(app.saves, 'save_run', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                app.scene.pay_bill()
        app.save_error = OSError('disk full')
        app.retry_saves()
        self.assertIsNone(app.save_error)
        self.assertEqual(app.scene_name, 'summary')
        self.assertIsNone(app.scene.pay_btn)
        self.assertIsNotNone(app.scene.next_btn)

    def test_victory_choice_survives_paid_bill_reload(self):
        app = App()
        app.profile['tutorial_done'] = ['packs', 'round', 'shop']
        app.new_run()
        app.run.round = 24
        app.run.quotas_paid = 7
        app.run.money = data.bill_for_quota(8)
        app.after_round()
        app.scene.pay_bill()
        self.assertEqual(app.scene_name, 'victory')
        restarted = App()
        restarted.continue_run()
        self.assertEqual(restarted.scene_name, 'victory')
        restarted.scene.keep_farming()
        self.assertEqual(restarted.scene_name, 'shop')
        self.assertTrue(restarted.run.endless)

    def test_error_screen_and_retry_preserve_live_round(self):
        app = App()
        app.new_run()
        app.goto('round')
        app.run.plots[0] = Plot('daisy')
        app.save_error = OSError('disk full')
        app.tick(0.016)
        self.assertIsNotNone(app.save_error)
        app.retry_saves()
        self.assertIsNone(app.save_error)
        self.assertEqual(app.scene_name, 'round')
        self.assertEqual(app.run.plots[0].species, 'daisy')


class EconomyEdgeTests(unittest.TestCase):
    def test_paid_summary_remains_paid_after_reload(self):
        run = Run(seed=1)
        run.round = 3
        run.money = 300
        run.end_round()
        self.assertTrue(run.pay_pending_bill()[0])
        loaded = Run.from_dict(run.to_dict())
        self.assertEqual(loaded.pending_bill, 0)
        self.assertFalse(loaded.last_summary['pending_bill'])
        app = type('AppStub', (), {'run': loaded})()
        scene = SummaryScene(app)
        scene.on_enter()
        self.assertIsNone(scene.pay_btn)
        self.assertIsNotNone(scene.next_btn)

    def test_ledger_records_actual_charges_with_cash_floor(self):
        run = Run(seed=1)
        run.money = 2
        run.plots[0] = Plot(weed=True)
        summary = run.end_round()
        self.assertEqual(summary['weed_fee_assessed'], 6)
        self.assertEqual(summary['weed_fee'], 2)
        self.assertEqual(summary['net'], -2)
        self.assertEqual(run.money, 0)

    def test_net_equals_the_cash_change_when_charges_overshoot_the_wallet(self):
        # Both penalties assessed at round 2 exceed the wallet: upkeep is paid
        # first, lawn rent gets the remainder, and `net` must equal the actual
        # cash movement (harvest was already banked during the round).
        run = Run(seed=1)
        run.round = 2
        run.money = 5
        run.plots[0] = Plot(weed=True)                 # assessed 6 * 2 = 12
        run.plots[1] = Plot("devil_ivy", progress=0)   # assessed upkeep 60 * 2, sells $0
        before = run.money
        summary = run.end_round()
        self.assertGreater(summary["upkeep_assessed"] + summary["weed_fee_assessed"], before)
        self.assertEqual(summary["upkeep"], 5)          # the wallet paid upkeep first
        self.assertEqual(summary["weed_fee"], 0)        # and had nothing left for the lawn
        self.assertEqual(run.money, 0)
        self.assertEqual(summary["net"], run.money - before)

    def test_submillisecond_clock_is_not_zero(self):
        self.assertEqual(clock(0.00001), '0:01')
        self.assertEqual(clock(0), '0:00')

    def test_endless_bill_and_prices_do_not_overflow(self):
        self.assertEqual(data.bill_for_quota(400), 300 * 5 ** 7 * 6 ** 392)
        run = Run(seed=1)
        run.round = 1800
        run.rerolls = 1200
        self.assertGreater(run.pack_price('garden'), 0)
        self.assertGreater(run.relic_price(data.RELIC_ORDER[0]), 0)
        self.assertGreater(run.reroll_price(), 0)
        run.money = data.bill_for_quota(400)
        run.perks['cash'] = 1
        run.end_round()
        self.assertGreater(run.last_summary['interest'], 0)

    def test_save_sanitization_and_display_prefs_persistence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'BLOOM_SAVE_DIR': tmp}):
            saves = SaveManager()
            saves.profile_path.write_text(json.dumps({
                'settings': {'scale': True, 'borderless': False, 'fullscreen': True},
                'tutorial_done': ['packs', 'packs', 'shop'],
                'story_seen': ['haz-weeds', 'haz-weeds'],
            }), encoding='utf-8')
            profile = saves.load_profile()
            self.assertEqual(profile['settings']['scale'], 6)
            self.assertIs(profile['settings']['borderless'], False)
            self.assertIs(profile['settings']['fullscreen'], True)
            self.assertEqual(profile['tutorial_done'], ['packs', 'shop'])
            self.assertEqual(profile['story_seen'], ['haz-weeds'])

        with patch('bloom_bills.state.random.randrange', return_value=424242):
            self.assertEqual(Run(seed=True).seed, 424242)
        p = Plot.from_dict({
            'species': 'daisy', 'progress': -5, 'water_left': -1, 'water_cd': -2,
            'harvests': -3, 'fed': -4, 'gorged': -5, 'bloom': 0.2,
            'creep_cd': -1, 'mature_time': -6,
        })
        self.assertEqual(p.progress, 0.0)
        self.assertEqual(p.harvests, 0)
        self.assertEqual(p.bloom, 1.0)
        self.assertEqual(p.mature_time, 0.0)

        restored = Run.from_dict({
            'perks': {'insurance': 1},
            'insurance_used': True,
            'relics': ['green_thumb', 'green_thumb', 'beehive'],
            'shop_offers': ['clover', 'almanac', 'big_can', 'beehive', 'fertilizer'],
            'free_offer': 4,
            'story_beats': ['arc-1', 'arc-1'],
        })
        self.assertEqual(restored.relics, ['green_thumb', 'beehive'])
        self.assertEqual(len(restored.shop_offers), restored.relic_offer_slots())
        self.assertIsNone(restored.free_offer)
        self.assertEqual(restored.bill_waivers, 0)
        self.assertEqual(restored.story_beats, ['arc-1'])

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'BLOOM_SAVE_DIR': tmp}):
            try:
                app = App()
                app.toggle_borderless()
                self.assertIs(app.saves.load_profile()['settings']['borderless'], False)
                app.toggle_fullscreen()
                self.assertIs(app.saves.load_profile()['settings']['fullscreen'], True)
                # Retired runs are not written back by save_run().
                app.new_run()
                app.saves.clear_run()
                app.run.retired = True
                app.save_run()
                self.assertFalse(app.saves.run_path.exists())
                # Cached scaled surface is reused across repeated present() calls.
                app.present()
                first_scaled = app._scaled_surface
                app.present()
                self.assertIs(app._scaled_surface, first_scaled)
            finally:
                pygame.quit()
