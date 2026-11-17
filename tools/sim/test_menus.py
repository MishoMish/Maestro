"""Boot, menus, knob, Yes/No screens and the Music list (Q9, Q10, Q25, Q27, Q33, Q36)."""
import unittest

import random

from base import *  # noqa: F403
from device import ROOT, Device, key_voltage_mv, knob_centre, knob_edge, load_song


class Menus(MaestroTest):
    def test_boot_shows_menu_and_initialises_records(self):
        self.assertEqual(self.d.lcd(), ["MAESTRO     1/7", "Light only"])
        data = self.d.eeprom()
        self.assertEqual(data[0], RECORD_VERSION)
        self.assertEqual(data[1:1 + 3 * (EAR_SLOT + 1)], bytes(3 * (EAR_SLOT + 1)))

    def test_all_seven_ticks_have_name_note_and_led(self):
        names = ["Light only", "Sound only", "Light + sound", "Ear", "Music", "Records", "Reset records"]
        for tick in list(range(2, 8)) + list(range(6, 0, -1)):   # one tick at a time, both ways
            start = self.d.now()
            self.d.knob_to_tick(tick)
            self.assertEqual(self.d.lcd(), [f"MAESTRO     {tick}/7", names[tick - 1]])
            self.assertEqual(self.d.leds(), 1 << (tick - 1))
            self.assert_tones(self.d.tones_since(start), [tick])

    def test_fast_turn_ends_on_the_right_item(self):
        self.d.knob_to_tick(7)
        self.assertEqual(self.d.lcd(1), "Reset records")
        self.d.knob_to_tick(1)
        self.assertEqual(self.d.lcd(1), "Light only")
        self.assertEqual(self.d.leds(), 1)

    def test_every_mark_reaches_its_tick_with_noise(self):
        # The knob may stop up to 15 counts either side of a mark's value in config.h, with
        # 6 counts of noise, coming from either direction.
        for offset in (-15, 0, 15):
            for order in (1, -1):
                for tick in list(range(1, 8))[::order]:
                    value = min(1023, max(0, knob_centre(tick - 1, 7) + offset))
                    self.d.knob_raw(value)
                    for noise in (6, -6, 6, -6):
                        self.d.knob_raw(min(1023, max(0, value + noise)), settle=False)
                        self.d.run(100)
                        self.assertIn(f"{tick}/7", self.d.lcd(0), f"tick {tick}, offset {offset}")

    def test_both_ends_of_travel(self):
        self.d.knob_raw(1023)
        self.assertEqual(self.d.lcd(1), "Reset records")
        self.d.knob_raw(0)
        self.assertEqual(self.d.lcd(1), "Light only")

    def test_knob_boundary_does_not_flicker(self):
        self.d.knob_to_tick(3)
        boundary = knob_edge(3, 7)
        self.d.knob_raw(boundary - 5)
        start = self.d.now()
        for noise in (10, -10) * 10:
            self.d.knob_raw(boundary + noise, settle=False)
            self.d.run(60)
        self.assertEqual(self.d.tones_since(start), [])

    def test_piece_list_and_back(self):
        self.choose(LIGHT)
        for item in sorted(SONGS):
            self.d.knob_to_item(item, PIECE_ITEMS)
            self.assertEqual(self.d.lcd(1), load_song(SONGS[item])["title"])
            self.assertEqual(self.d.leds(), 1 << (item - 1))
        self.d.knob_to_item(PIECE_ITEMS, PIECE_ITEMS)
        self.assertEqual(self.d.lcd(1), "Back")
        self.assertEqual(self.d.leds(), RED)
        self.d.tap(5)
        self.assertIn("MAESTRO", self.d.lcd(0))

    def test_confirm_cue_is_heard_before_the_next_screen(self):
        self.d.knob_to_tick(LIGHT)
        start = self.d.now()
        self.d.tap(1)
        tones = [value for _, value in self.d.tones_since(start) if value]
        self.assertTrue(near(tones[0], 523) and near(tones[1], 784), tones)

    def test_yes_no_opens_on_no_and_each_tick_switches(self):
        self.start_to_reset()
        self.assertEqual(self.d.lcd(), ["Clear records?", "> No        Yes"])
        self.assertEqual(self.d.leds(), RED)
        self.d.nudge()
        self.assertEqual(self.d.lcd(1), "  No      > Yes")
        self.assertEqual(self.d.leds(), GREEN)
        self.d.nudge()
        self.assertEqual(self.d.lcd(1), "> No        Yes")
        self.assertEqual(self.d.leds(), RED)

    def test_yes_and_no_have_different_tones(self):
        self.start_to_reset()
        start = self.d.now()
        self.d.nudge()
        yes = [value for _, value in self.d.tones_since(start) if value]
        start = self.d.now()
        self.d.nudge()
        no = [value for _, value in self.d.tones_since(start) if value]
        self.assertGreater(yes[0], no[0] * 2)

    def start_to_reset(self):
        self.choose(RESET)
        self.d.wait_lcd("Clear records?")
        self.d.run(100)

    def test_reset_no_keeps_records(self):
        data = bytearray(self.d.eeprom())
        data[1:4] = bytes([100, 0, 3])
        self.d = Device(eeprom=bytes(data))
        self.d.run(900)
        self.start_to_reset()
        self.d.tap(1)
        self.assertEqual(self.record(0), (100, 3))
        self.assertIn("MAESTRO", self.d.lcd(0))

    def test_reset_yes_clears_records(self):
        data = bytearray(self.d.eeprom())
        data[1:4] = bytes([100, 0, 3])
        self.d = Device(eeprom=bytes(data))
        self.d.run(900)
        self.start_to_reset()
        self.d.nudge()
        self.d.tap(1)
        self.d.wait_lcd("Records cleared")
        self.assertEqual(self.record(0), (0, 0))
        self.d.wait_lcd("MAESTRO", timeout=3000)

    def test_free_play_notes_and_exit_without_quit_screen(self):
        open_free_play(self.d)
        self.d.wait_lcd("Press the keys")
        for key, name in enumerate(["Do", "Re", "Mi", "Fa", "Sol", "La", "Si", "Do'"], 1):
            self.d.press(key)
            self.d.run(60)
            self.assertEqual(self.d.lcd(1), name)
            self.assertEqual(self.d.leds(), 1 << (key - 1))
            self.assertEqual(hz_to_key(self.d.tone()), key)
            self.d.release()
            self.d.run(60)
            self.assertEqual(self.d.leds(), 0)
            self.assertEqual(self.d.tone(), 0)
        self.d.nudge()
        self.assertIn("Music", self.d.lcd(0))      # Q36: back to the Music list

    def test_idle_screen_after_a_minute_silent_and_wake_does_not_select(self):
        self.d.knob_to_tick(EAR)
        self.d.run(59000)
        self.assertIn("MAESTRO", self.d.lcd(0))
        self.d.wait_lcd("Turn or press", timeout=2500)
        start = self.d.now()
        seen = set()
        for _ in range(9):
            self.d.run(400)
            seen.add(self.d.leds())
        self.assertEqual(len(seen), 8)
        self.assertEqual(self.d.tones_since(start), [])
        self.d.tap(1)
        self.assertEqual(self.d.lcd(), ["MAESTRO     4/7", "Ear"])

    def test_knob_also_wakes_from_idle(self):
        self.d.run(60500)
        self.d.wait_lcd("Turn or press", timeout=2000)
        self.d.nudge()
        self.assertIn("MAESTRO", self.d.lcd(0))

    def test_records_pages(self):
        data = bytearray(self.d.eeprom())
        def put(index, value):
            data[1 + 3 * index:4 + 3 * index] = bytes(value)
        put(slot(LIGHT, ELISE), [0xD2, 0x04, 5])   # 1234
        put(slot(SOUND, ELISE), [0xD4, 0x03, 4])   # 980
        put(slot(BOTH, ELISE), [0xE6, 0x05, 6])    # 1510
        put(EAR_SLOT, [120, 0, 3])
        self.d = Device(eeprom=bytes(data))
        self.d.run(900)
        self.choose(RECORDS)
        self.d.knob_to_item(1, RECORD_ITEMS)
        self.d.wait_lcd("pts")
        self.assertEqual(self.d.lcd(), ["ELISE pts L 1234", "S 980    B 1510"])
        self.d.run(2100)
        self.assertEqual(self.d.lcd(), ["ELISE lvl L 5", "S 4      B 6"])
        self.d.knob_to_item(RECORD_ITEMS - 1, RECORD_ITEMS)
        self.assertEqual(self.d.lcd(), ["EAR 120 pts", "Best level 3"])
        self.d.knob_to_item(RECORD_ITEMS, RECORD_ITEMS)
        self.assertEqual(self.d.lcd(1), "Back")
        self.d.tap(1)
        self.assertIn("MAESTRO", self.d.lcd(0))

    def test_wrong_version_byte_clears_records_but_right_one_keeps_them(self):
        data = bytearray(b"\xff" * 1024)
        data[0:4] = bytes([0x99, 50, 0, 1])
        self.d = Device(eeprom=bytes(data))
        self.d.run(900)
        self.assertEqual(self.record(0), (0, 0))
        data[0:4] = bytes([RECORD_VERSION, 50, 0, 1])
        self.d = Device(eeprom=bytes(data))
        self.d.run(900)
        self.assertEqual(self.record(0), (50, 1))


class Keys(MaestroTest):
    """Q24, in Free play, where every press is visible."""

    def setUp(self):
        super().setUp()
        open_free_play(self.d)
        self.d.wait_lcd("Press the keys")

    def test_all_keys_decode_through_the_real_ladder_voltages(self):
        for key in range(1, 9):
            self.d.press(key, bounce=False)
            self.d.run(40)
            self.assertEqual(hz_to_key(self.d.tone()), key)
            self.d.release()
            self.d.run(40)

    def test_bounce_gives_one_note(self):
        start = self.d.now()
        self.d.tap(3)
        self.assertEqual(len([v for _, v in self.d.tones_since(start) if v]), 1)

    def test_glitch_shorter_than_debounce_is_ignored(self):
        start = self.d.now()
        self.d.press(3, bounce=False)
        self.d.run(6)
        self.d.release()
        self.d.run(60)
        self.assertEqual(self.d.tones_since(start), [])

    def test_second_key_while_holding_is_ignored_until_release(self):
        self.d.press(2)
        self.d.run(50)
        self.d.press(2, 6, bounce=False)
        self.d.run(100)
        self.assertEqual(hz_to_key(self.d.tone()), 2)
        self.d.release()
        self.d.run(50)
        self.assertEqual(self.d.tone(), 0)

    def test_two_keys_together_read_as_one_stable_key(self):
        # Finding from the ladder maths: Ми + Сол reads as Фа, До + any reads as До.
        self.d.press(3, 5, bounce=False)
        self.d.run(50)
        self.assertEqual(self.d.lcd(1), "Fa")
        self.d.release()
        self.d.run(50)
        self.d.press(1, 8, bounce=False)
        self.d.run(50)
        self.assertEqual(self.d.lcd(1), "Do")


class LadderTolerance(unittest.TestCase):
    """Real resistors are not exact. Firmware decode logic, against random parts."""

    @staticmethod
    def decode(value):
        level = (value + 64) // 128
        return None if level < 1 else 8 - min(level, 8)

    def reading(self, key, ladder, pull_down):
        above = sum(ladder[:key - 1])
        below = sum(ladder[key - 1:])
        if above == 0:
            return 1023
        load = 1 / (1 / below + 1 / pull_down)
        return int(1023 * load / (above + load))

    def test_all_keys_decode_with_5_percent_resistors(self):
        rng = random.Random(1)
        worst = 1000
        for _ in range(20000):
            ladder = [220 * rng.uniform(0.95, 1.05) for _ in range(8)]
            pull_down = 10000 * rng.uniform(0.95, 1.05)
            for key in range(1, 9):
                value = self.reading(key, ladder, pull_down)
                self.assertEqual(self.decode(value), key - 1)
                if key > 1:     # key 1 sits at the top of the range and cannot read too high
                    offset = (value + 64) % 128
                    worst = min(worst, offset, 128 - offset)
        self.assertGreater(worst, 20)      # counts of margin left for ADC noise


class Noise(MaestroTest):
    def test_noisy_a0_within_margin_still_reads_one_key(self):
        open_free_play(self.d)
        self.d.wait_lcd("Press the keys")
        rng = random.Random(2)
        for key in range(1, 9):
            start = self.d.now()
            base = key_voltage_mv(key)
            for _ in range(60):
                noise = rng.randint(-125, 125)     # +-25 counts
                self.d.set_adc(0, min(5000, max(0, base + noise)))
                self.d.run(2)
            self.assertEqual(hz_to_key(self.d.tone()), key)
            self.d.release()
            self.d.run(40)
            self.assertEqual(len([v for _, v in self.d.tones_since(start) if v]), 1)


class HardwareTest(unittest.TestCase):
    def test_hardware_test_build_runs(self):
        d = Device(elf=ROOT / "code" / ".pio" / "build" / "hwtest" / "firmware.elf")
        d.knob_to_tick(4, settle=False)
        d.run(1500)
        d.press(3)
        d.run(200)
        self.assertEqual(hz_to_key(d.tone()), 3)
        self.assertEqual(d.leds(), 4)
        self.assertIn("Mi", d.lcd(0))
        self.assertIn("tick=4", d.lcd(1))


def contains(big, small):
    """True if small appears in big as one unbroken run."""
    return any(big[i:i + len(small)] == small for i in range(len(big) - len(small) + 1))


class Music(MaestroTest):
    """Q36: tick 5 opens the Music list, which plays whole songs on request."""

    def open_music(self, item=None):
        self.choose(MUSIC)
        self.d.wait_lcd("Music")
        if item is not None:
            self.d.knob_to_item(item, MUSIC_ITEMS)

    def test_list_has_free_play_every_song_and_back(self):
        self.open_music()
        titles = [load_song(SONGS[piece])["title"] for piece in sorted(SONGS)]
        for item, name in enumerate(["Free play"] + titles + ["Back"], 1):
            self.d.knob_to_item(item, MUSIC_ITEMS)
            self.assertEqual(self.d.lcd(), [f"Music       {item}/{MUSIC_ITEMS}", name])

    def test_back_returns_to_the_main_menu(self):
        self.open_music(MUSIC_ITEMS)
        self.d.tap(1)
        self.d.wait_lcd("MAESTRO")

    def test_every_song_plays_in_full_with_lights_and_sound(self):
        for piece in sorted(SONGS):
            with self.subTest(song=SONGS[piece]):
                song = load_song(SONGS[piece])
                keys = [key + 1 for key, _ in song["notes"]]
                self.open_music(piece + 1)
                start = self.d.now()
                self.d.tap(1)
                self.d.wait_lcd(f"1/{len(keys)}")
                self.assertEqual(self.d.lcd(0), song["title"])
                self.d.wait_lcd("Music", row=0, timeout=180000)
                played = [hz_to_key(value) for _, value in self.d.tones_since(start) if value]
                self.assertTrue(contains(played, keys), played)
                lit = [mask.bit_length() for _, mask in self.d.leds_since(start)
                       if mask and mask & (mask - 1) == 0]
                self.assertTrue(contains(lit, keys), lit)
                self.d.knob_to_item(MUSIC_ITEMS, MUSIC_ITEMS)
                self.d.tap(1)
                self.d.wait_lcd("MAESTRO")

    def test_song_keeps_its_tempo(self):
        song = load_song(SONGS[ELISE])
        self.open_music(ELISE + 1)
        start = self.d.now()
        self.d.tap(1)
        self.d.wait_lcd("Music", row=0, timeout=120000)
        notes = [when for when, value in self.d.tones_since(start)
                 if value and hz_to_key(value) and when > start + 400]
        written = sum(length for _, length in song["notes"][:-1]) * song["sixteenth_ms"]
        first, last = notes[0], notes[len(song["notes"]) - 1]
        self.assertAlmostEqual(last - first, written, delta=50)

    def test_a_key_stops_the_song(self):
        self.open_music(ODE + 1)
        self.d.tap(1)
        self.d.wait_lcd("3/")
        self.d.tap(5)
        self.d.wait_lcd("Music", row=0, timeout=500)
        self.d.run(1000)        # the stop cue and the list item's note
        start = self.d.now()
        self.d.run(3000)
        self.assertEqual([v for _, v in self.d.tones_since(start) if v], [])

    def test_a_knob_turn_stops_the_song(self):
        self.open_music(ODE + 1)
        self.d.tap(1)
        self.d.wait_lcd("3/")
        self.d.nudge()
        self.d.wait_lcd("Music", row=0, timeout=500)
        start = self.d.now()
        self.d.run(3000)
        self.assertEqual([v for _, v in self.d.tones_since(start) if v], [])

    def test_free_play_returns_to_the_list(self):
        open_free_play(self.d)
        self.d.wait_lcd("Press the keys")
        self.d.nudge()
        self.d.wait_lcd("Music", row=0, timeout=500)


class Power(unittest.TestCase):
    def test_knob_position_at_power_on_is_used(self):
        d = Device(knob_tick=6)
        d.run(900)
        d.wait_lcd("Records")
        self.assertIn("6/7", d.lcd(0))


if __name__ == "__main__":
    unittest.main()
