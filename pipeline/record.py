#!/usr/bin/env python3
"""record.py - tap through a trick on the Android emulator and screen-record it into clips/.

    python record.py devices                  # is the emulator connected?
    python record.py prep                     # clean status bar (12:00, full battery), show taps
    python record.py inspect                  # list what is on screen now: text, descriptions, ids
    python record.py screenshot [file.png]    # save what is on screen now
    python record.py try <video> <shot>       # run one shot WITHOUT recording (to test it)
    python record.py record <video> [shot]    # run and record every shot (or one) into clips/

Shots live in video.json under "shots" (see CLAUDE.md, "Recording shots"). Each shot is one
clip: recording starts, the steps run at a human pace with taps shown, recording stops, and
the file is saved as videos/<video>/clips/<NN>-<name>.mp4.

Needs: adb (Android platform-tools) and `pip install uiautomator2`. Start the emulator first
(see README, "Automatic recording").
"""
import json, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIDEOS = ROOT / "videos"
PAUSE = 0.9  # seconds between steps, so viewers can follow each tap
REC_LAG = 0.35  # seconds between starting screenrecord and its first frame (tune if zooms land early/late)
TAPLOG = None  # while recording: {"t0": start time, "taps": [...]}, used for automatic zoom


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def adb(*args, check=True):
    if not shutil.which("adb"):
        die("adb not found: run the setup in README, 'Automatic recording'")
    r = subprocess.run(["adb", *args], capture_output=True, text=True)
    if check and r.returncode:
        die(f"adb {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def device():
    try:
        import uiautomator2 as u2
    except ImportError:
        die("pip install uiautomator2")
    if "\tdevice" not in adb("devices"):
        die("no emulator connected: start it with  emulator -avd pocket  (README)")
    d = u2.connect()
    d.implicitly_wait(10)
    return d


# ---------------------------------------------------------------- screen info
def cmd_devices():
    print(adb("devices").strip())


def cmd_prep():
    adb("shell", "settings", "put", "system", "show_touches", "1")
    adb("shell", "settings", "put", "global", "sysui_demo_allowed", "1")
    demo = [("enter", {}), ("clock", {"hhmm": "1200"}), ("battery", {"level": "100", "plugged": "false"}),
            ("network", {"wifi": "show", "level": "4"}),
            ("notifications", {"visible": "false"})]
    for cmd, extras in demo:
        a = ["shell", "am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command", cmd]
        for k, v in extras.items():
            a += ["-e", k, v]
        adb(*a, check=False)
    print("status bar cleaned (12:00, full battery, no notifications), taps shown")


def cmd_unprep():
    adb("shell", "am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command", "exit", check=False)
    adb("shell", "settings", "put", "system", "show_touches", "0")
    print("demo mode off")


def cmd_inspect():
    """Print the clickable and labelled things on screen, for writing selectors."""
    d = device()
    xml = d.dump_hierarchy()
    W, H = d.window_size()
    seen = 0
    for m in re.finditer(r"<node [^>]*>", xml):
        n = m.group(0)
        get = lambda k: (re.search(fr'{k}="([^"]*)"', n) or [None, ""])[1]
        text, desc, rid = get("text"), get("content-desc"), get("resource-id")
        if not (text or desc) and get("clickable") != "true":
            continue
        b = re.findall(r"\d+", get("bounds"))
        where = ""
        if len(b) == 4:
            x, y = (int(b[0]) + int(b[2])) / 2 / W, (int(b[1]) + int(b[3])) / 2 / H
            where = f"at ({x:.2f}, {y:.2f})"
        bits = [f'text="{text}"' if text else "", f'desc="{desc}"' if desc else "",
                f"id={rid.split('/')[-1]}" if rid else "", "clickable" if get("clickable") == "true" else ""]
        print(f"  {' '.join(b for b in bits if b):<70} {where}")
        seen += 1
    print(f"{seen} elements. Current app: {d.app_current().get('package')}")


def cmd_screenshot(path="screen.png"):
    device().screenshot(path)
    print(f"saved {path}")


# ---------------------------------------------------------------- steps
def find(d, sel):
    """sel: {"text": ...} | {"text_contains": ...} | {"desc": ...} | {"desc_contains": ...} | {"id": ...}"""
    keys = {"text": "text", "text_contains": "textContains", "desc": "description",
            "desc_contains": "descriptionContains", "id": "resourceIdMatches"}
    kw = {}
    for k, v in sel.items():
        if k not in keys:
            die(f"unknown selector key {k!r}; use one of {', '.join(keys)}")
        kw[keys[k]] = f".*{re.escape(v)}$" if k == "id" else v
    return d(**kw)


def push_media(local):
    src = (ROOT / local).resolve()
    if not src.exists():
        die(f"push: {local} not found")
    dst = f"/sdcard/DCIM/Camera/{src.name}"
    adb("push", str(src), dst)
    # make the gallery notice the new file (two methods: newer and older Android versions)
    adb("shell", "content", "call", "--uri", "content://media", "--method", "scan_volume",
        "--arg", "external_primary", check=False)
    adb("shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d", f"file://{dst}", check=False)
    time.sleep(1.5)


def log_tap(box, W, H):
    """Remember where and when a tap happened, as screen fractions, for the zoom in pipe.py."""
    if TAPLOG is not None:
        l, t, r, b = box
        TAPLOG["taps"].append({"t": round(time.time() - TAPLOG["t0"], 2),
                               "box": [round(l / W, 4), round(t / H, 4), round(r / W, 4), round(b / H, 4)]})


def bounds(el):
    b = el.info.get("bounds") or {}
    return b.get("left", 0), b.get("top", 0), b.get("right", 0), b.get("bottom", 0)


def run_steps(d, steps, pace=PAUSE):
    W, H = d.window_size()
    for i, s in enumerate(steps, 1):
        k = next(iter(s))
        v = s[k]
        label = f"  step {i}: {k} {json.dumps(v)[:60]}"
        print(label)
        if k == "open":            # {"open": "com.google.android.googlequicksearchbox"}
            d.app_start(v, stop=s.get("fresh", False))
        elif k == "tap":           # {"tap": {"text": "Translate"}}
            el = find(d, v)
            if not el.wait(timeout=s.get("timeout", 10)):
                d.screenshot(str(ROOT / "failed.png"))
                die(f"step {i}: could not find {v} (screen saved to failed.png; run inspect)")
            if s.get("zoom", True):
                log_tap(bounds(el), W, H)
            el.click()
        elif k == "tap_at":        # {"tap_at": [0.5, 0.9]}  fractions of the screen
            if s.get("zoom", True):
                log_tap((v[0] * W - 60, v[1] * H - 60, v[0] * W + 60, v[1] * H + 60), W, H)
            d.click(int(v[0] * W), int(v[1] * H))
        elif k == "long_press":    # {"long_press": {"text": "..."}}
            el = find(d, v)
            if s.get("zoom", True):
                log_tap(bounds(el), W, H)
            el.long_click(duration=1.0)
        elif k == "wait_for":      # {"wait_for": {"text_contains": "Translate"}, "timeout": 15}
            if not find(d, v).wait(timeout=s.get("timeout", 15)):
                d.screenshot(str(ROOT / "failed.png"))
                die(f"step {i}: {v} never appeared (screen saved to failed.png)")
        elif k == "type":          # {"type": "text to type"} - typed at a readable speed
            for chunk in re.findall(r".{1,6}", v, flags=re.S):
                d.send_keys(chunk, clear=False)
                time.sleep(s.get("char_delay", 0.05) * len(chunk))
        elif k == "key":           # {"key": "back" | "home" | "enter" | "recent"}
            d.press(v)
        elif k == "swipe":         # {"swipe": "up" | "down" | "left" | "right"}
            d.swipe_ext(v, scale=s.get("scale", 0.6))
        elif k == "sleep":         # {"sleep": 2.5}  hold on a result so viewers can read it
            time.sleep(v)
            continue
        elif k == "push":          # {"push": "assets/menu-fr.jpg"}  put an image in the gallery
            push_media(v)
            continue
        else:
            die(f"step {i}: unknown step {k!r} (see CLAUDE.md, 'Recording shots')")
        time.sleep(s.get("pause", pace))


# ---------------------------------------------------------------- record
def shots_of(name):
    p = VIDEOS / name / "video.json"
    if not p.exists():
        die(f"no {p}")
    shots = json.loads(p.read_text(encoding="utf-8")).get("shots")
    if not shots:
        die(f"{name}/video.json has no 'shots' yet. Ask Claude to write them (CLAUDE.md, 'Recording shots')")
    return shots


def pick(shots, which):
    if which is None:
        return list(enumerate(shots, 1))
    for i, s in enumerate(shots, 1):
        if which in (str(i), s.get("name")):
            return [(i, s)]
    die(f"no shot {which!r}; shots are: {', '.join(s.get('name', str(i)) for i, s in enumerate(shots, 1))}")


def cmd_try(name, which):
    d = device()
    for i, s in pick(shots_of(name), which):
        print(f"shot {i} ({s.get('name', '')}) - not recording")
        for p in s.get("setup", []):
            run_steps(d, [p], pace=0.3)
        run_steps(d, s["steps"])
    print("ok - every step worked")


def cmd_record(name, which=None):
    global TAPLOG
    d = device()
    cmd_prep()
    out = VIDEOS / name / "clips"
    out.mkdir(parents=True, exist_ok=True)
    for i, s in pick(shots_of(name), which):
        nm = re.sub(r"[^a-z0-9]+", "-", s.get("name", "shot").lower()).strip("-")
        print(f"shot {i} ({nm})")
        run_steps(d, s.get("setup", []), pace=0.3)  # off camera: get to the starting screen
        time.sleep(1)
        remote = "/sdcard/pocket_shot.mp4"
        adb("shell", "rm", "-f", remote, check=False)
        rec = subprocess.Popen(["adb", "shell", "screenrecord", "--bit-rate", "8000000", remote])
        TAPLOG = {"t0": time.time() + REC_LAG, "taps": []}
        time.sleep(1.2)  # screenrecord needs a moment before the first frame
        try:
            run_steps(d, s["steps"])
            time.sleep(s.get("hold", 1.5))
        finally:
            taps, TAPLOG = TAPLOG["taps"], None
            adb("shell", "pkill", "-INT", "screenrecord", check=False)
            try:
                rec.wait(timeout=10)
            except subprocess.TimeoutExpired:
                rec.kill()
            time.sleep(1.5)  # let the file finish writing
        dst = out / f"{i:02d}-{nm}.mp4"
        adb("pull", remote, str(dst))
        dst.with_suffix(".json").write_text(json.dumps({"taps": taps}, indent=1), encoding="utf-8")
        print(f"  saved {dst.relative_to(ROOT)} ({len(taps)} taps logged for zoom)")
    print("done. Watch the clips, then: python pipe.py make " + name)


if __name__ == "__main__":
    a = sys.argv[1:]
    cmds = {"devices": (cmd_devices, 0), "prep": (cmd_prep, 0), "unprep": (cmd_unprep, 0),
            "inspect": (cmd_inspect, 0), "screenshot": (cmd_screenshot, -1),
            "try": (cmd_try, 2), "record": (cmd_record, -2)}
    if not a or a[0] not in cmds:
        print(__doc__)
        sys.exit(1)
    fn, n = cmds[a[0]]
    args = a[1:]
    if n >= 0 and len(args) != n:
        die("wrong arguments; run  python record.py  for usage")
    if n == -2 and not args:
        die("usage: python record.py record <video> [shot]")
    fn(*args)
