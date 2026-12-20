#!/usr/bin/env python3
"""pipe.py - turn a video folder into a finished, uploadable YouTube video.

    python pipe.py check                 # is everything installed and configured?
    python pipe.py lint   <video>        # score the hook, lint the title + thumbnail pair
    python pipe.py voice  <video>        # make voice.mp3 (own / changer / tts, see config.json)
    python pipe.py captions <video>      # make captions.ass from the voice
    python pipe.py build  <video>        # clips + voice + captions -> final.mp4
    python pipe.py thumb  <video>        # thumbnail.png (long videos)
    python pipe.py make   <video>        # voice + captions + build + thumb
    python pipe.py upload <video>        # upload to YouTube as PRIVATE (or scheduled)

  Weekly batch:
    python pipe.py sheet                 # plans/recording-sheet.html: all scripts to read in one sitting
    python pipe.py intake ~/Downloads    # file AirDropped voice memos (s4.m4a ...) and photos into place
    python pipe.py status                # what each video has and still needs
    python pipe.py schedule [YYYY-MM-DD] [HH:MM]   # one video a day, saved as publish_at

<video> is a folder name under videos/, e.g. s1-menu-translate.

Each video folder holds:
    video.json        script, title, description, tags (Claude writes this)
    clips/            your screen recordings, played in name order (01.mp4, 02.mp4, ...)
    voice_raw.*       your own voice recording (voice modes "own" and "changer")

Nothing is ever made public by this tool. Uploads are private or scheduled; you press Publish.
"""
import json, math, os, re, shutil, subprocess, sys, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIDEOS = ROOT / "videos"
CONFIG = ROOT / "config.json"
SKILLS = ROOT.parent / "skills"
SIZES = {"short": (1080, 1920), "long": (1920, 1080)}
AUDIO_EXT = (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".amr", ".3gp", ".webm")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".3gp")


# ---------------------------------------------------------------- helpers
def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def config():
    cfg = {"voice_mode": "own", "elevenlabs_voice_id": "", "elevenlabs_model": "",
           "whisper_model": "base.en", "caption_font": "Arial", "trim_silence": True}
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    cfg["elevenlabs_api_key"] = os.environ.get("ELEVENLABS_API_KEY") or cfg.get("elevenlabs_api_key", "")
    return cfg


def video_dir(name):
    d = VIDEOS / name
    if not (d / "video.json").exists():
        have = ", ".join(sorted(p.name for p in VIDEOS.iterdir() if p.is_dir())) if VIDEOS.exists() else "none"
        die(f"no videos/{name}/video.json. Videos you have: {have}")
    return d


def meta(d):
    m = json.loads((d / "video.json").read_text(encoding="utf-8"))
    if m.get("type") not in SIZES:
        die(f"{d.name}/video.json: type must be 'short' or 'long'")
    return m


def script_text(m):
    return " ".join(b["say"].strip() for b in m["script"])


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-3000:], file=sys.stderr)
        die("command failed: " + " ".join(str(c) for c in cmd[:6]) + " ...")
    return r.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def find(d, stem, exts):
    for e in exts:
        for p in (d / (stem + e), d / (stem + e.upper())):
            if p.exists():
                return p
    return None


def clips(d):
    c = d / "clips"
    return sorted(p for p in c.iterdir() if p.suffix.lower() in VIDEO_EXT) if c.exists() else []


# ---------------------------------------------------------------- check / lint
def cmd_check(_=None):
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        print(f"  {tool:<14} {'ok' if found else 'MISSING - install ffmpeg (see README)'}")
        ok &= bool(found)
    for mod, why in (("PIL", "thumbnails (pip install -r requirements.txt)"),
                     ("faster_whisper", "exact caption timing (optional; falls back to estimated timing)"),
                     ("googleapiclient", "uploading (pip install -r requirements.txt)")):
        try:
            __import__(mod)
            print(f"  {mod:<14} ok")
        except ImportError:
            print(f"  {mod:<14} missing - needed for {why}")
    cfg = config()
    print(f"  voice_mode     {cfg['voice_mode']}")
    if cfg["voice_mode"] in ("tts", "changer"):
        print(f"  ElevenLabs key {'set' if cfg['elevenlabs_api_key'] else 'MISSING (set ELEVENLABS_API_KEY)'}")
        print(f"  voice id       {cfg['elevenlabs_voice_id'] or 'MISSING (elevenlabs_voice_id in config.json)'}")
    print(f"  client_secret  {'found' if (ROOT / 'client_secret.json').exists() else 'missing - needed only for upload'}")
    vids = sorted(p.name for p in VIDEOS.iterdir() if (p / "video.json").exists()) if VIDEOS.exists() else []
    for v in vids:
        d = VIDEOS / v
        state = [s for s, f in (("clips", bool(clips(d))), ("voice", (d / "voice.mp3").exists()),
                                ("final", (d / "final.mp4").exists())) if f]
        print(f"  video {v:<28} {', '.join(state) or 'script only'}")
    print("ready" if ok else "fix the MISSING lines above first")


def cmd_lint(name):
    d = video_dir(name)
    m = meta(d)
    hook = m["script"][0]["say"]
    tools = [(SKILLS / "yt-script" / "hookscore.py", ["--hook", hook]),
             (SKILLS / "yt-package" / "title.py", ["--title", m["title"], "--thumb", m.get("thumb_text", "")])]
    for tool, args in tools:
        if tool.exists():
            print(subprocess.run([sys.executable, str(tool)] + args, capture_output=True, text=True).stdout)
        else:
            print(f"(skipped {tool.name}: skills folder not found next to pipeline/)")
    words = len(script_text(m).split())
    print(f"script: {words} words, about {words / 150 * 60:.0f} s spoken at 150 wpm")
    if m["type"] == "short" and words > 150:
        print("WARNING: long for a Short. Aim for under 130 words.")


# ---------------------------------------------------------------- voice
def elevenlabs(path, cfg, files=None, payload=None):
    if not cfg["elevenlabs_api_key"] or not cfg["elevenlabs_voice_id"]:
        die("voice_mode needs ELEVENLABS_API_KEY and elevenlabs_voice_id in config.json")
    url = f"https://api.elevenlabs.io/v1/{path}/{cfg['elevenlabs_voice_id']}?output_format=mp3_44100_128"
    headers = {"xi-api-key": cfg["elevenlabs_api_key"], "accept": "audio/mpeg"}
    if files:  # multipart form for speech-to-speech
        b = uuid.uuid4().hex
        body = b""
        for k, v in payload.items():
            body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, p in files.items():
            body += (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{p.name}"\r\n'
                     f'Content-Type: application/octet-stream\r\n\r\n').encode() + p.read_bytes() + b"\r\n"
        body += f"--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    else:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        die(f"ElevenLabs said {e.code}: {e.read()[:400].decode(errors='replace')}")


def cmd_voice(name):
    d = video_dir(name)
    m, cfg = meta(d), config()
    mode = cfg["voice_mode"]
    raw = find(d, "voice_raw", AUDIO_EXT)
    tmp = d / "voice_tmp.mp3"
    if mode == "own":
        if not raw:
            die(f"put your recording in videos/{name}/ as voice_raw.m4a (or .mp3/.wav)")
        run(["ffmpeg", "-y", "-i", str(raw), "-ac", "1", "-ar", "44100", str(tmp)])
    elif mode == "changer":
        if not raw:
            die(f"voice_mode 'changer' needs your recording in videos/{name}/voice_raw.m4a")
        model = cfg["elevenlabs_model"] or "eleven_multilingual_sts_v2"
        print("sending your recording through the ElevenLabs voice changer ...")
        tmp.write_bytes(elevenlabs("speech-to-speech", cfg, files={"audio": raw},
                                   payload={"model_id": model, "remove_background_noise": "true"}))
    elif mode == "tts":
        model = cfg["elevenlabs_model"] or "eleven_multilingual_v2"
        print("generating the voice from the script with ElevenLabs ...")
        tmp.write_bytes(elevenlabs("text-to-speech", cfg, payload={
            "text": script_text(m), "model_id": model,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.8}}))
    else:
        die("voice_mode must be own, changer or tts")
    af = ["highpass=f=80"]
    if cfg["trim_silence"]:  # shorten every pause over 0.4 s down to 0.25 s
        af.append("silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:"
                  "stop_duration=0.4:stop_threshold=-45dB:stop_silence=0.25")
    af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    run(["ffmpeg", "-y", "-i", str(tmp), "-af", ",".join(af), "-ar", "44100", "-b:a", "192k",
         str(d / "voice.mp3")])
    tmp.unlink(missing_ok=True)
    print(f"voice.mp3: {duration(d / 'voice.mp3'):.1f} s ({mode})")


# ---------------------------------------------------------------- captions
def words_timed(d, m, cfg):
    """[(start, end, word)] - Whisper if installed, otherwise spread the script over the audio."""
    voice = d / "voice.mp3"
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(cfg["whisper_model"], device="auto", compute_type="int8")
        segs, _ = model.transcribe(str(voice), word_timestamps=True, initial_prompt=script_text(m)[:400])
        out = [(w.start, w.end, w.word.strip()) for s in segs for w in s.words if w.word.strip()]
        if out:
            print(f"captions timed by Whisper ({len(out)} words)")
            return out
    except ImportError:
        print("faster-whisper not installed: estimating caption timing from the script")
    words = script_text(m).split()
    total = duration(voice)
    weight = [len(w) + 2 for w in words]
    scale, t, out = total / sum(weight), 0.0, []
    for w, k in zip(words, weight):
        out.append((t, t + k * scale, w))
        t += k * scale
    return out


def ass_time(t):
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_escape(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def write_ass(path, words, W, H, font="Arial", hook=None, upper=None):
    """Write burned-in captions: [(start, end, word)] -> an .ass file sized W x H.
    Vertical video gets big upper-case captions, 3 words at a time; wide video, 5 in normal case."""
    short = H > W
    upper = short if upper is None else upper
    size, per, margin = (84, 3, 620) if short else (64, 5, 70)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{7 if short else 5},2,2,60,60,{margin},1
Style: Hook,{font},{int(size * 1.25)},&H00FFFFFF,&H00FFFFFF,&H001A25E8,&H001A25E8,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,{260 if short else 90},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if hook:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(2.5)},Hook,,0,0,0,,{ass_escape(hook.upper())}")
    i = 0
    while i < len(words):
        chunk = words[i:i + per]
        # break a chunk early after sentence punctuation so captions follow the speech
        for j, w in enumerate(chunk[:-1]):
            if re.search(r"[.!?,:]$", w[2]):
                chunk = chunk[:j + 1]
                break
        text = ass_escape(" ".join(w[2] for w in chunk))
        if upper:
            text = text.upper()
        end = words[i + len(chunk)][0] if i + len(chunk) < len(words) else max(chunk[-1][1], chunk[0][0] + 0.3)
        lines.append(f"Dialogue: 0,{ass_time(chunk[0][0])},{ass_time(end)},Cap,,0,0,0,,{text}")
        i += len(chunk)
    Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def cmd_captions(name):
    d = video_dir(name)
    m, cfg = meta(d), config()
    if not (d / "voice.mp3").exists():
        die("run voice first")
    W, H = SIZES[m["type"]]
    n = write_ass(d / "captions.ass", words_timed(d, m, cfg), W, H, cfg["caption_font"],
                  m.get("hook_text") or m.get("thumb_text"))
    print(f"captions.ass: {n} lines")


# ---------------------------------------------------------------- build
def zoom_filter(clip, m):
    """Zoom in on each logged tap and box the tapped button, from the clip's .json sidecar (record.py)."""
    side = clip.with_suffix(".json")
    if m.get("zoom") is False or not side.exists():
        return ""
    taps = json.loads(side.read_text(encoding="utf-8")).get("taps", [])
    if not taps:
        return ""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
               "-of", "csv=p=0", str(clip)]).strip().split(",")
    cw, ch = int(out[0]) // 2 * 2, int(out[1]) // 2 * 2
    Z = m.get("zoom_amount", 0.6)  # 0.6 = 1.6x at the peak
    boxes, bumps, cxs, cys = [], [], [], []
    for tp in taps:
        T = tp["t"]
        l, t, r, b = tp["box"]
        pad = 0.01
        boxes.append(f"drawbox=x={(l - pad) * cw:.0f}:y={(t - pad) * ch:.0f}:w={(r - l + 2 * pad) * cw:.0f}:"
                     f"h={(b - t + 2 * pad) * ch:.0f}:color=0xE8251A@0.95:t=8:enable='between(t,{T - 0.15:.2f},{T + 1.2:.2f})'")
        # ramps in over 0.35 s before the tap, holds, ramps out by 1.8 s after it
        bumps.append(f"max(0,min(1,min((it-{T - 0.55:.2f})/0.35,({T + 1.8:.2f}-it)/0.4)))")
        cxs.append((l + r) / 2)
        cys.append((t + b) / 2)
    def nest(fn, xs):
        return xs[0] if len(xs) == 1 else f"{fn}({xs[0]},{nest(fn, xs[1:])})"
    def pick(vals):  # the centre of whichever tap is zooming now
        e = "0.5"
        for bump, v in reversed(list(zip(bumps, vals))):
            e = f"if(gt({bump},0),{v:.4f},{e})"
        return e
    z = f"1+{Z}*{nest('max', bumps)}"
    x = f"max(0,min(iw-iw/zoom,{pick(cxs)}*iw-iw/zoom/2))"
    y = f"max(0,min(ih-ih/zoom,{pick(cys)}*ih-ih/zoom/2))"
    return ",".join(boxes) + f",zoompan=z='{z}':x='{x}':y='{y}':d=1:s={cw}x{ch}:fps=30,"


def cmd_build(name):
    d = video_dir(name)
    m = meta(d)
    for f in ("voice.mp3", "captions.ass"):
        if not (d / f).exists():
            die(f"missing {f}: run make (or voice, then captions) first")
    W, H = SIZES[m["type"]]
    target = duration(d / "voice.mp3") + 0.6
    cl = clips(d)
    inputs, parts = [], []
    if cl:
        total = sum(duration(c) for c in cl)
        factor = min(max(target / total, 0.5), 2.0)  # play clips between 2x fast and 2x slow
        print(f"{len(cl)} clips, {total:.1f} s of footage for {target:.1f} s of voice -> speed {1 / factor:.2f}x")
        for i, c in enumerate(cl):
            inputs += ["-i", str(c)]
            # sharp clip fitted in the frame, over a blurred fill of itself (no black bars)
            parts.append(
                f"[{i}:v]fps=30,{zoom_filter(c, m)}setsar=1,setpts=(PTS-STARTPTS)*{factor:.4f},split[a{i}][b{i}];"
                f"[a{i}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
                f"eq=brightness=-0.15[bg{i}];"
                f"[b{i}]scale={W}:{H}:force_original_aspect_ratio=decrease[fg{i}];"
                f"[bg{i}][fg{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v{i}]")
        parts.append("".join(f"[v{i}]" for i in range(len(cl))) + f"concat=n={len(cl)}:v=1:a=0[cat]")
        parts.append(f"[cat]tpad=stop_mode=clone:stop_duration={target:.2f},ass=captions.ass[out]")
    else:
        print("no clips/ yet: building a plain background version so you can check voice + captions")
        inputs += ["-f", "lavfi", "-i", f"color=c=0x16191c:s={W}x{H}:r=30:d={target:.2f}"]
        parts.append("[0:v]ass=captions.ass,format=yuv420p[out]")
    ai = len(cl) if cl else 1
    cmd = (["ffmpeg", "-y"] + inputs + ["-i", "voice.mp3", "-filter_complex", ";".join(parts),
           "-map", "[out]", "-map", f"{ai}:a", "-t", f"{target:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "final.mp4"])
    run(cmd, cwd=d)  # run inside the folder so the captions path never needs escaping (Windows)
    print(f"final.mp4: {duration(d / 'final.mp4'):.1f} s, {W}x{H}")
    if m["type"] == "short" and target > 180:
        print("WARNING: over 3 minutes, YouTube will not treat this as a Short")


# ---------------------------------------------------------------- thumbnail
FONTS = ["C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/arialbd.ttf",
         "/System/Library/Fonts/Supplemental/Impact.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]


def cmd_thumb(name):
    d = video_dir(name)
    m = meta(d)
    try:
        from PIL import Image, ImageDraw, ImageEnhance, ImageFont
    except ImportError:
        die("pip install -r requirements.txt (Pillow)")
    # background: thumb_bg.png if you made one, else a frame from a clip (no captions burned in)
    frame = d / "thumb_frame.png"
    cl = clips(d)
    if (d / "thumb_bg.png").exists():
        frame = d / "thumb_bg.png"
    elif cl:
        c = cl[min(int(len(cl) * m.get("thumb_at", 0.5)), len(cl) - 1)]
        run(["ffmpeg", "-y", "-ss", f"{duration(c) / 2:.2f}", "-i", str(c), "-frames:v", "1", str(frame)])
    else:
        die("add your clips/ first, or put a thumb_bg.png in the video folder")
    W, H = 1280, 720
    img = Image.open(frame).convert("RGB")
    s = max(W / img.width, H / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)))
    img = img.crop(((img.width - W) // 2, (img.height - H) // 2, (img.width - W) // 2 + W, (img.height - H) // 2 + H))
    img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.3)).enhance(1.15)
    shade = Image.new("L", (W, H))
    ImageDraw.Draw(shade).rectangle((0, 0, int(W * 0.6), H), fill=150)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), mask=shade)
    font_path = next((f for f in FONTS if Path(f).exists()), None)
    text = (m.get("thumb_text") or m["title"]).upper()
    words, lines = text.split(), []
    for w in words:  # at most ~10 characters a line
        if lines and len(lines[-1]) + len(w) < 11:
            lines[-1] += " " + w
        else:
            lines.append(w)
    size = 150 if len(lines) <= 2 else 112
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    dr = ImageDraw.Draw(img)
    y = (H - len(lines) * size * 1.05) / 2
    for i, ln in enumerate(lines):
        dr.text((60, y + i * size * 1.05), ln, font=font, fill=(255, 255, 255) if i else (255, 230, 0),
                stroke_width=10, stroke_fill=(0, 0, 0))
    img.save(d / "thumbnail.png")
    (d / "thumb_frame.png").unlink(missing_ok=True)
    print("thumbnail.png: 1280x720 (open it and check the text is readable at phone size)")


# ---------------------------------------------------------------- upload
def cmd_upload(name):
    d = video_dir(name)
    m, cfg = meta(d), config()
    if not (d / "final.mp4").exists():
        die("run make first")
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        die("pip install -r requirements.txt")
    scopes = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]
    tok = ROOT / "token.json"
    creds = Credentials.from_authorized_user_file(str(tok), scopes) if tok.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not (ROOT / "client_secret.json").exists():
            die("put client_secret.json in pipeline/ (README, step 5)")
        flow = InstalledAppFlow.from_client_secrets_file(str(ROOT / "client_secret.json"), scopes)
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            # server with no screen: open the printed link on your own computer. VS Code Remote-SSH
            # forwards port 8765 automatically; otherwise: ssh -L 8765:localhost:8765 <server>
            print("Open the link below in your browser to sign in to YouTube:")
            creds = flow.run_local_server(port=8765, open_browser=False)
        else:
            creds = flow.run_local_server(port=0)
    tok.write_text(creds.to_json(), encoding="utf-8")
    yt = build("youtube", "v3", credentials=creds)
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": cfg["voice_mode"] in ("tts", "changer")}
    if m.get("publish_at"):
        status["publishAt"] = m["publish_at"]
    body = {"snippet": {"title": m["title"], "description": m["description"], "tags": m.get("tags", []),
                        "categoryId": "28", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(d / "final.mp4"), chunksize=8 << 20, resumable=True))
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st:
            print(f"  uploading {st.progress() * 100:.0f}%")
    vid = resp["id"]
    print(f"uploaded (private): https://studio.youtube.com/video/{vid}/edit")
    if (d / "thumbnail.png").exists() and m["type"] == "long":
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(d / "thumbnail.png"))).execute()
            print("thumbnail set")
        except Exception as e:  # needs a phone-verified channel
            print(f"thumbnail not set ({e}); add it in Studio")
    (d / "uploaded.json").write_text(json.dumps({"id": vid}, indent=2), encoding="utf-8")
    print("Check it in Studio, then press Publish (or leave the schedule).")


def cmd_make(name):
    for step in (cmd_voice, cmd_captions, cmd_build):
        step(name)
    if meta(video_dir(name))["type"] == "long":
        cmd_thumb(name)
    print(f"done: videos/{name}/final.mp4 - watch it before uploading")


# ---------------------------------------------------------------- weekly batch
def pending():
    """Videos not uploaded yet, in folder-name order."""
    return [p.name for p in sorted(VIDEOS.iterdir()) if (p / "video.json").exists() and not (p / "uploaded.json").exists()]


def cmd_intake(folder):
    """Move voice memos named after a video (s4.m4a, "s4 menu.m4a", s4-menu-translate.m4a) into place,
    and photos named like an asset a video needs into assets/."""
    src = Path(folder).expanduser()
    if not src.is_dir():
        die(f"{src} is not a folder")
    slugs = pending()
    wanted = {Path(a).name.lower(): a for v in slugs for a in meta(VIDEOS / v).get("assets", [])}
    moved = 0
    for f in sorted(src.iterdir()):
        stem, ext = f.stem.lower().strip(), f.suffix.lower()
        if ext in AUDIO_EXT:
            key = re.split(r"[\s_]+", stem)[0]
            hit = [v for v in slugs if v == stem or v == key or v.split("-")[0] == key.split("-")[0]]
            if len(hit) == 1:
                d = VIDEOS / hit[0]
                for old in d.glob("voice_raw.*"):
                    old.unlink()
                shutil.copy2(f, d / ("voice_raw" + ext))
                print(f"  voice  {f.name}  ->  videos/{hit[0]}/voice_raw{ext}")
                moved += 1
        elif f.name.lower() in wanted:
            dst = ROOT / wanted[f.name.lower()]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            print(f"  photo  {f.name}  ->  {wanted[f.name.lower()]}")
            moved += 1
    print(f"{moved} files copied (originals left where they were)")
    cmd_status()


def cmd_status(_=None):
    """One line per pending video: what it has and what it still needs."""
    print(f"  {'video':<30}{'voice':<7}{'photos':<9}{'clips':<7}{'final':<7}publish")
    for v in pending():
        d = VIDEOS / v
        m = meta(d)
        need = [a for a in m.get("assets", []) if not (ROOT / a).exists()]
        voice = "yes" if find(d, "voice_raw", AUDIO_EXT) or (d / "voice.mp3").exists() else "-"
        if config()["voice_mode"] == "tts":
            voice = "tts"
        photos = "ok" if not need else f"{len(need)} miss"
        print(f"  {v:<30}{voice:<7}{photos:<9}{len(clips(d)) or '-'!s:<7}{'yes' if (d / 'final.mp4').exists() else '-':<7}"
              f"{m.get('publish_at') or '-'}")
        for a in need:
            print(f"      missing {a}")


def cmd_sheet(_=None):
    """plans/recording-sheet.html: every pending script in big type, to read from a phone while recording."""
    import html
    vids = [v for v in pending() if not (VIDEOS / v / "final.mp4").exists()]
    if not vids:
        die("nothing to record: every pending video already has final.mp4")
    parts = []
    for v in vids:
        m = meta(VIDEOS / v)
        tag = v.split("-")[0]
        lines = "".join(f"<p>{html.escape(b['say'])}</p>" for b in m["script"])
        parts.append(f"<section><h2>{html.escape(tag)}</h2><div class=t>{html.escape(m['title'])}</div>"
                     f"<div class=n>New voice memo. Rename it <b>{html.escape(tag)}</b></div>{lines}</section>")
    page = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Recording sheet</title>
<style>body{{margin:0;font:22px/1.5 -apple-system,system-ui,sans-serif;background:#111;color:#f4f4f4}}
section{{padding:28px 20px 60px;border-bottom:6px solid #e8251a}}h2{{font-size:56px;margin:0;color:#e8251a}}
.t{{color:#aaa;font-size:17px;margin-bottom:10px}}.n{{background:#2a2a2a;padding:10px 14px;font-size:17px;margin-bottom:18px}}
p{{margin:0 0 22px}}.top{{padding:20px;font-size:17px;color:#bbb}}</style></head><body>
<div class=top>{len(vids)} videos. Read slowly. Stumbled? Pause, then repeat the sentence. One memo per video,
renamed to the red code. When done: AirDrop all memos to the Mac.</div>{''.join(parts)}</body></html>"""
    out = ROOT / "plans" / "recording-sheet.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    words = sum(len(script_text(meta(VIDEOS / v)).split()) for v in vids)
    print(f"{out.relative_to(ROOT)}: {len(vids)} videos, {words} words, about {words / 150:.0f} min of reading")
    print("AirDrop it to your iPhone and open it, or open it on the Mac.")


def cmd_schedule(start=None, at="17:00"):
    """Give each pending video a publish time: one per day from <start> (YYYY-MM-DD, default tomorrow)."""
    import datetime as dt
    day = dt.date.fromisoformat(start) if start else dt.date.today() + dt.timedelta(days=1)
    hh, mm = (int(x) for x in at.split(":"))
    tz = dt.datetime.now().astimezone().tzinfo
    print(f"  {'date':<16}{'time':<7}{'type':<7}title")
    for v in pending():
        d = VIDEOS / v
        m = meta(d)
        when = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
        m["publish_at"] = when.isoformat()
        (d / "video.json").write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {when:%a %d %b}      {when:%H:%M}  {m['type']:<7}{m['title']}")
        day += dt.timedelta(days=1)
    print("Saved in each video.json. In YouTube Studio: Upload -> Visibility -> Schedule, same date and time.")


COMMANDS = {"check": cmd_check, "lint": cmd_lint, "voice": cmd_voice, "captions": cmd_captions,
            "build": cmd_build, "thumb": cmd_thumb, "make": cmd_make, "upload": cmd_upload,
            "intake": cmd_intake, "status": cmd_status, "sheet": cmd_sheet, "schedule": cmd_schedule}
NO_ARG = ("check", "status", "sheet")

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] in NO_ARG:
        COMMANDS[sys.argv[1]]()
    elif sys.argv[1] == "schedule":
        cmd_schedule(*sys.argv[2:4])
    elif len(sys.argv) < 3:
        die(f"usage: python pipe.py {sys.argv[1]} <video folder name>")
    else:
        COMMANDS[sys.argv[1]](sys.argv[2])
