"""Convert an Apple Health export into the RUNNER 26 run list.

Usage:
  python3 health_to_runs.py <export.zip|export.xml> [--since 2024-09-15] [--write path/to/index.html]
"""
import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

RUNNING = "HKWorkoutActivityTypeRunning"
DISTANCE = "HKQuantityTypeIdentifierDistanceWalkingRunning"
HEART_RATE = "HKQuantityTypeIdentifierHeartRate"
KM_PER_UNIT = {"km": 1.0, "m": 0.001, "mi": 1.609344}
MIN_PER_UNIT = {"min": 1.0, "s": 1 / 60, "hr": 60.0, "h": 60.0}


def open_export(path):
    if not path.lower().endswith(".zip"):
        return open(path, "rb")
    archive = zipfile.ZipFile(path)
    candidates = [
        info for info in archive.infolist()
        if info.filename.lower().endswith(".xml")
        and "cda" not in info.filename.lower()
        and "/" not in info.filename.rstrip("/").split("apple_health_export/", 1)[-1]
    ]
    if not candidates:
        sys.exit("zip 中没有找到健康导出 xml")
    return archive.open(max(candidates, key=lambda info: info.file_size))


def parse_workout(elem):
    km = None
    hr = None
    for stat in elem.iter("WorkoutStatistics"):
        kind = stat.get("type")
        if kind == DISTANCE and stat.get("sum"):
            km = float(stat.get("sum")) * KM_PER_UNIT.get(stat.get("unit"), 1.0)
        elif kind == HEART_RATE and stat.get("average"):
            hr = round(float(stat.get("average")))
    if km is None and elem.get("totalDistance"):
        km = float(elem.get("totalDistance")) * KM_PER_UNIT.get(elem.get("totalDistanceUnit"), 1.0)
    if km is None:
        return None
    minutes = float(elem.get("duration")) * MIN_PER_UNIT.get(elem.get("durationUnit"), 1.0)
    return {"t": elem.get("startDate")[:16], "km": round(km, 2), "min": round(minutes, 1), "hr": hr}


def read_runs(path):
    runs = []
    with open_export(path) as stream:
        for _, elem in ET.iterparse(stream, events=("end",)):
            if elem.tag == "Workout":
                if elem.get("workoutActivityType") == RUNNING:
                    run = parse_workout(elem)
                    if run:
                        runs.append(run)
                elem.clear()
            elif elem.tag == "Record":
                elem.clear()
    unique = {run["t"]: run for run in runs}
    return [unique[key] for key in sorted(unique)]


def write_baseline(html_path, runs):
    with open(html_path, encoding="utf-8") as handle:
        html = handle.read()
    pattern = re.compile(r"const BASELINE = (\[.*?\]);", re.S)
    match = pattern.search(html)
    if not match:
        sys.exit("index.html 中没有找到 const BASELINE")
    old_times = {run["t"] for run in json.loads(match.group(1))}
    payload = json.dumps(runs, ensure_ascii=False, separators=(",", ":"))
    html = html[: match.start()] + "const BASELINE = " + payload + ";" + html[match.end():]
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(html)
    return [run for run in runs if run["t"] not in old_times], len(old_times)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("export")
    parser.add_argument("--since", metavar="YYYY-MM-DD")
    parser.add_argument("--write", metavar="INDEX_HTML")
    args = parser.parse_args()
    runs = read_runs(args.export)
    if args.since:
        runs = [run for run in runs if run["t"] >= args.since]
    if not runs:
        sys.exit("导出中没有跑步记录")
    total = sum(run["km"] for run in runs)
    print(f"跑步 {len(runs)} 次，累计 {total:.1f} km，{runs[0]['t']} → {runs[-1]['t']}", file=sys.stderr)
    if args.write:
        added, previous = write_baseline(args.write, runs)
        print(f"已写入 {args.write}：原 {previous} 条 → 现 {len(runs)} 条，新增 {len(added)} 条", file=sys.stderr)
        for run in added:
            print(f"  + {run['t']}  {run['km']} km  {run['min']} min  HR {run['hr']}", file=sys.stderr)
    else:
        print(json.dumps(runs, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
