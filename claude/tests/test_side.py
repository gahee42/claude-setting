"""Run with python3 -m unittest discover -s claude/tests -v. No live sessions or terminal required."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("side", Path(__file__).resolve().parents[1] / "side.py")
side = importlib.util.module_from_spec(spec)
spec.loader.exec_module(side)
account_email = side.account_email                             # the real reader, for AccountTests


def setUpModule():
    """No test reads this machine's usage cache, status files or logged-in account, or starts statusline-usage.py's fetch."""
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    for context in (patch.object(side.sl, "usage_windows", return_value={}),
                    patch.object(side.sl, "STATUS_DIR", tmp.name),
                    patch.object(side, "account_email", return_value="")):
        context.start()
        unittest.addModuleCleanup(context.stop)


def sessions(*ids):
    return [dict(id=tid, window="W1", mark=side.IDLE_MARK, title="세션 " + tid) for tid in ids]


class CharacterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for context in (patch.object(side, "FEED_DIR", tmp.name),
                        patch.dict(os.environ, TERM_PROGRAM="ghostty"),
                        patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        side.character_image.cache_clear()
        self.addCleanup(side.character_image.cache_clear)

    def test_preference_order_wraps_after_twenty_and_survives_reordering(self):
        rows = sessions(*(f"T{i}" for i in range(23)))
        side.give_critters(rows)
        expected = ["chiikawa", "hachiware", "usagi", "rakko", "shisa", "momonga", "kani", "kurimanju",
                    "pajamas", "anoko", "dekatsuyo", "goblin", "pochette", "labor", "ramen", "hitohafutaba",
                    "siren", "mermaid", "shimajiro", "ode", "chiikawa", "hachiware", "usagi"]
        self.assertEqual([s["portrait"] for s in rows], expected)
        again = sessions(*(s["id"] for s in reversed(rows)))
        side.give_critters(again)
        self.assertEqual([s["portrait"] for s in again], expected[::-1])

    def test_existing_animal_slots_are_preserved(self):
        Path(side.FEED_DIR, "critters.json").write_text(json.dumps({"held": {"T0": 2}, "gone": {}}))
        rows = sessions("T0", "T1")
        side.give_critters(rows)
        self.assertEqual([s["portrait"] for s in rows], ["usagi", "chiikawa"])

    def test_saved_slots_follow_the_updated_preference_order(self):
        held = {"T6": 6, "T7": 7, "T15": 15, "T19": 19}
        Path(side.FEED_DIR, "critters.json").write_text(json.dumps({"held": held, "gone": {}}))
        rows = sessions("T6", "T7", "T15", "T19")
        side.give_critters(rows)
        self.assertEqual([s["portrait"] for s in rows], ["kani", "kurimanju", "hitohafutaba", "ode"])
        self.assertEqual(json.loads(Path(side.FEED_DIR, "critters.json").read_text())["held"], held)

    def test_every_character_has_a_png_and_a_crop_inside_the_image(self):
        self.assertEqual(len(side.CHARACTERS), len(set(side.CHARACTERS)))
        for name in side.CHARACTERS:
            with self.subTest(name=name):
                data = base64.b64decode(side.character_image(name))
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                width, height = struct.unpack(">II", data[16:24])
                crop = side.CHARACTER_CROPS.get(name)
                if crop:
                    x, y, w, h = crop
                    self.assertGreater(w, 0)
                    self.assertGreater(h, 0)
                    self.assertGreaterEqual(x, 0)
                    self.assertGreaterEqual(y, 0)
                    self.assertLessEqual(x + w, width)
                    self.assertLessEqual(y + h, height)

    def test_missing_session_keeps_its_slot_until_hold_expires(self):
        with patch.object(side.time, "time", return_value=100):
            side.give_critters(sessions("T0"))
            side.give_critters([])
        rows = sessions("T1")
        with patch.object(side.time, "time", return_value=101): side.give_critters(rows)
        self.assertEqual(rows[0]["portrait"], "hachiware")
        rows = sessions("T1", "T2")
        with patch.object(side.time, "time", return_value=100 + side.CRITTER_HOLD + 1): side.give_critters(rows)
        self.assertEqual(rows[1]["portrait"], "chiikawa")

    def test_missing_asset_or_disabled_pictures_preserve_animals(self):
        for context in (patch.object(side, "CHARACTER_ICONS", False),
                        patch.object(side, "character_image", return_value=""),
                        patch.dict(os.environ, TERM_PROGRAM="other")):
            with context:
                rows = sessions("T0")
                side.give_critters(rows)
                self.assertNotIn("portrait", rows[0])
                self.assertEqual(side.badge(rows[0]), side.CRITTERS[0] + side.IDLE_SIGN)
        with patch.object(side, "CRITTERS", []):
            rows = sessions("T0")
            side.give_critters(rows)
            self.assertNotIn("portrait", rows[0])
            self.assertEqual(side.vlen(side.badge(rows[0])), 1)

    def test_state_signs_and_badge_width_are_unchanged(self):
        row = sessions("T0")[0]
        side.give_critters([row])
        self.assertEqual(side.badge(row), "  " + side.IDLE_SIGN)
        row["mark"] = "✻"
        self.assertEqual(side.badge(row), "  " + side.BUSY_SIGN)
        self.assertEqual(side.vlen(side.badge(row)), 4)
        self.assertEqual(side.vlen(side.badge(row, 3)), 1)

    def test_motion_state_prefers_the_pending_prompt(self):
        for mark in (side.IDLE_MARK, "✻"):
            self.assertEqual(side.motion_state(dict(mark=mark, is_waiting=True, is_choosing=True)), "wait")
            self.assertEqual(side.motion_state(dict(mark=mark, is_waiting=True)), "permission")
        self.assertEqual(side.motion_state(dict(mark=side.IDLE_MARK)), "sleep")
        self.assertEqual(side.motion_state(dict(mark="✻")), "work")

    def test_only_large_visible_motion_advances_without_uploading_again(self):
        row = sessions("T0")[0]
        side.give_critters([row])
        row["motion"] = "work"
        sheet = (531000, side.character_image("chiikawa"), 246, 192, 3, 2)
        with patch.object(side, "motion_sheet", return_value=sheet):
            portraits = []
            side.grid([row], 34, 13, {}, 0, None, portraits)
            self.assertEqual(portraits[0][-1], "work")
            uploaded = set()
            first = side.portrait_layer(portraits, uploaded)
            self.assertIn("a=t,", first)
            self.assertIn("x=0,y=0,w=246,h=192", first)
            advance = side.portrait_layer(portraits, uploaded, 1, motion_only=True)
            self.assertIn("x=0,y=192,w=246,h=192", side.portrait_layer(portraits, uploaded, 2, motion_only=True))
            self.assertNotIn("a=t,", advance)
            self.assertNotIn("a=d,", advance)
            self.assertIn("x=246,y=0,w=246,h=192", advance)
            self.assertIn("x=0,y=0,w=246,h=192", side.portrait_layer(portraits, uploaded, 3, motion_only=True))
            self.assertEqual(side.portrait_layer([(0, 3, "chiikawa")], uploaded, 1, motion_only=True), "")
        with patch.object(side, "motion_sheet", return_value=None):
            fallback = []
            side.grid([row], 34, 13, {}, 0, None, fallback)
            self.assertEqual(len(fallback[0]), 5)

    def test_png_upload_is_chunked_exactly_and_reused(self):
        rows = sessions("T0")
        side.give_critters(rows)
        uploaded = set()
        portraits = [(5, 4, "chiikawa")]
        output = side.portrait_layer(portraits, uploaded)
        chunks = re.findall(r"\x1b_G([^;]*);([^\x1b]*)\x1b\\", output)
        data = [payload for keys, payload in chunks if "m=" in keys]
        self.assertTrue(all(len(chunk) <= 4096 for chunk in data))
        self.assertEqual(base64.b64decode("".join(data)), Path(side.HERE, "assets/chiikawa/chiikawa.png").read_bytes())
        self.assertIn("\033[6;4H", output)
        self.assertIn("c=2,r=1,x=16,y=16,w=144,h=144,C=1,q=2", output)
        self.assertTrue(output.endswith("\0338"))
        second = side.portrait_layer(portraits, uploaded)
        self.assertNotIn("a=t", second)
        self.assertIn("a=p", second)

    def test_folded_and_short_lists_clear_old_images_and_keep_click_targets(self):
        rows = sessions("T0", "T1", "T2")
        side.give_critters(rows)
        for width in (4, 5, 12):
            targets, portraits = {}, []
            lines = side.strip({"sessionId": "demo"}, width, 4, rows, targets, portraits)
            # One session fits before the overflow count; hidden sessions have no image or click target.
            self.assertEqual(targets, {2: [(1, width, ("focus", "T0"))]})
            output = side.portrait_layer(portraits, set())
            self.assertIn("a=d,d=a,q=2", output)
            self.assertEqual(output.count("a=p"), int(width >= 5))
            if width >= 5: self.assertIn("\033[3;2H", output)
            self.assertLessEqual(side.vlen(lines[2]), width)
        empty = side.portrait_layer([], set())
        self.assertIn("a=d,d=a,q=2", empty)
        self.assertNotIn("a=p", empty)

    def test_extra_portraits_use_their_own_source_area(self):
        rows = sessions(*(f"T{i}" for i in range(len(side.CHARACTERS))))
        side.give_critters(rows)
        for name, expected_area in [("pochette", "c=2,r=1,C=1"),
                                    ("usagi", "x=7,y=7,w=161,h=161"),
                                    ("anoko", "x=8,y=8,w=159,h=159"),
                                    ("siren", "x=0,y=0,w=190,h=136"),
                                    ("shimajiro", "x=62,y=0,w=126,h=104"),
                                    ("hitohafutaba", "x=0,y=56,w=252,h=132"),
                                    ("mermaid", "x=0,y=84,w=252,h=100")]:
            with self.subTest(name=name):
                row = next(row for row in rows if row["portrait"] == name)
                output = side.portrait_layer([(0, 4, row["portrait"])], set())
                self.assertEqual(output.count("a=p"), 1)
                self.assertIn(expected_area, output)

    def test_expanded_frame_only_draws_visible_clickable_sessions(self):
        rows = sessions("T0", "T1", "T2", "T3")
        side.give_critters(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        targets, portraits = {}, []
        with patch.object(side, "SESS_GRID", False):
            lines = side.frame(feed, 34, 17, rows, targets, portraits=portraits)
        output = side.portrait_layer(portraits, set())
        focuses = {line: action for line, cells in targets.items() for _, _, action in cells if action[0] == "focus"}
        self.assertEqual(len(focuses), 2)
        self.assertEqual(output.count("a=p"), len(focuses))
        for line, action in focuses.items():
            self.assertLess(line, len(lines))
            self.assertIn(f"\033[{line + 1};4H", output)
            self.assertLessEqual(side.vlen(lines[line]), 34)


    def test_grid_draws_once_per_cell_and_once_on_the_hover_title(self):
        rows = sessions("T0", "T1", "T2", "T3")
        side.give_critters(rows)
        rows[0]["is_here"] = True
        rows[1]["title"] = "긴 세션 제목이 두 줄로 나뉘어 보이는 상태"
        targets, portraits = {}, []
        lines = side.grid(rows, 34, 6, targets, 10, "T1", portraits)
        self.assertEqual(portraits, [(10, 8, "chiikawa"), (10, 18, "hachiware"),
                                     (10, 28, "usagi"), (14, 4, "hachiware")])
        for line in (10, 11, 12):
            for column, tid in [(8, "T0"), (18, "T1"), (28, "T2")]:
                self.assertEqual(side.hit(targets, column, line), ("focus", tid))
        self.assertEqual(side.hit(targets, 4, 14), ("focus", "T1"))
        output = side.portrait_layer(portraits, set())
        self.assertEqual(output.count("a=t"), 3)
        self.assertEqual(output.count("a=p"), 4)
        self.assertEqual(len(set(re.findall(r"a=p,i=\d+,p=(\d+)", output))), 4)
        self.assertTrue(any("+1" in line for line in lines))
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))

    def test_grid_hides_images_when_short_or_disabled(self):
        rows = sessions("T0", "T1", "T2")
        side.give_critters(rows)
        portraits = []
        side.grid(rows, 34, 3, {}, 0, None, portraits)
        self.assertEqual(portraits, [])
        with patch.object(side, "CHARACTER_ICONS", False):
            rows = sessions("T0", "T1")
            side.give_critters(rows)
            portraits = []
            lines = side.grid(rows, 34, 6, {}, 0, None, portraits)
        self.assertEqual(portraits, [])
        self.assertIn(side.CRITTERS[0], lines[0])

    def test_big_pictures_when_every_row_fits(self):
        rows = sessions("T0", "T1", "T2", "T3")
        side.give_critters(rows)
        rows[0]["is_here"] = True
        targets, portraits = {}, []
        with patch.object(side, "cell_pixels", return_value=(8, 22)):
            lines = side.grid(rows, 34, 13, targets, 10, None, portraits)
        # two rows of 5 lines (picture 3, short title, state), the rule, the own title with its small picture
        self.assertEqual(portraits, [(10, 5, "chiikawa", 8, 3), (10, 15, "hachiware", 8, 3), (10, 25, "usagi", 8, 3),
                                     (15, 5, "rakko", 8, 3), (21, 4, "chiikawa")])
        self.assertEqual(len(lines), 12)
        for line in range(10, 15):
            self.assertEqual(side.hit(targets, 5, line), ("focus", "T0"))
        self.assertEqual(side.hit(targets, 5, 15), ("focus", "T3"))
        self.assertIn("세션 T0", lines[3])
        self.assertTrue(all(f"\033[48;5;{side.HERE_BG}m" in lines[i] for i in range(5)))   # the own cell, all 5 lines
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))
        output = side.portrait_layer(portraits, set())
        self.assertEqual(output.count("c=8,r=3,"), 4)
        self.assertEqual(output.count("c=2,r=1,"), 1)
        self.assertIn("\033[11;5H", output)

    def test_big_pictures_keep_their_shape_inside_the_box(self):
        with patch.object(side, "cell_pixels", return_value=(8, 22)):
            self.assertEqual(side.picture_box("chiikawa", 8, 3), (8, 3))
            self.assertEqual(side.picture_box("hitohafutaba", 8, 3), (8, 2))      # a pair, wider than tall
            self.assertEqual(side.picture_box("mermaid", 8, 3), (8, 1))
        with patch.object(side, "cell_pixels", return_value=(1, 2)):            # the terminal gave no pixels
            self.assertEqual(side.picture_box("chiikawa", 8, 3), (6, 3))
        for name in side.CHARACTERS:
            cols, lines = side.picture_box(name, 8, 3)
            self.assertTrue(1 <= cols <= 8 and 1 <= lines <= 3, name)

    def test_small_pictures_when_a_row_would_not_fit_or_the_box_is_small(self):
        rows = sessions("T0", "T1", "T2", "T3")
        side.give_critters(rows)
        portraits = []
        side.grid(rows, 34, 12, {}, 0, None, portraits)                         # 2 rows of 5 and 3 need 13
        self.assertTrue(portraits and all(len(p) == 3 for p in portraits))
        portraits = []
        with patch.object(side, "PORTRAIT_BOX", (2, 1)):
            side.grid(rows, 34, 40, {}, 0, None, portraits)
        self.assertTrue(portraits and all(len(p) == 3 for p in portraits))
        with patch.object(side, "CHARACTER_ICONS", False):
            rows = sessions("T0", "T1")
            side.give_critters(rows)
            portraits = []
            lines = side.grid(rows, 34, 40, {}, 0, None, portraits)
        self.assertEqual(portraits, [])
        self.assertIn(side.CRITTERS[0], lines[0])                              # emoji stay one line a cell

    def test_frame_collects_grid_positions_inside_visible_rows(self):
        rows = sessions("T0", "T1", "T2", "T3")
        side.give_critters(rows)
        targets, portraits = {}, []
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 21, rows, targets, portraits=portraits)
        self.assertEqual(len(portraits), 3)
        self.assertEqual([column for _, column, _ in portraits], [8, 18, 28])
        for (line, column, _), row in zip(portraits, rows):
            self.assertLess(line, len(lines))
            self.assertEqual(side.hit(targets, column, line), ("focus", row["id"]))


class WaitingTests(unittest.TestCase):
    """A session that waits on you to answer (the mod's waiting file) shows ❗, not the idle 💤."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for context in (patch.object(side, "FEED_DIR", tmp.name),
                        patch.object(side, "CHARACTER_ICONS", False),
                        patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        self.folder = Path(tmp.name, "waiting")
        self.folder.mkdir()

    def wait_on(self, term_id, pid, waiting_for="permission prompt"):
        path = self.folder / f"{pid}.json"
        path.write_text(json.dumps({"termId": term_id, "pid": pid, "waitingFor": waiting_for, "at": 1}))
        return path

    def test_a_pick_is_told_from_a_permission(self):
        for pid, (term_id, why) in enumerate([("T1", "permission prompt"), ("T2", "dialog open"),
                                              ("T3", "input needed"), ("T4", "goal proposal"),
                                              ("T5", "sandbox request"), ("T6", "")], start=100):
            self.wait_on(term_id, pid, why)
        rows = sessions("T0", "T1", "T2", "T3", "T4", "T5", "T6")
        with patch.object(side, "is_gone", lambda pid: False):
            side.mark_waiting(rows)
        self.assertEqual([s["is_waiting"] for s in rows], [False] + [True] * 6)
        self.assertEqual([s["is_choosing"] for s in rows], [False, False, True, True, True, False, False])

    def test_choosing_signs(self):
        row = sessions("T0")[0]
        side.give_critters([row])
        row["is_waiting"] = row["is_choosing"] = True
        self.assertIn(side.CHOICE_SIGN, side.badge(row))
        self.assertNotIn(side.WAIT_SIGN, side.badge(row))
        self.assertIn(str(side.CHOICE_COLOR), side.badge(row))
        self.assertEqual(side.vlen(side.badge(row)), side.vlen(side.CRITTERS[0] + side.WAIT_SIGN))   # same width as ❗
        self.assertIn(str(side.CHOICE_COLOR), side.badge(row, 3))   # no room: Claude Code's mark, in its color
        self.assertNotIn(str(side.C["bad"]), side.badge(row, 3))
        self.assertIn("선택", side.under_line(row, 10))
        self.assertNotIn("확인", side.under_line(row, 10))
        self.assertEqual(side.vlen(side.under_line(row, 10)), 10)
        self.assertNotEqual(side.title_look(row), side.fg(side.C["stat_label"]))   # not dimmed like a done one

    def test_counts_split_permission_from_pick(self):
        self.wait_on("T1", 100)
        self.wait_on("T2", 101, "dialog open")
        rows = sessions("T0", "T1", "T2", "T3")
        rows[3]["mark"] = "✻"                                   # works
        side.give_critters(rows)
        with patch.object(side, "is_gone", lambda pid: False):
            side.mark_waiting(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 40, rows, {})
        head = next(line for line in lines if "세션" in line and side.BUSY_SIGN in line)
        plain = side.sl.ANSI.sub("", head)
        # four counts with dots take 37 columns: at 34 they drop the dots, and keep them where there is room
        self.assertIn(f"{side.BUSY_SIGN} 1 {side.WAIT_SIGN} 1 {side.CHOICE_SIGN} 1 {side.IDLE_SIGN} 1", plain)
        wide = side.sl.ANSI.sub("", next(line for line in side.frame(feed, 40, 40, rows, {})
                                         if "세션" in line and side.BUSY_SIGN in line))
        self.assertIn(f"{side.BUSY_SIGN} 1 · {side.WAIT_SIGN} 1 · {side.CHOICE_SIGN} 1 · {side.IDLE_SIGN} 1", wide)
        self.assertTrue(any("확인" in line for line in lines))
        self.assertTrue(any("선택" in line for line in lines))
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))

    def test_only_picks_leave_no_permission_count(self):
        self.wait_on("T1", 100, "input needed")
        rows = sessions("T0", "T1")
        side.give_critters(rows)
        with patch.object(side, "is_gone", lambda pid: False):
            side.mark_waiting(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 40, rows, {})
        self.assertFalse(any(side.WAIT_SIGN in line for line in lines))
        self.assertTrue(any(side.CHOICE_SIGN in line for line in lines))

    def test_folded_strip_shows_the_pick(self):
        self.wait_on("T1", 100, "dialog open")
        rows = sessions("T0", "T1")
        side.give_critters(rows)
        with patch.object(side, "is_gone", lambda pid: False):
            side.mark_waiting(rows)
        lines = side.strip({}, 12, 20, rows, {})
        self.assertTrue(any(side.CHOICE_SIGN in line for line in lines))
        self.assertTrue(all(side.vlen(line) <= 12 for line in lines))

    def test_only_the_named_terminal_of_a_live_process_waits(self):
        self.wait_on("T1", os.getpid())
        gone = self.wait_on("T2", 4_000_000)
        (self.folder / "9.json").write_text('{"termId": "T0", "pi')   # being written
        rows = sessions("T0", "T1", "T2")
        with patch.object(side, "is_gone", lambda pid: pid == 4_000_000):
            side.mark_waiting(rows)
        self.assertEqual([s["is_waiting"] for s in rows], [False, True, False])
        self.assertFalse(gone.exists())                       # its process ended mid-prompt: cleared

    def test_no_folder_means_nothing_waits(self):
        self.folder.rmdir()
        rows = sessions("T0")
        side.mark_waiting(rows)
        self.assertFalse(rows[0]["is_waiting"])

    def test_waiting_signs_in_place_of_sleep(self):
        row = sessions("T0")[0]
        side.give_critters([row])
        row["is_waiting"] = True
        self.assertEqual(side.badge(row), side.CRITTERS[0] + side.WAIT_SIGN)
        self.assertIn(str(side.C["bad"]), side.badge(row, 3))       # no room: Claude Code's mark, in red
        self.assertEqual(side.vlen(side.badge(row, 3)), 1)
        self.assertNotEqual(side.title_look(row), side.fg(side.C["stat_label"]))   # not dimmed like a done one
        self.assertIn("확인", side.under_line(row, 10))
        self.assertEqual(side.vlen(side.under_line(row, 10)), 10)
        row["is_waiting"] = False
        self.assertEqual(side.badge(row), side.CRITTERS[0] + side.IDLE_SIGN)
        self.assertNotIn("확인", side.under_line(row, 10))

    def test_grid_and_counts_show_the_wait(self):
        self.wait_on("T1", os.getpid())
        rows = sessions("T0", "T1", "T2")
        rows[2]["mark"] = "✻"                                   # works
        side.give_critters(rows)
        side.mark_waiting(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 40, rows, {})
        head = next(line for line in lines if "세션" in line and side.BUSY_SIGN in line)
        plain = side.sl.ANSI.sub("", head)
        self.assertIn(f"{side.BUSY_SIGN} 1 · {side.WAIT_SIGN} 1 · {side.IDLE_SIGN} 1", plain)
        self.assertTrue(any("확인" in line for line in lines))
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))

    def test_counts_unchanged_when_nothing_waits(self):
        rows = sessions("T0", "T1")
        side.give_critters(rows)
        side.mark_waiting(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 40, rows, {})
        self.assertFalse(any(side.WAIT_SIGN in line for line in lines))


class BackgroundTests(unittest.TestCase):
    """A session titled ✳ whose turn ended with background work in flight (the mod's background file) draws as
    working, not 💤."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for context in (patch.object(side, "FEED_DIR", tmp.name),
                        patch.object(side, "CHARACTER_ICONS", False),
                        patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        self.folder = Path(tmp.name, "background")
        self.folder.mkdir()

    def run_on(self, term_id, pid):
        path = self.folder / f"{pid}.json"
        path.write_text(json.dumps({"termId": term_id, "pid": pid, "running": 1, "at": 1}))
        return path

    def test_only_the_named_terminal_of_a_live_process_works_in_the_background(self):
        self.run_on("T1", os.getpid())
        gone = self.run_on("T2", 4_000_000)
        (self.folder / "9.json").write_text('{"termId": "T0", "pi')   # being written
        rows = sessions("T0", "T1", "T2")
        with patch.object(side, "is_gone", lambda pid: pid == 4_000_000):
            side.mark_background(rows)
        self.assertEqual([s["in_background"] for s in rows], [False, True, False])
        self.assertFalse(gone.exists())                       # its process ended: cleared

    def test_no_folder_means_no_background_work(self):
        self.folder.rmdir()
        rows = sessions("T0")
        side.mark_background(rows)
        self.assertFalse(rows[0]["in_background"])

    def test_an_idle_title_with_background_work_draws_as_working(self):
        row = sessions("T0")[0]                                # titled ✳
        side.give_critters([row])
        row["in_background"] = True
        self.assertEqual(side.motion_state(row), "work")
        self.assertEqual(side.badge(row), side.CRITTERS[0] + side.BUSY_SIGN)
        self.assertEqual(side.badge(row, 3), side.fg(side.C["warn"]) + side.IDLE_MARK + side.R)   # no room: ✳, orange
        self.assertIn("━━", side.under_line(row, 10))
        self.assertEqual(side.vlen(side.under_line(row, 10)), 10)
        self.assertNotEqual(side.title_look(row), side.fg(side.C["stat_label"]))   # not dimmed like a done one
        row["in_background"] = False
        self.assertEqual(side.motion_state(row), "sleep")
        self.assertEqual(side.badge(row), side.CRITTERS[0] + side.IDLE_SIGN)
        self.assertEqual(side.badge(row, 3), side.fg(side.C["dim"]) + side.IDLE_MARK + side.R)
        self.assertNotIn("━━", side.under_line(row, 10))
        self.assertEqual(side.title_look(row), side.fg(side.C["stat_label"]))

    def test_a_wait_on_you_comes_before_background_work(self):
        row = sessions("T0")[0]
        side.give_critters([row])
        row["in_background"] = row["is_waiting"] = True
        self.assertEqual(side.motion_state(row), "permission")
        self.assertEqual(side.badge(row), side.CRITTERS[0] + side.WAIT_SIGN)
        self.assertIn("확인", side.under_line(row, 10))

    def test_counts_take_background_work_as_working(self):
        self.run_on("T1", os.getpid())
        rows = sessions("T0", "T1", "T2")
        side.give_critters(rows)
        side.mark_waiting(rows)
        side.mark_background(rows)
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        lines = side.frame(feed, 34, 40, rows, {})
        head = next(line for line in lines if "세션" in line and side.BUSY_SIGN in line)
        self.assertIn(f"{side.BUSY_SIGN} 1 · {side.IDLE_SIGN} 2", side.sl.ANSI.sub("", head))
        self.assertTrue(any("━━" in line for line in lines))
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))


class RepoTests(unittest.TestCase):
    """The 세션 section groups sessions by the repository of their terminal's folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for context in (patch.object(side, "FEED_DIR", tmp.name),
                        patch.object(side, "CHARACTER_ICONS", False),
                        patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        side.repo_root.cache_clear()
        self.addCleanup(side.repo_root.cache_clear)
        self.app = self.root / "app"
        (self.app / ".git" / "worktrees" / "wt").mkdir(parents=True)
        (self.app / "src" / "deep").mkdir(parents=True)
        self.wt = self.app / ".claude" / "worktrees" / "wt"
        self.wt.mkdir(parents=True)
        (self.wt / ".git").write_text(f"gitdir: {self.app}/.git/worktrees/wt\n")
        self.tool = self.root / "tool"
        (self.tool / ".git").mkdir(parents=True)
        self.plain = self.root / "notes"
        self.plain.mkdir()

    def placed(self, *pairs):
        """Sessions T0, T1, … in the given folders ("" = Ghostty named none)."""
        rows = sessions(*(f"T{i}" for i in range(len(pairs))))
        for s, folder in zip(rows, pairs): s["dir"] = str(folder)
        return rows

    def test_root_of_a_repo_its_subfolder_and_its_worktrees(self):
        self.assertEqual(side.repo_root(str(self.app)), str(self.app))
        self.assertEqual(side.repo_root(str(self.app / "src" / "deep")), str(self.app))
        self.assertEqual(side.repo_root(str(self.wt)), str(self.app))
        (self.wt / ".git").write_text("gitdir: ../../../.git/worktrees/wt\n")   # a relative gitdir
        side.repo_root.cache_clear()
        self.assertEqual(side.repo_root(str(self.wt)), str(self.app))

    def test_root_outside_any_repo_is_the_folder_itself(self):
        self.assertEqual(side.repo_root(str(self.plain)), str(self.plain))
        self.assertEqual(side.repo_root(""), "")
        self.assertEqual(side.repo_label(""), "폴더 모름")
        self.assertEqual(side.repo_label(os.path.expanduser("~")), "~")
        self.assertEqual(side.repo_label(str(self.app)), "app")

    def test_ghostty_rows_carry_the_folder(self):
        terms = [("W1", "B1", "T0", "✳ 세션 하나", str(self.app)), ("W1", "B1", "T1", "zsh", "/")]
        self.assertEqual([(s["id"], s["dir"]) for s in side.session_rows(terms)], [("T0", str(self.app))])

    def test_groups_keep_first_seen_order_and_unknown_folders_go_last(self):
        rows = self.placed(self.tool, "", self.wt, self.app / "src", self.plain, self.tool)
        grouped = side.group_repos(rows)
        self.assertEqual([s["id"] for s in grouped], ["T0", "T5", "T2", "T3", "T4", "T1"])
        self.assertEqual(grouped[0]["repo"], str(self.tool))
        self.assertEqual(grouped[-1]["repo"], "")
        with patch.object(side, "SESS_REPOS", False):
            rows = self.placed(self.tool, self.app, self.tool)
            self.assertEqual([s["id"] for s in side.group_repos(rows)], ["T0", "T1", "T2"])
            self.assertNotIn("repo", rows[0])

    def test_grid_puts_a_line_over_each_repo_and_cells_stay_clickable(self):
        rows = side.group_repos(self.placed(self.app, self.tool, self.app, self.app, self.app))
        rows[0]["is_here"] = True
        for s in rows: s["portrait"] = "chiikawa"
        targets, portraits = {}, []
        with patch.object(side, "PORTRAIT_BOX", (2, 1)):           # small pictures: 3 lines a row
            lines = side.grid(rows, 34, 40, targets, 0, None, portraits)
        plain = [side.sl.ANSI.sub("", line) for line in lines]
        self.assertIn("app 4 ─", plain[0])
        self.assertIn("tool 1 ─", plain[7])                    # app: 1 line + 2 rows of 3 lines
        self.assertEqual(side.hit(targets, 8, 1), ("focus", "T0"))
        self.assertEqual(side.hit(targets, 8, 4), ("focus", "T4"))
        self.assertEqual(side.hit(targets, 8, 8), ("focus", "T1"))
        self.assertIsNone(side.hit(targets, 8, 0))             # the repo line itself goes nowhere
        # pictures sit on each cell row's first line, never on a repo line; the last is the title under the grid
        self.assertEqual([(line, column) for line, column, _ in portraits],
                         [(1, 8), (1, 18), (1, 28), (4, 8), (8, 8), (12, 4)])
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))

    def test_big_pictures_sit_under_the_repo_lines(self):
        rows = side.group_repos(self.placed(self.app, self.tool, self.app, self.app, self.app))
        for s in rows: s["portrait"] = "chiikawa"
        targets, portraits = {}, []
        with patch.object(side, "cell_pixels", return_value=(8, 22)):
            lines = side.grid(rows, 34, 40, targets, 0, None, portraits)
        plain = [side.sl.ANSI.sub("", line) for line in lines]
        self.assertIn("app 4 ─", plain[0])
        self.assertIn("tool 1 ─", plain[11])                   # app: 1 line + 2 rows of 5 lines
        self.assertEqual([(line, column) for line, column, *_ in portraits],
                         [(1, 5), (1, 15), (1, 25), (6, 5), (12, 5)])
        self.assertEqual(side.hit(targets, 5, 12), ("focus", "T1"))
        self.assertIsNone(side.hit(targets, 5, 11))
        self.assertTrue(all(side.vlen(line) <= 34 for line in lines))

    def test_repo_lines_count_when_deciding_on_big_pictures(self):
        rows = side.group_repos(self.placed(self.app, self.tool, self.app, self.app, self.app))
        for s in rows: s["portrait"] = "chiikawa"
        # 3 rows of 5 and the 3 under them are 18 lines; the 2 repo lines make it 20
        for room, is_big in ((19, False), (20, True)):
            portraits = []
            with patch.object(side, "cell_pixels", return_value=(8, 22)):
                side.grid(rows, 34, room, {}, 0, None, portraits)
            self.assertEqual(any(len(p) == 5 for p in portraits), is_big, room)

    def test_grid_sends_groups_that_miss_to_the_count(self):
        rows = side.group_repos(self.placed(self.app, self.tool, self.plain, self.app))
        lines = side.grid(rows, 34, 9, {}, 0, None)            # room for app's line and row only
        plain = [side.sl.ANSI.sub("", line) for line in lines]
        self.assertIn("app 2", plain[0])
        self.assertFalse(any("tool" in line or "notes" in line for line in plain))
        self.assertTrue(plain[4].rstrip().endswith("+2"))

    def test_one_row_list_puts_a_line_over_each_repo(self):
        rows = side.group_repos(self.placed(self.app, self.tool, self.app, self.tool))
        feed = dict(sessionId="demo", at=side.time.time() * 1000)
        targets = {}
        with patch.object(side, "SESS_GRID", False):
            lines = side.frame(feed, 34, 40, rows, targets)
            plain = [side.sl.ANSI.sub("", line) for line in lines]
            at = next(i for i, line in enumerate(plain) if "app 2" in line)
            self.assertIn("tool 2", plain[at + 3])
            self.assertEqual([targets[at + k][0][2][1] for k in (1, 2, 4, 5)], ["T0", "T2", "T1", "T3"])
            self.assertTrue(all(side.vlen(line) <= 34 for line in lines))
            # 5 lines: tool's line would be the last before +N, with none of its rows, so it goes too
            short = side.frame(feed, 34, at + 5, rows, {})
        plain = [side.sl.ANSI.sub("", line) for line in short]
        self.assertFalse(any("tool" in line for line in plain))
        self.assertIn("+2", plain[-1])


class PrClickTests(unittest.TestCase):
    """A click on a PR's row opens the PR in the browser."""

    def setUp(self):
        self.prs = [[f"https://github.com/o/r/pull/{n}", n] for n in range(1, 9)]   # oldest first, as the reader gives
        for context in (patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=(self.prs, [], [])),
                        patch.object(side.sl, "pr_status", return_value={})):
            context.start()
            self.addCleanup(context.stop)

    def test_each_shown_pr_row_opens_its_pr_newest_first(self):
        targets = {}
        lines = side.frame(dict(sessionId="demo", at=side.time.time() * 1000), 34, 40, None, targets)
        plain = [side.sl.ANSI.sub("", line) for line in lines]
        opens = {line: action[1] for line, cells in targets.items() for _, _, action in cells if action[0] == "open"}
        self.assertEqual(len(opens), side.PR_MAX)
        for line, url in opens.items():
            self.assertIn("#" + url.rsplit("/", 1)[1], plain[line])
            for column in (1, 5, 34):                          # the bar, the number, the row's far end
                self.assertEqual(side.hit(targets, column, line), ("open", url))
        self.assertEqual([opens[k] for k in sorted(opens)], [p[0] for p in reversed(self.prs)][:side.PR_MAX])
        more = max(opens) + 1                                  # the +N row under them goes nowhere
        self.assertIn("+2", plain[more])
        self.assertIsNone(side.hit(targets, 5, more))

    def test_open_url_hands_only_https_addresses_to_open(self):
        with patch.object(side.subprocess, "Popen") as popen:
            side.open_url("https://github.com/o/r/pull/7")
            self.assertEqual(popen.call_args.args[0], ["open", "https://github.com/o/r/pull/7"])
            popen.reset_mock()
            for bad in ("", None, "file:///etc/passwd", "-a Calculator", "http://x/y", "https://x y", "https://x\"y"):
                side.open_url(bad)
            popen.assert_not_called()


class ArtifactClickTests(unittest.TestCase):
    """A click on an artifact's row opens the artifact in the browser: in Ghostty the panel takes the clicks,
    so the title's OSC 8 link never gets its Cmd+click."""

    def setUp(self):
        self.arts = [[f"https://claude.ai/code/artifact/a{n}", f"아티팩트 {n}"] for n in range(1, 9)]   # oldest first
        for context in (patch.object(side.sl, "session_title", return_value="세션 T0"),
                        patch.object(side.sl, "session_outputs", return_value=([], self.arts, []))):
            context.start()
            self.addCleanup(context.stop)

    def test_each_shown_artifact_row_opens_its_artifact_newest_first(self):
        targets = {}
        lines = side.frame(dict(sessionId="demo", at=side.time.time() * 1000), 34, 40, [], targets)
        plain = [side.sl.ANSI.sub("", line) for line in lines]
        opens = {line: action[1] for line, cells in targets.items() for _, _, action in cells if action[0] == "open"}
        self.assertEqual(len(opens), side.ART_MAX)
        titles = dict(self.arts)
        for line, url in opens.items():
            self.assertIn(titles[url], plain[line])
            for column in (1, 5, 34):                          # the bar, the title, the row's far end
                self.assertEqual(side.hit(targets, column, line), ("open", url))
        self.assertEqual([opens[k] for k in sorted(opens)], [a[0] for a in reversed(self.arts)][:side.ART_MAX])
        more = max(opens) + 1                                  # the +N row under them goes nowhere
        self.assertIn("+2", plain[more])
        self.assertIsNone(side.hit(targets, 5, more))
        with patch.object(side.subprocess, "Popen") as popen:   # open_url takes an artifact's address too
            side.open_url(self.arts[0][0])
            self.assertEqual(popen.call_args.args[0], ["open", self.arts[0][0]])


class AccountTests(unittest.TestCase):
    """The panel's top line: the email of the Claude account logged in on this machine."""

    EMAIL = "someone@example.com"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, ".claude.json")
        for context in (patch.object(side, "ACCOUNT_FILE", self.file),
                        patch.dict(side._account, at=None, email=""),
                        patch.object(side.sl, "session_title", return_value="세션 제목"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        self.feed = dict(sessionId="0123abcd-4567", at=side.time.time() * 1000)
        self.stamp = 1_700_000_000

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f: f.write(text)
        self.stamp += 1                                        # a new mtime each write, however quick
        os.utime(self.file, (self.stamp, self.stamp))

    def plain(self, lines):
        return [side.sl.ANSI.sub("", line) for line in lines]

    def test_the_email_is_the_top_line_above_the_title(self):
        with patch.object(side, "account_email", return_value=self.EMAIL):
            lines = side.frame(self.feed, 34, 40, None, {})
            waiting = side.frame({}, 34, 40, None, {})          # before the session id comes: still on top
        plain = self.plain(lines)
        self.assertTrue(plain[0].endswith(self.EMAIL))
        self.assertIn("세션 제목", plain[1])
        self.assertTrue(self.plain(waiting)[0].endswith(self.EMAIL))
        self.assertIn("기다리는 중", self.plain(waiting)[1])

    def test_a_long_email_is_cut_to_the_width(self):
        long = "a-very-long-mailbox-name@an-example-domain.com"
        with patch.object(side, "account_email", return_value=long):
            line = side.frame(self.feed, 34, 40, None, {})[0]
        self.assertEqual(side.vlen(line), 34)
        self.assertTrue(self.plain([line])[0].endswith("…"))

    def test_no_line_without_an_account_or_with_the_knob_off(self):
        with patch.object(side, "account_email", return_value=""):
            self.assertIn("세션 제목", self.plain(side.frame(self.feed, 34, 40, None, {}))[0])
        with patch.object(side, "account_email", return_value=self.EMAIL), patch.object(side, "ACCOUNT_LINE", False):
            self.assertIn("세션 제목", self.plain(side.frame(self.feed, 34, 40, None, {}))[0])

    def test_the_click_targets_move_down_with_it(self):
        targets = {}
        with patch.object(side, "account_email", return_value=self.EMAIL):
            lines = side.frame(self.feed, 34, 40, [], targets)
        at = next(i for i, line in enumerate(self.plain(lines)) if "0123abcd" in line)
        self.assertEqual(side.hit(targets, 1, at), ("copy", "0123abcd-4567"))

    def test_reads_oauth_account_email_and_again_only_when_the_file_changes(self):
        self.assertEqual(account_email(), "")                  # no file
        self.write(json.dumps({"oauthAccount": {"emailAddress": self.EMAIL}, "projects": {}}))
        self.assertEqual(account_email(), self.EMAIL)
        with patch.object(side.json, "load") as load:          # same file: no new read
            self.assertEqual(account_email(), self.EMAIL)
            load.assert_not_called()
        self.write(json.dumps({"oauthAccount": {"emailAddress": "other@example.com"}}))
        self.assertEqual(account_email(), "other@example.com")

    def test_a_half_written_file_keeps_the_last_email_and_is_read_again(self):
        self.write(json.dumps({"oauthAccount": {"emailAddress": self.EMAIL}}))
        self.assertEqual(account_email(), self.EMAIL)
        self.write('{"oauthAccount": {"emailAdd')
        self.assertEqual(account_email(), self.EMAIL)
        with open(self.file, "w", encoding="utf-8") as f: f.write(json.dumps({"oauthAccount": {"emailAddress": "next@example.com"}}))
        os.utime(self.file, (self.stamp, self.stamp))         # the same mtime as the half-written one
        self.assertEqual(account_email(), "next@example.com")

    def test_logged_out_or_odd_shapes_show_nothing(self):
        for text in ("{}", '{"oauthAccount": null}', '{"oauthAccount": {"emailAddress": 7}}', "[]", "null"):
            self.write(text)
            self.assertEqual(account_email(), "", text)


class TitleTests(unittest.TestCase):
    """The title on top: session-title.py's once the first turn ends, till then this session's Ghostty title."""

    def setUp(self):
        for context in (patch.object(side.sl, "session_outputs", return_value=([], [], [])),
                        patch.dict(os.environ, TERM_PROGRAM="ghostty")):
            context.start()
            self.addCleanup(context.stop)
        self.feed = dict(sessionId="0123abcd-4567", at=side.time.time() * 1000)

    def top(self, rows, saved=""):
        with patch.object(side.sl, "session_title", return_value=saved):
            lines = side.frame(self.feed, 34, 40, rows, {})
        return side.sl.ANSI.sub("", lines[0])

    def here(self, title):
        rows = sessions("T0", "T1")
        rows[1]["title"], rows[1]["is_here"] = title, True
        return rows

    def test_before_the_hook_writes_one_the_terminal_title_stands_in(self):
        self.assertIn("메뉴 아이콘", self.top(self.here("메뉴 아이콘")))

    def test_the_hooks_title_wins_once_written(self):
        self.assertIn("훅 제목", self.top(self.here("메뉴 아이콘"), saved="훅 제목"))
        self.assertNotIn("메뉴 아이콘", self.top(self.here("메뉴 아이콘"), saved="훅 제목"))

    def test_no_title_yet_when_claude_code_has_not_named_it_or_the_session_is_not_found(self):
        self.assertIn("제목 아직 없음", self.top(self.here(side.UNNAMED)))
        self.assertIn("제목 아직 없음", self.top(sessions("T0", "T1")))   # no is_here: another session's title is not ours
        self.assertIn("제목 아직 없음", self.top(None))                    # outside Ghostty


class CopySidTests(unittest.TestCase):
    """A click on the session id pill copies the whole id; the pill shows its first 8 characters."""

    SID = "0123abcd-4567-89ab-cdef-0123456789ab"

    def setUp(self):
        for context in (patch.object(side.sl, "session_title", return_value="세션 제목"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)
        self.feed = dict(sessionId=self.SID, at=side.time.time() * 1000)

    def pill_line(self, lines):
        return next(i for i, line in enumerate(lines) if self.SID[:8] in side.sl.ANSI.sub("", line))

    def test_the_pill_copies_the_whole_id_and_the_button_still_folds(self):
        targets = {}
        lines = side.frame(self.feed, 34, 40, [], targets)
        at = self.pill_line(lines)
        plain = side.sl.ANSI.sub("", lines[at])
        self.assertNotIn(self.SID, plain)                       # the pill keeps showing 8 characters
        pill_end = plain.index(self.SID[:8]) + 8 + 1            # the id's last column and the round cap after it
        for column in (1, 4, pill_end):
            self.assertEqual(side.hit(targets, column, at), ("copy", self.SID))
        self.assertIsNone(side.hit(targets, pill_end + 1, at))
        self.assertEqual(side.hit(targets, 34, at), ("fold",))
        self.assertNotIn("복사됨", plain)

    def test_no_click_no_copy_outside_ghostty(self):
        targets = {}
        side.frame(self.feed, 34, 40, None, targets)
        self.assertFalse(any(action[0] == "copy" for cells in targets.values() for _, _, action in cells))

    def test_after_a_copy_the_pill_says_so_and_still_fits(self):
        targets = {}
        lines = side.frame(self.feed, 34, 40, [], targets, copied=True)
        at = self.pill_line(lines)
        self.assertIn("✓ 복사됨", side.sl.ANSI.sub("", lines[at]))
        self.assertLessEqual(side.vlen(lines[at]), 34)
        self.assertEqual(side.hit(targets, 34, at), ("fold",))
        self.assertEqual(side.hit(targets, 1, at), ("copy", self.SID))
        narrow = side.frame(self.feed, 20, 40, [], {}, copied=True)   # no room: the note stays out, the button stays
        line = side.sl.ANSI.sub("", narrow[self.pill_line(narrow)])
        self.assertNotIn("복사됨", line)
        self.assertIn("접기", line)

    def test_copy_text_uses_pbcopy_then_falls_back_to_osc_52(self):
        with patch.object(side.subprocess, "run") as run, patch.object(side.sys, "stdout") as out:
            run.return_value.returncode = 0
            side.copy_text(self.SID)
            self.assertEqual(run.call_args.args[0], ["pbcopy"])
            self.assertEqual(run.call_args.kwargs["input"], self.SID)
            out.write.assert_not_called()
            run.side_effect = FileNotFoundError                 # no pbcopy (not a Mac)
            side.copy_text(self.SID)
            sent = out.write.call_args.args[0]
        self.assertEqual(sent, f"\033]52;c;{base64.b64encode(self.SID.encode()).decode()}\007")


STATUS = {
    "session_id": "S1", "workspace": {"current_dir": "/work/app"},
    "model": {"id": "claude-opus-5-5", "display_name": "Opus 5.5 (1M context)"}, "effort": {"level": "xhigh"},
    "context_window": {"used_percentage": 16, "context_window_size": 1000000},
    "cost": {"total_cost_usd": 1.66, "total_duration_ms": 222000},
    "rate_limits": {"five_hour": {"used_percentage": 52, "resets_at": "2099-01-01T00:00:00Z"},
                    "seven_day": {"used_percentage": 84, "resets_at": "2099-01-01T00:00:00Z"}},
}
GIT = dict(branch="feat/a-rather-long-branch-name", ahead=2, behind=0, repo="app", top="/work/app", rel=".",
           staged=1, mod=2, untr=0, conf=0)
FABLE = {"model:fable": {"label": "Fable 5.2", "used_percentage": 100, "resets_at": "2099-01-01T00:00:00Z"}}


class StatusTests(unittest.TestCase):
    """What the status line showed, drawn in the panel: under the session id, and 사용량 above the sessions."""

    def setUp(self):
        for context in (patch.object(side.sl, "git_info", return_value=dict(GIT)),
                        patch.object(side.sl, "usage_windows", return_value=dict(FABLE)),
                        patch.object(side.sl, "session_title", return_value="세션 제목"),
                        patch.object(side.sl, "session_outputs", return_value=([], [], []))):
            context.start()
            self.addCleanup(context.stop)

    def plain(self, lines):
        return [side.sl.ANSI.sub("", line) for line in lines]

    def test_session_block_under_the_id_keeps_the_last_column(self):
        lines = side.session_block(STATUS, side.time.time(), 34)
        self.assertTrue(all(side.vlen(line) <= 33 for line in lines))   # a full line loses its last column
        text = self.plain(lines)
        self.assertEqual(len(text), 5)
        self.assertEqual(text[0], "")                                     # room under the session id
        self.assertIn("Opus 5.5" + side.sl.R_CAP, text[1])                # a pill; no "(1M context)"
        self.assertIn("xhigh" + side.sl.R_CAP, text[1])
        self.assertIn(side.sl.bg(side.C["model_bg"]), lines[1])            # the status line's model pill
        self.assertIn("feat/a-rather-long", text[2])
        self.assertNotIn("app", "".join(text))                            # no repository: the 세션 grid groups by it
        self.assertIn(side.fg(side.BRANCH_FG["dirty"]), lines[2])          # orange: there are changes
        self.assertIn("변경 3", text[2])                                  # staged and modified files, together
        self.assertIn("⇡2", text[2])
        self.assertTrue(text[3].startswith("ctx ") and text[3].endswith(" 16%"))
        self.assertEqual(side.vlen(lines[3]), 33)
        self.assertIn("$1.66", text[4])
        self.assertTrue(text[4].endswith("3m42s"))

    def test_a_clean_branch_is_green(self):
        with patch.object(side.sl, "git_info", return_value=dict(GIT, branch="main", ahead=0, staged=0, mod=0)):
            lines = side.session_block(STATUS, side.time.time(), 34)
        self.assertTrue(self.plain(lines)[2].endswith("main"))
        self.assertIn(side.fg(side.BRANCH_FG["clean"]), lines[2])          # green: nothing to commit

    def test_the_figures_carry_the_lines_changed_and_drop_them_when_short_of_room(self):
        busy = dict(STATUS, cost=dict(STATUS["cost"], total_lines_added=120, total_lines_removed=30))
        line = side.figures(busy, side.time.time(), 33)
        self.assertTrue(self.plain([line])[0].endswith("+120 −30"))
        self.assertIn(side.fg(side.C["ok"]) + "+120", line)
        self.assertIn(side.fg(side.C["bad"]) + "−30", line)
        tight = self.plain([side.figures(busy, side.time.time(), 18)])[0]
        self.assertIn("$1.66", tight)
        self.assertNotIn("+120", tight)

    def test_the_time_counts_on_from_statusline_last_write(self):
        text = self.plain(side.session_block(STATUS, side.time.time() - 60, 34))
        self.assertTrue(text[4].endswith("4m42s"))

    def test_usage_rows_line_up_and_turn_orange_then_red(self):
        lines = side.usage_block(STATUS, 34)
        text = self.plain(lines)
        self.assertIn("사용량", text[0])
        self.assertEqual([t.split()[1] for t in text[1:]], ["5h", "7d", "Fable"])
        self.assertTrue(all(side.vlen(line) == 33 for line in lines[1:]))
        self.assertEqual({t.index("%") for t in text[1:]}, {text[1].index("%")})   # the figures in one column
        self.assertIn("\033[1m" + side.fg(side.C["warn"]) + " 52%", lines[1])
        self.assertIn("\033[1m" + side.fg(side.C["bad"]) + " 84%", lines[2])
        self.assertIn("\033[1m" + side.fg(side.C["bad"]) + "100%", lines[3])
        self.assertIn(side.fg(side.C["scoped_label"]) + "Fable", lines[3])   # pink, as on the status line

    def test_a_calm_figure_is_green(self):
        calm = dict(STATUS, rate_limits={"five_hour": {"used_percentage": 12}})
        with patch.object(side.sl, "usage_windows", return_value={}):
            lines = side.usage_block(calm, 34)
        self.assertEqual(len(lines), 2)
        self.assertIn(side.fg(side.C["ok"]) + " 12%", lines[1])
        self.assertNotIn(side.fg(side.C["warn"]), lines[1])

    def test_nothing_known_draws_nothing(self):
        self.assertEqual(side.session_block({}, 0, 34), [])
        with patch.object(side.sl, "usage_windows", return_value={}):
            self.assertEqual(side.usage_block({}, 34), [])

    def test_frame_puts_the_session_above_the_rule_and_usage_above_the_sessions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(side.sl, "STATUS_DIR", tmp):
            Path(tmp, "S1.json").write_text(json.dumps({"at": side.time.time(), "d": STATUS}))
            feed = {"sessionId": "S1", "at": side.time.time() * 1000}
            text = self.plain(side.frame(feed, 34, 80, [], {}))
        rule = next(i for i, t in enumerate(text) if t.startswith("─"))
        self.assertEqual(text[2], "")
        self.assertIn("Opus 5.5", text[3])
        self.assertLess(3, rule)
        usage = next(i for i, t in enumerate(text) if "사용량" in t)
        sessions = next(i for i, t in enumerate(text) if "세션" in t and i > rule)
        self.assertLess(rule, usage)
        self.assertLess(usage, sessions)

    def test_old_status_files_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(side.sl, "STATUS_DIR", tmp):
            old, new = Path(tmp, "old.json"), Path(tmp, "new.json")
            old.write_text("{}"); new.write_text("{}")
            stale = side.time.time() - side.STATUS_KEEP - 10
            os.utime(old, (stale, stale))
            side.prune_status()
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["new.json"])

    def test_statusline_keeps_its_input_for_the_panel_under_the_session_id(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(side.sl, "STATUS_DIR", tmp):
            side.sl.save_status(STATUS)
            side.sl.save_status(dict(STATUS, session_id="../escape"))      # not a file name: nothing written
            with patch.object(side.sl, "SAVE_FOR_PANEL", False): side.sl.save_status(dict(STATUS, session_id="S2"))
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["S1.json"])
            st, at = side.read_status("S1")
        self.assertEqual(st, STATUS)
        self.assertAlmostEqual(at, side.time.time(), delta=5)


class GhosttyPidTests(unittest.TestCase):
    """The panel's Apple events go to the Ghostty it runs in, by its pid: a second Ghostty left with no window can't
    answer instead."""
    GHOSTTY = "/Applications/Ghostty.app/Contents/MacOS/ghostty"
    PS = (f"  700     1 {GHOSTTY}\n  701     1 {GHOSTTY}\n  800   700 /usr/bin/login\n"
          "  900   800 /opt/homebrew/bin/python3\n")

    def setUp(self):
        side.ghostty_pid.cache_clear()
        self.addCleanup(side.ghostty_pid.cache_clear)

    def test_the_ghostty_above_the_panel(self):
        procs = {900: (800, "python3"), 800: (700, "/usr/bin/login"), 700: (1, self.GHOSTTY), 701: (1, self.GHOSTTY)}
        self.assertEqual(side.ghostty_above(procs, 900), 700)
        self.assertIsNone(side.ghostty_above({900: (800, "python3"), 800: (1, "tmux")}, 900))
        self.assertIsNone(side.ghostty_above({}, 900))

    def test_its_pid_and_0_where_none_is_above(self):
        ran = side.subprocess.CompletedProcess([], 0, self.PS, "")
        with patch.object(side.subprocess, "run", return_value=ran), patch.object(side.os, "getpid", return_value=900):
            self.assertEqual(side.ghostty_pid(), 700)
        side.ghostty_pid.cache_clear()
        with patch.object(side.subprocess, "run", return_value=ran), patch.object(side.os, "getpid", return_value=42):
            self.assertEqual(side.ghostty_pid(), 0)

    def test_scripts_target_that_pid_and_the_bundle_id_only_without_one(self):
        self.assertIn("const TARGET = D.descriptorWithProcessIdentifier(700)\n", side.list_script(700))
        self.assertIn("const TARGET = D.descriptorWithBundleIdentifier('com.mitchellh.ghostty')\n", side.list_script(0))
        self.assertNotIn('tell application "Ghostty"', side.list_script(700))

    def test_focus_and_close_go_to_that_ghostty(self):
        with patch.object(side, "ghostty_pid", return_value=700), patch.object(side.subprocess, "Popen") as popen:
            side.focus_terminal("T1")
            side.close_split("T2")
        focus, close = (c.args[0] for c in popen.call_args_list)
        self.assertEqual(focus[:4], ["osascript", "-l", "JavaScript", "-e"])
        self.assertIn("D.descriptorWithProcessIdentifier(700)", focus[4])
        self.assertTrue(focus[4].endswith("send('miscactv')\nsend('GhstFcus', terminal('T1'))"))
        script = close[-1]
        self.assertIn("D.descriptorWithProcessIdentifier(700)", script)
        self.assertTrue(script.endswith("const t = terminal('T2')\nif (value(send('coredoex', t))) send('GhstClos', t)"))

    def test_the_shared_list_is_taken_only_from_the_same_ghostty(self):
        row = "\x1f".join(["W1", "B1", "T1", "✳ 일", "/work"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(side, "FEED_DIR", tmp), \
                patch.dict(side.os.environ, {"TERM_PROGRAM": "ghostty"}), \
                patch.object(side, "ghostty_pid", return_value=700), \
                patch.object(side.subprocess, "run", return_value=side.subprocess.CompletedProcess([], 0, f"{row}\n", "")) as run:
            path = os.path.join(tmp, "ghostty-dirs.txt")
            Path(path).write_text("ghostty 701\n", encoding="utf-8")            # another Ghostty's: no terminals
            self.assertEqual(side.ghostty_terms(), [("W1", "B1", "T1", "✳ 일", "/work")])
            self.assertEqual(run.call_count, 1)
            self.assertIn("D.descriptorWithProcessIdentifier(700)", run.call_args.args[0][-1])
            self.assertEqual(Path(path).read_text(encoding="utf-8"), f"ghostty 700\n{row}\n")
            self.assertEqual(side.ghostty_terms(), [("W1", "B1", "T1", "✳ 일", "/work")])
            self.assertEqual(run.call_count, 1)                                 # its own, fresh: not asked again


if __name__ == "__main__":
    unittest.main()
