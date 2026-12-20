#!/usr/bin/env python3
"""clips.py - turn one long video (podcast, webinar, talk) into captioned vertical Shorts/Reels.

    python clips.py new <job> <file-or-url>     # jobs/<job>/source.* (a URL needs: pip install yt-dlp)
    python clips.py transcribe <job> [lang]     # transcript.json + transcript.txt (needs faster-whisper,
                                                #   or put the client's subtitles in jobs/<job>/source.srt)
    python clips.py render <job> [n]            # every clip in picks.json (or only clip n) -> out/
    python clips.py pack <job>                  # out/ + posting texts -> <job>-clips.zip for delivery

Choosing the moments is Claude's job (see CLAUDE.md, "Client clip jobs"): read transcript.txt,
pick 30-60 second moments that stand on their own, and write picks.json:

    {"lang": "en", "frame": "crop",
     "clips": [{"start": 754.2, "end": 801.0, "title": "...", "hook": "big text, 2-5 words",
                "caption": "post text for Instagram/TikTok/Shorts", "x": 0.5}]}

frame: "crop" fills the vertical frame from the middle of a wide video (x moves the crop: 0 = left
edge, 1 = right edge, per clip or per job); "fit" shows the whole wide picture over a blurred fill.
"""
import json, re, shutil, subprocess, sys, zipfile
from pathlib import Path

from pipe import ROOT, VIDEO_EXT, AUDIO_EXT, die, run, duration, write_ass, config

JOBS = ROOT / "jobs"
W, H = 1080, 1920


def job(name):
    d = JOBS / name
    if not d.exists():
        have = ", ".join(sorted(p.name for p in JOBS.iterdir())) if JOBS.exists() else "none"
        die(f"no job {name}. Jobs: {have}")
    return d


def source(d):
    for p in sorted(d.glob("source.*")):
        if p.suffix.lower() in VIDEO_EXT + AUDIO_EXT:
            return p
    die(f"no source video in {d}")


# ---------------------------------------------------------------- new
def cmd_new(name, src):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        die("job names use lowercase letters, digits and dashes, e.g. acme-ep12")
    d = JOBS / name
    d.mkdir(parents=True, exist_ok=True)
    if re.match(r"https?://", src):
        if not shutil.which("yt-dlp"):
            die("downloading a link needs yt-dlp:  pip install yt-dlp  (only for videos the client owns)")
        run(["yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]", "--merge-output-format", "mp4",
             "-o", str(d / "source.%(ext)s"), src])
    else:
        p = Path(src).expanduser()
        if not p.exists():
            die(f"{p} not found")
        shutil.copy2(p, d / ("source" + p.suffix.lower()))
        srt = p.with_suffix(".srt")
        if srt.exists():
            shutil.copy2(srt, d / "source.srt")
    s = source(d)
    print(f"jobs/{name}/{s.name}: {duration(s) / 60:.1f} min")


# ---------------------------------------------------------------- transcribe
def srt_words(path):
    """Words from an .srt, each cue's time spread over its words by length."""
    words = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        lines = block.splitlines()
        at = next(i for i, l in enumerate(lines) if "-->" in l)
        text = " ".join(l.strip() for l in lines[at + 1:] if l.strip())
        ws = re.sub(r"<[^>]+>", "", text).split()
        if not ws:
            continue
        weight = [len(w) + 2 for w in ws]
        t, k = a, (b - a) / sum(weight)
        for w, n in zip(ws, weight):
            words.append([round(t, 2), round(t + n * k, 2), w])
            t += n * k
    return words


def cmd_transcribe(name, lang=None):
    d = job(name)
    if (d / "source.srt").exists():
        words = srt_words(d / "source.srt")
        how = "from source.srt"
    else:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            die("pip install faster-whisper  (or put the client's subtitles in the job as source.srt)")
        model = config().get("clip_whisper_model", "small")  # multilingual: English, German, ...
        print(f"transcribing with Whisper '{model}' (a 60-minute video takes a while on a CPU) ...")
        segs, info = WhisperModel(model, device="auto", compute_type="int8").transcribe(
            str(source(d)), language=lang, word_timestamps=True, vad_filter=True)
        words = [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in segs for w in s.words if w.word.strip()]
        how = f"by Whisper, language {info.language}"
    (d / "transcript.json").write_text(json.dumps(words), encoding="utf-8")
    # readable version for choosing moments: one line per sentence, with its start time
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?]$", w[2]) or len(cur) > 40:
            lines.append(f"[{cur[0][0]:8.1f}] {' '.join(x[2] for x in cur)}")
            cur = []
    if cur:
        lines.append(f"[{cur[0][0]:8.1f}] {' '.join(x[2] for x in cur)}")
    (d / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"transcript: {len(words)} words, {len(lines)} sentences ({how}) -> jobs/{name}/transcript.txt")


# ---------------------------------------------------------------- render
def snap(words, start, end):
    """Move start/end to the nearest word boundaries so a clip never cuts a word in half."""
    s = min(words, key=lambda w: abs(w[0] - start))[0] if words else start
    e = min(words, key=lambda w: abs(w[1] - end))[1] if words else end
    return max(0, s - 0.15), e + 0.25


def cmd_render(name, only=None):
    d = job(name)
    if not (d / "picks.json").exists():
        die("no picks.json yet: Claude chooses the moments from transcript.txt first")
    picks = json.loads((d / "picks.json").read_text(encoding="utf-8"))
    words = json.loads((d / "transcript.json").read_text(encoding="utf-8")) if (d / "transcript.json").exists() else []
    src = source(d)
    info = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                "-of", "csv=p=0", str(src)]).strip()
    sw, sh = (int(x) for x in info.split(",")[:2]) if info else (0, 0)
    out = d / "out"
    out.mkdir(exist_ok=True)
    font = config()["caption_font"]
    for n, c in enumerate(picks["clips"], 1):
        if only and str(n) != str(only):
            continue
        a, b = snap(words, float(c["start"]), float(c["end"]))
        if not 5 <= b - a <= 180:
            die(f"clip {n}: {b - a:.0f} s long; keep clips between 5 and 180 seconds")
        cw = [[w[0] - a, w[1] - a, w[2]] for w in words if w[0] >= a - 0.05 and w[1] <= b + 0.05]
        slug = re.sub(r"[^a-z0-9]+", "-", c.get("title", f"clip {n}").lower()).strip("-")[:40] or f"clip-{n}"
        stem = f"{n:02d}-{slug}"
        write_ass(out / f"{stem}.ass", cw, W, H, font, c.get("hook"), upper=picks.get("upper", True))
        frame = c.get("frame", picks.get("frame", "crop"))
        x = float(c.get("x", picks.get("x", 0.5)))
        if not sw:  # audio only (a podcast without video): captions on a plain background
            vf = None
            inputs = ["-f", "lavfi", "-i", f"color=c=0x16191c:s={W}x{H}:r=30", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", str(src)]
            fc = f"[0:v]ass={stem}.ass,format=yuv420p[v]"
            amap = "1:a"
        else:
            inputs = ["-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", str(src)]
            amap = "0:a"
            if frame == "fit" or sh >= sw:
                fc = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                      f"boxblur=30:2,eq=brightness=-0.15[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
                      f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,ass={stem}.ass,format=yuv420p[v]")
            else:  # crop a vertical slice out of the wide picture
                fc = (f"[0:v]scale=-2:{H},crop={W}:{H}:(iw-{W})*{min(max(x, 0), 1):.3f}:0,setsar=1,"
                      f"ass={stem}.ass,format=yuv420p[v]")
        run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", amap,
             "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-t", f"{b - a:.2f}",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", f"{stem}.mp4"], cwd=out)
        (out / f"{stem}.ass").unlink()
        print(f"  {stem}.mp4  {b - a:.0f} s  ({frame})")
    write_posting(d, picks)


def write_posting(d, picks):
    rows = [f"# Clips for {d.name}\n"]
    for n, c in enumerate(picks["clips"], 1):
        rows.append(f"## {n}. {c.get('title', '')}\n\n{c.get('caption', '')}\n")
    (d / "out" / "posting.md").write_text("\n".join(rows), encoding="utf-8")


def cmd_pack(name):
    d = job(name)
    files = sorted((d / "out").glob("*.mp4")) + [d / "out" / "posting.md"]
    if len(files) < 2:
        die("nothing rendered yet")
    z = d / f"{name}-clips.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
        for f in files:
            zf.write(f, f.name)
    print(f"{z.relative_to(ROOT)}: {len(files) - 1} clips, {z.stat().st_size / 1e6:.0f} MB. Upload it to a "
          f"shared folder (Google Drive, Dropbox) and send the client the link, or attach it on Fiverr.")


COMMANDS = {"new": (cmd_new, 2), "transcribe": (cmd_transcribe, 1), "render": (cmd_render, 1), "pack": (cmd_pack, 1)}

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    fn, need = COMMANDS[a[0]]
    if len(a) - 1 < need:
        die("missing arguments; run  python clips.py  for usage")
    fn(*a[1:])
