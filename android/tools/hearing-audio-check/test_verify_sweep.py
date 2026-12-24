# SPDX-License-Identifier: MIT
import json
import unittest

from verify_sweep import summary


def report(n):
    channel = (n-7) % 2
    r = dict(hz=(250, 500, 1000, 2000, 3000, 4000, 6000, 8000)[(n-7)//2],
             channel=channel, source_peak_dbfs=-66, hint_frame=9600, tile_frames=240,
             decode_lag_frames=240, onset_frame=8880, blocks=181)
    for name in ("input", "decoded"):
        peaks = [None, None]
        peaks[channel] = -65.8
        pulses = []
        for error in (0, 0.02, -0.07):
            shift = 0.001 if name == "input" else error
            pulse = dict(tone_peak_dbfs=-66+shift, vs_source_db=shift, opposite_peak_dbfs=None,
                         opposite_rms_dbfs=None, opposite_rms_db_re_active=None,
                         gap_rms_dbfs=None, gap_tone_peak_dbfs=None)
            if name == "decoded":
                pulse.update(vs_input_db=shift-0.001, gap_rms_dbfs=-140, gap_tone_peak_dbfs=-160)
            pulses.append(pulse)
        r[name] = dict(peak_dbfs_lr=peaks, rail_samples_lr=[0, 0], pulses=pulses,
                       incomplete_centers=0, zero_centers=0, opposite_nonzero_centers=0,
                       incomplete_gaps=0, at_or_below_gap_tone=0)
    return r


def sweep():
    rows = ["ready frames=2400 underruns=0"]
    for n in range(7, 23):
        rows.append(f"command={n} status=0 value=1")
        pair = [f"run={n} " + json.dumps(report(n)), "command=0 status=0 value=181"]
        rows.extend(pair if n % 2 else reversed(pair))
    return rows + ["complete underruns=0"]


class SweepTest(unittest.TestCase):
    def test_all_pulses_ears_and_digital_stages(self):
        result = summary(["--------- beginning of main"] + sweep())
        self.assertEqual(result["blocks"], 181 * 16)
        self.assertEqual(result["max_abs"], dict(input_error_db=.001, codec_error_db=.071,
                                                 total_error_db=.07))
        trials = result["trials"]
        self.assertEqual(len(trials), 16)
        self.assertEqual([r["ear"] for r in trials], list("LR" * 8))
        self.assertEqual(trials[0]["hz"], 250)
        self.assertEqual(trials[-1]["hz"], 8000)
        self.assertEqual(trials[-1]["codec_error_db"], [-.001, .019, -.071])
        self.assertEqual(trials[-1]["decoded"]["max_gap_rms_dbfs"], -140)

    def test_incomplete_duplicate_failed_or_ambiguous_runs(self):
        rows = sweep()
        for data in (rows[:-1], rows*2, rows[1:], rows[:16]+rows[19:],
                     rows[:-1]+["complete underruns=1"]):
            self.assertRaises(ValueError, summary, data)
        for i, bad in ((1, "command=7 status=1 value=1"), (2, "run=7 invalid=-1"),
                       (2, rows[2][:-5]), (2, rows[6]), (3, "command=0 status=0 value=182"),
                       (2, rows[2].replace('{"hz":', '{"hz": 300, "hz":'))):
            self.assertRaises(ValueError, summary, rows[:i]+[bad]+rows[i+1:])

    def test_metadata_and_every_window_must_be_valid(self):
        rows = sweep()
        for path, invalid in (
            (("hz",), 500), (("channel",), False), (("onset_frame",), 4800),
            (("tile_frames",), 120), (("source_peak_dbfs",), -60), (("decode_lag_frames",), 0),
            (("input", "zero_centers"), 1), (("decoded", "at_or_below_gap_tone"), 1),
            (("decoded", "incomplete_gaps"), 1), (("input", "incomplete_centers"), 1),
            (("decoded", "rail_samples_lr"), [0, 1]), (("input", "pulses"), []),
            (("input", "pulses", 2, "tone_peak_dbfs"), None),
            (("decoded", "pulses", 0, "vs_input_db"), float("nan")),
            (("decoded", "pulses", 2, "vs_source_db"), .07),
            (("decoded", "pulses", 1, "gap_rms_dbfs"), -85),
            (("input", "pulses", 2, "opposite_rms_dbfs"), -70),
            (("input", "pulses", 1, "opposite_peak_dbfs"), float("-inf")),
            (("input", "peak_dbfs_lr"), [-66, -67]),
            (("input", "peak_dbfs_lr"), [-100, None]),
            (("input", "peak_dbfs_lr"), [-56, None]),
            (("input", "opposite_nonzero_centers"), 1),
        ):
            with self.subTest(path=path):
                r = report(7)
                target = r
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = invalid
                rows[2] = "run=7 " + json.dumps(r)
                self.assertRaises(ValueError, summary, rows)

    def test_numeric_dither_alone_cannot_validate_a_missing_input(self):
        rows = sweep()
        r = report(7)
        r["input"]["pulses"][0].update(tone_peak_dbfs=-145, vs_source_db=-79)
        r["decoded"]["pulses"][0]["vs_input_db"] = 79
        rows[2] = "run=7 " + json.dumps(r)
        self.assertRaisesRegex(ValueError, "mixer floor", summary, rows)


if __name__ == "__main__":
    unittest.main()
