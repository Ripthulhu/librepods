#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify one raw LibrePodsMeter sweep. All levels are digital, through local decode only."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

FREQUENCIES = (250, 500, 1000, 2000, 3000, 4000, 6000, 8000)
SOURCE = -66.0
SEPARATION = 40  # Analysis guard for gap and opposite-channel leakage, in dB.
QUIET = 20 * math.log10(256 / 2**31)  # Same digital-zero allowance as HearingTrial::silent.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def number(v):
    require(type(v) in (float, int) and math.isfinite(v), "missing or invalid level")
    return v


def levels(stage, channel, before=None):
    for key in ("incomplete_centers", "incomplete_gaps", "zero_centers", "at_or_below_gap_tone"):
        require(type(stage[key]) is int and stage[key] == 0, key)
    rails = stage["rail_samples_lr"]
    require(rails == [0, 0] and all(type(v) is int for v in rails), "clipping or missing rail counts")
    peaks = stage["peak_dbfs_lr"]
    require(len(peaks) == 2 and number(peaks[channel]) < 0, "missing or clipped active channel")
    if before is None:
        require(peaks[channel] <= -59.99999, "input exceeded the native ceiling")
    require(len(stage["pulses"]) == 3, "expected three pulses")
    tones, gaps, opposite = [], [], []
    for i, pulse in enumerate(stage["pulses"]):
        tone = number(pulse["tone_peak_dbfs"])
        # All eight frequencies fit an integer number of cycles in a 100 ms center.
        require(tone - 3.0103 <= peaks[channel], "center exceeds channel peak")
        if before is None:
            require(tone >= QUIET + SEPARATION, "no clear input above the mixer floor")
        tones.append(tone)
        # Native logs round each field separately to six places.
        require(abs(number(pulse["vs_source_db"]) - (tone - SOURCE)) <= 2e-6, "source error mismatch")
        if before is not None:
            require(abs(number(pulse["vs_input_db"]) - (tone - before[i])) <= 2e-6, "codec error mismatch")
        # Null is digital zero here because all windows are complete and active.
        for prefix, samples in (("gap", gaps), ("opposite", opposite)):
            rms = pulse[prefix + "_rms_dbfs"]
            peak = pulse["gap_tone_peak_dbfs" if prefix == "gap" else "opposite_peak_dbfs"]
            if rms is not None:
                require(number(rms) <= tone - 3.0103 - SEPARATION, prefix + " RMS contamination")
                samples.append(rms)
            if peak is not None:
                require(rms is not None and number(peak) <= tone - SEPARATION, prefix + " tone contamination")
        ratio = pulse["opposite_rms_db_re_active"]
        require((ratio is None) == (pulse["opposite_rms_dbfs"] is None), "opposite level mismatch")
        if ratio is not None:
            require(number(ratio) <= -SEPARATION, "opposite channel contamination")
    require(type(stage["opposite_nonzero_centers"]) is int and
            stage["opposite_nonzero_centers"] == len(opposite), "opposite count mismatch")
    if peaks[1-channel] is not None:
        require(number(peaks[1-channel]) <= min(tones) - SEPARATION, "opposite channel peak")
    else:
        require(not opposite, "missing opposite channel peak")
    return dict(tone_peak_dbfs=tones, opposite_channel_peak_dbfs=peaks[1-channel],
                max_gap_rms_dbfs=max(gaps, default=None),
                max_opposite_rms_dbfs=max(opposite, default=None))


def trial(n, lines):
    hz, channel = FREQUENCIES[(n-7)//2], (n-7) % 2
    require(lines[0] == f"command={n} status=0 value=1", "missing or failed Start")
    # The native worker writes asynchronously with respect to the Stop reply.
    stop, report = sorted(lines[1:])
    prefix = f"run={n} "
    require(report.startswith(prefix), "missing or mismatched run")
    r = json.loads(report[len(prefix):], object_pairs_hook=unique_fields)
    blocks = r["blocks"]
    require(type(blocks) is int and 150 <= blocks <= 340 and
            stop == f"command=0 status=0 value={blocks}", "missing Stop or block count mismatch")
    for key, expected in (("hz", hz), ("channel", channel), ("hint_frame", 9600),
                          ("tile_frames", 240), ("decode_lag_frames", 240)):
        require(type(r[key]) is int and r[key] == expected, "wrong " + key)
    require(r["source_peak_dbfs"] == SOURCE, "wrong source level")
    onset = r["onset_frame"]
    require(type(onset) is int and onset % 240 == 0 and abs(onset - 9600) < 4800, "onset at search limit")
    # Last pulse starts 160 tiles later. Its gap uses 50+20 tiles plus one decode tile.
    require(onset + 231*240 <= blocks*480, "truncated last gap")
    source = levels(r["input"], channel)
    decoded = levels(r["decoded"], channel, source["tone_peak_dbfs"])
    x, y = source["tone_peak_dbfs"], decoded["tone_peak_dbfs"]
    return dict(trial=n, ear="LR"[channel], hz=hz, blocks=blocks, onset_ms=onset/48,
                input=source, decoded=decoded, input_error_db=[round(a-SOURCE, 6) for a in x],
                codec_error_db=[round(b-a, 6) for a, b in zip(x, y)],
                total_error_db=[round(b-SOURCE, 6) for b in y])


def summary(lines):
    rows = [s.strip() for s in lines if s.strip() and not s.startswith("--------- beginning of ")]
    require(len(rows) == 50, "expected exactly one 16-trial sweep")
    start = re.fullmatch(r"ready frames=([1-9][0-9]*) underruns=([0-9]+)", rows[0])
    require(start and rows[-1] == "complete underruns=0", "incomplete sweep or playback underrun")
    trials = []
    for i in range(16):
        try:
            trials.append(trial(i+7, rows[1+3*i:4+3*i]))
        except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
            raise ValueError(f"trial {i+7}: {exc}") from exc
    worst = {k: max(abs(v) for row in trials for v in row[k])
             for k in ("input_error_db", "codec_error_db", "total_error_db")}
    return dict(source_peak_dbfs=SOURCE, buffer_frames=int(start[1]), initial_underruns=int(start[2]),
                blocks=sum(row["blocks"] for row in trials), max_abs=worst, trials=trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path, help="raw tagged log, defaults to stdin")
    args = parser.parse_args()
    try:
        data = args.log.read_text(encoding="utf-8-sig").splitlines() if args.log else sys.stdin
        print(json.dumps(summary(data), indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
