"""Build the narrated demo video from the cards, the voiceover, the
recordings in evidence/record/ and an optional music track.

    .venv-kokoro/bin/python video/build.py [--music <file>]

Writes out/juniper-say-listen.mp4 (1920x1080) and out/juniper-say-listen.srt.
The music is not committed. It plays on like a coffee shop's: under the
customer's and Juniper's lines, and through the silent agent's silence, it
drops to a faint floor; it fades up only in the gaps between lines. Under
narration it is ducked.
"""
import argparse
import json
import re
import subprocess
import textwrap
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

ROOT = Path(__file__).resolve().parent.parent
REC = ROOT / "evidence/record"
CARDS = ROOT / "build/cards"
BUILD = ROOT / "build/video"
OUT = ROOT / "out"
BUILD.mkdir(parents=True, exist_ok=True)
OUT.mkdir(exist_ok=True)

W, H, FPS, SR = 1920, 1080, 30, 48000
VOICE = "af_heart"
PAD = 0.6
# Scene layout. The page and the terminal end above CAPTION_TOP; captions
# sit alone in the band below, so they never cover the page.
PAGE_X, PAGE_Y, PAGE_H = 40, 80, 830
PAGE_W = round(1280 * PAGE_H / 954 / 2) * 2
CLIP_Y, CLIP_H = 30, 880
CAPTION_TOP, CAPTION_Y = 925, 995
# Kokoro reads "Vibium" as VIB-ee-um. It is VIBE-ee-um, like vibe + Selenium.
SAY_AS = [(r"\b(vibium)'s\b", r"[\1's](/vˈIbiəmz/)"), (r"\b(vibium)\b", r"[\1](/vˈIbiəm/)")]

# Music level by place, as a gain on a track normalised to -16 LUFS.
MUSIC_FULL, MUSIC_GAP, MUSIC_UNDER_VOICE, MUSIC_FLOOR = 0.55, 0.30, 0.13, 0.035

ap = argparse.ArgumentParser()
ap.add_argument("--music")
args = ap.parse_args()


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def speech_spans(path, start=0.0, end=None):
    """Spans of sound in a file's audio, as (start, end) seconds."""
    cmd = ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=n=-40dB:d=0.3", "-f", "null", "-"]
    log = subprocess.run(cmd, capture_output=True, text=True).stderr
    total = duration(path)
    silences, cur = [], None
    for m in re.finditer(r"silence_(start|end): ([0-9.]+)", log):
        if m.group(1) == "start":
            cur = float(m.group(2))
        else:
            silences.append((cur, float(m.group(2))))
            cur = None
    if cur is not None:
        silences.append((cur, total))
    spans, t = [], 0.0
    for a, b in silences:
        if a > t + 0.05:
            spans.append((t, a))
        t = b
    if t < total - 0.05:
        spans.append((t, total))
    return spans


tts = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")


def speak(text, path):
    said = text
    for pat, rep in SAY_AS:
        said = re.sub(pat, rep, said, flags=re.I)
    audio = np.concatenate([a for _, _, a in tts(said, voice=VOICE)])
    sf.write(path, audio, 24000, subtype="PCM_16")
    return len(audio) / 24000


def ass_time(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_escape(s):
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


ASS_HEAD = [
    "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
    "[V4+ Styles]",
    "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
    "Style: Cmd,Menlo,21,&H00FFFFFF,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
    "Style: Out,Menlo,21,&H00C8D6D0,&H00000000,&H00000000,0,0,1,0,0,7,0,0,0",
    "Style: Pass,Menlo,21,&H007FD3A6,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
    "Style: Fail,Menlo,21,&H006B7BF2,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
    "Style: Title,Kalam,44,&H00E6EFF3,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
    "Style: Tag,Inter,22,&H00BBCBD9,&H00000000,&H00000000,0,0,1,0,0,7,0,0,0",
    "Style: Head,Inter,22,&H00B0C0B8,&H00000000,&H00000000,0,0,1,0,0,7,0,0,0",
    "Style: Say,Inter,30,&H00FFFFFF,&H00000000,&H20120D0B,0,0,3,12,0,2,0,0,0",
    "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
]


def scene_transcript(n):
    blocks = re.split(r"^## ", (REC / "transcript.txt").read_text(), flags=re.M)
    block = [b for b in blocks if b.startswith(f"{n}.")][0].splitlines()
    steps = sorted((line.split("\t") for line in (REC / f"scene{n}.steps").read_text().splitlines() if line),
                   key=lambda st: int(st[0]))
    return block[0], block[1:], steps


def dialogue(n, spans):
    """Pair the recording's sound spans with who spoke and what."""
    _, lines, _ = scene_transcript(n)
    said = []
    for raw in lines:
        if raw.startswith("$ vibium say "):
            said.append(("Customer", raw[len("$ vibium say "):]))
        elif raw.strip().startswith("heard: ") and not raw.strip().startswith("heard: (nothing)"):
            said.append(("Juniper", raw.strip()[len("heard: "):]))
    if len(said) != len(spans):
        print(f"scene {n}: {len(spans)} sound spans, {len(said)} lines; no dialogue captions")
        return []
    return [(a, b, who, text) for (a, b), (who, text) in zip(spans, said)]


def terminal_events(n, started):
    _, lines, steps = scene_transcript(n)
    events, si, at = [], 0, 0.3
    for raw in lines:
        if not raw.strip() or raw.startswith(("Every check", "Some checks")):
            continue
        if raw.startswith("$ vibium go"):
            events.append((0.3, raw, "Cmd"))
            continue
        if raw.startswith("$ vibium"):
            t0, t1, _ = steps[si]
            si += 1
            events.append(((int(t0) - started) / 1000, raw, "Cmd"))
            at = (int(t1) - started) / 1000
            continue
        text = raw.strip()
        m = re.match(r"check (.+?)\s+(pass|fail) \((ok|UNEXPECTED)\)$", text)
        if m:
            label, got, _ = m.groups()
            text, style = (f"✓ {label}", "Pass") if got == "pass" else (f"✗ {label} — bug caught", "Fail")
        elif text.startswith(("Navigated", "Clicked element", "Said ")):
            continue
        else:
            style = "Out"
        events.append((at, text, style))
    return events


def rec_segment(n, idx, a=None, b=None, tail=1.2):
    src = REC / f"scene{n}.mp4"
    with zipfile.ZipFile(REC / f"scene{n}.zip") as z:
        started = json.loads(z.read("video/index.json"))["videos"][0]["startedAt"]
    title, _, _ = scene_transcript(n)
    full = duration(src)
    a = a or 0.0
    b = b or full
    length = b - a
    spans = speech_spans(src)
    lines = dialogue(n, spans)
    clip = idx is not None and (a > 0 or b < full)
    total = length + tail

    ass = list(ASS_HEAD)
    end = ass_time(total + 5)
    for s0, s1, who, text in lines:
        if s1 <= a or s0 >= b:
            continue
        ass.append(f"Dialogue: 2,{ass_time(s0 - a)},{ass_time(min(s1, b) - a + 0.2)},Say,,0,0,0,,"
                   f"{{\\q2}}{{\\pos({W // 2 if clip else PAGE_X + PAGE_W // 2},{CAPTION_Y})}}{{\\b1}}{who}:{{\\b0}} {ass_escape(text)}")
    if clip:
        graph_v = (f"[1:v]scale={W}:{H}[bg];[0:v]trim={a}:{b},setpts=PTS-STARTPTS,scale=-2:{CLIP_H},"
                   f"tpad=stop_mode=clone:stop_duration={tail}[v];[bg][v]overlay=(W-w)/2:{CLIP_Y}")
    else:
        ass += [
            f"Dialogue: 0,0:00:00.00,{end},Title,,0,0,0,,{{\\pos(40,20)}}{ass_escape(title)}",
            f"Dialogue: 0,0:00:00.00,{end},Tag,,0,0,0,,{{\\pos(40,1032)}}Recorded by Vibium in the browser. The customer's voice is mixed in from the recording: live, it goes only to the page's microphone.",
            f"Dialogue: 0,0:00:00.00,{end},Head,,0,0,0,,{{\\pos(1318,{PAGE_Y + 12})}}run.sh — what Vibium sent and heard",
        ]
        rows, y = [], PAGE_Y + 60
        for t, text, style in terminal_events(n, started):
            for part in textwrap.wrap(text, 40, subsequent_indent="  ") or [""]:
                rows.append((t, part, style, y))
                y += 30
        overflow = max(0, y - (PAGE_Y + PAGE_H - 10))
        for t, part, style, yy in rows:
            ass.append(f"Dialogue: 1,{ass_time(t)},{end},{style},,0,0,0,,{{\\pos(1318,{yy - overflow})}}{ass_escape(part)}")
        graph_v = (f"[1:v]scale={W}:{H}[bg];[0:v]scale=-2:{PAGE_H},tpad=stop_mode=clone:stop_duration={tail}[v];"
                   f"[bg][v]overlay={PAGE_X}:{PAGE_Y},drawbox=x=1288:y={PAGE_Y}:w=592:h={PAGE_H}:color=0x120d0b@0.94:t=fill")
    ass_path = BUILD / f"{idx:02d}-rec{n}.ass"
    ass_path.write_text("\n".join(ass) + "\n")
    seg = BUILD / f"{idx:02d}-rec{n}.mp4"
    audio = (f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,apad,loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR}[a]")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-loop", "1", "-i", str(CARDS / "scenebg.png"),
         "-filter_complex", f"{graph_v},subtitles={ass_path}:fontsdir={ROOT / 'build/fonts'}[out];{audio}",
         "-map", "[out]", "-map", "[a]", "-t", f"{total:.3f}", "-r", str(FPS),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-ar", str(SR), "-ac", "2", str(seg)])
    subs = [(s0 - a, min(s1, b) - a, f"{who}: {text}") for s0, s1, who, text in lines if s1 > a and s0 < b]
    voiced = [(max(0, s0 - a), min(s1, b) - a) for s0, s1 in spans if s1 > a and s0 < b]
    return {"path": seg, "secs": total, "kind": "rec", "scene": n, "subs": subs, "voiced": voiced}


def card_segment(name, text, idx, music):
    wav = BUILD / f"{idx:02d}-{name}.wav"
    secs = speak(text, wav)
    seg = BUILD / f"{idx:02d}-{name}.mp4"
    total = secs + 2 * PAD
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(CARDS / f"{name}.png"),
         "-i", str(wav), "-filter_complex", f"[1:a]adelay={int(PAD * 1000)}:all=1,apad,loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR}[a]",
         "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}", "-r", str(FPS),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", str(SR), "-ac", "2", str(seg)])
    return {"path": seg, "secs": total, "kind": "card", "music": music, "subs": [(PAD, PAD + secs, text)],
            "voiced": [(PAD, PAD + secs)]}


def sections():
    cur, body = None, []
    for line in (ROOT / "video/voiceover.md").read_text().splitlines():
        if line.startswith("## "):
            if cur:
                yield cur, body
            cur, body = line[3:].strip(), []
        elif cur:
            body.append(line)
    if cur:
        yield cur, body


segments, idx = [], 0
# Players that ignore embedded cover art (LinkedIn, GitHub) show the first
# frame, so the video opens on the thumbnail for a second.
POSTER = OUT / "thumbnail-1080.png"
if POSTER.exists():
    seg = BUILD / "00-poster.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", "1", "-i", str(POSTER),
         "-f", "lavfi", "-t", "1", "-i", f"anullsrc=r={SR}:cl=stereo", "-map", "0:v", "-map", "1:a", "-r", str(FPS),
         "-vf", f"scale={W}:{H}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-ar", str(SR), "-ac", "2", str(seg)])
    segments.append({"path": seg, "secs": 1.0, "kind": "poster", "subs": [], "voiced": []})
for name, body in sections():
    music = "full" if any(line.strip() == "[music full]" for line in body) else "duck"
    text = []

    def flush():
        global idx
        if text:
            idx += 1
            segments.append(card_segment(name, " ".join(text), idx, music))
            text.clear()

    for line in body:
        line = line.strip()
        if not line or line == "[music full]":
            continue
        if m := re.fullmatch(r"\[scene (\d)\]", line):
            flush()
            idx += 1
            segments.append(rec_segment(int(m.group(1)), idx))
        elif m := re.fullmatch(r"\[clip (\d) ([0-9.]+) ([0-9.]+)\]", line):
            flush()
            idx += 1
            segments.append(rec_segment(int(m.group(1)), idx, float(m.group(2)), float(m.group(3)), tail=0.4))
        else:
            text.append(line)
    flush()

lst = BUILD / "segments.txt"
lst.write_text("".join(f"file '{s['path']}'\n" for s in segments))
voice_mix = BUILD / "voice.mp4"
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(voice_mix)])
total = duration(voice_mix)

final = OUT / "juniper-say-listen.mp4"
if args.music:
    # Gain curve for the music, one value per sample.
    n = int(total * SR) + SR
    gain = np.zeros(n, dtype=np.float32)
    t = 0.0
    for s in segments:
        a, b = int(t * SR), int((t + s["secs"]) * SR)
        if s["kind"] == "card":
            gain[a:b] = MUSIC_FULL if s["music"] == "full" else MUSIC_GAP
            for v0, v1 in s["voiced"]:
                gain[int((t + v0) * SR):int((t + v1) * SR)] = MUSIC_UNDER_VOICE if s["music"] == "full" else MUSIC_UNDER_VOICE * 0.8
        elif s["kind"] == "poster":
            gain[a:b] = 0.0
        else:
            gain[a:b] = MUSIC_FLOOR
            edges = [0.0] + [x for v in s["voiced"] for x in v] + [s["secs"]]
            gaps = list(zip(edges[0::2], edges[1::2]))
            if s["scene"] == 2 and s["voiced"]:
                gaps = [g for g in gaps if g[1] <= s["voiced"][-1][1]]
            for g0, g1 in gaps:
                g0, g1 = g0 + 0.55, g1 - 0.6
                if g1 - g0 >= 1.2:
                    gain[int((t + g0) * SR):int((t + g1) * SR)] = MUSIC_GAP
        t += s["secs"]
    k = int(0.9 * SR)
    gain = np.convolve(gain, np.ones(k, dtype=np.float32) / k, mode="same")
    fade = np.linspace(0, 1, int(2 * SR), dtype=np.float32)
    gain[:len(fade)] *= fade
    gain[int((total - 4) * SR):int(total * SR)] *= np.linspace(1, 0, int(total * SR) - int((total - 4) * SR), dtype=np.float32)

    bed = BUILD / "music-bed.wav"
    run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", args.music, "-t", f"{total + 1:.3f}",
         "-af", f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR}", "-ac", "2", str(bed)])
    music, _ = sf.read(bed, dtype="float32")
    m = min(len(music), len(gain))
    music = music[:m] * gain[:m, None]
    shaped = BUILD / "music-shaped.wav"
    sf.write(shaped, music, SR)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(voice_mix), "-i", str(shaped),
         "-filter_complex", "[0:a][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)])
else:
    run(["ffmpeg", "-v", "error", "-y", "-i", str(voice_mix), "-c", "copy", "-movflags", "+faststart", str(final)])


thumb = OUT / "thumbnail.png"
if thumb.exists():
    covered = OUT / "covered.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-i", str(thumb), "-map", "0", "-map", "1",
         "-c", "copy", "-c:v:1", "png", "-disposition:v:1", "attached_pic", "-movflags", "+faststart", str(covered)])
    covered.replace(final)


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


srt, t = [], 0.0
for s in segments:
    for a, b, text in s["subs"]:
        parts = [p for p in re.split(r"(?<=[.?!])\s+", text) if p] if s["kind"] == "card" else [text]
        weights = np.cumsum([0] + [len(p) for p in parts]) / max(1, sum(len(p) for p in parts))
        for i, part in enumerate(parts):
            p0, p1 = a + (b - a) * weights[i], a + (b - a) * weights[i + 1]
            srt.append(f"{len(srt) + 1}\n{srt_time(t + p0)} --> {srt_time(t + p1)}\n{part}\n")
    t += s["secs"]
(OUT / "juniper-say-listen.srt").write_text("\n".join(srt))
print(f"{final}: {total:.1f} s, {len(segments)} segments, music={'yes' if args.music else 'no'}")
