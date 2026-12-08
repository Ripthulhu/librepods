#!/usr/bin/env python3
"""Render the public, derived 9B47 swipe traces. No capture or device access.

Example, from this directory:
  python3 plot-swipe-trajectories.py swipe-traces.csv --output swipe-trajectories.svg

Matplotlib 3.10.8 produced the committed SVG. Physical units and end-to-end
latency are deliberately not inferred from these receive-time traces.
"""
from pathlib import Path
import argparse
import collections
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--png", type=Path, help="Optional raster preview")
    args = parser.parse_args()
    groups = collections.OrderedDict()
    with args.data.open(newline="") as source:
        for row in csv.DictReader(source):
            key = (row["capture"], row["side"], row["direction"], row["trace_id"])
            groups.setdefault(key, []).append((float(row["receive_offset_s"]), int(row["trajectory_x100_s16"])))
    expected = {("L015", "up"): 11, ("L015", "down"): 10,
                ("R014", "up"): 3, ("R014", "down"): 3}
    assert collections.Counter((k[0], k[2]) for k in groups) == expected
    for key, samples in groups.items():
        assert samples[0][0] == 0
        assert all(a[0] <= b[0] for a, b in zip(samples, samples[1:]))
        if key[2] == "up":
            assert samples[0][1] < 0 < samples[-1][1]
        else:
            assert samples[0][1] > 0 > samples[-1][1]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "svg.fonttype": "none", "svg.hashsalt": "airpods-pro3-9b47-swipe-v1"})
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.6), sharex=True, sharey=True)
    for row, (capture, side, color) in enumerate((("L015", "Left", "#246b91"), ("R014", "Right", "#b16931"))):
        for col, direction in enumerate(("up", "down")):
            ax = axes[row, col]
            count = expected[(capture, direction)]
            for key, samples in groups.items():
                if key[0] != capture or key[2] != direction:
                    continue
                x, y = zip(*samples)
                ax.plot(x, y, color=color, alpha=.55 if count > 5 else .8,
                        linewidth=1.5, marker=".", markersize=2.5)
            ax.axhline(0, color="#8b9398", linewidth=.8)
            ax.set_xlim(0, .45)
            ax.set_ylim(-380, 380)
            ax.grid(alpha=.16)
            ax.set_title(f"{side} · {count} swipes {direction}", loc="left",
                         fontsize=12, fontweight="bold", color=color)
            ax.text(.98, .95, "negative → positive" if direction == "up" else "positive → negative",
                    transform=ax.transAxes, ha="right", va="top", fontsize=9, color="#48525a")
    for ax in axes[1]:
        ax.set_xlabel("Receive time after first nonzero sample (s)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Signed field at D4 offset 51\n(internal scale ×100; uncalibrated)")
    fig.suptitle("Raw swipe trajectories: separate left and right captures", fontsize=14, y=.985)
    fig.text(.01, .012,
             "Left: Probe 0.1.5 (L015); right: preceding Probe 0.1.4 (R014). Every classified swipe trace is shown.\n"
             "One canonical relay route per capture. The field encoding is verified; physical distance units remain unproven.\n"
             "Aligned phone receive times demonstrate direction, not simultaneous two-bud access or end-to-end latency.",
             fontsize=8, color="#4b555e")
    fig.tight_layout(rect=(0, .10, 1, .95))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, metadata={"Date": None, "Creator": "Matplotlib",
                                      "Description": "Public derived D4 trajectories; source identities are in capture-summary.json."})
    if args.output.suffix.lower() == ".svg":
        # Matplotlib leaves spaces at path-line endings; normalize for text diffs.
        args.output.write_text("\n".join(line.rstrip() for line in args.output.read_text().splitlines()) + "\n")
    if args.png:
        args.png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(args.png, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
