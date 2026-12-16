#!/usr/bin/env python3
"""WHAT IF INDIA? — one-command AI short-video pipeline.
Usage: python3 pipeline.py "What if Mumbai went underwater?"
Steps: research -> 30s script -> storyboard -> AI images -> TTS narration (word timings)
-> camera motion + transitions -> word-level captions -> generated music/SFX -> 1080x1920 MP4 -> metadata.
"""
import asyncio, json, os, re, subprocess, sys, urllib.parse, wave, random
import numpy as np, requests

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output"); WORK = os.path.join(OUT, "work")
W, H, FPS = 1080, 1920, 30
VOICE = os.getenv("TTS_VOICE", "en-GB-RyanNeural")
TEXT_API = os.getenv("TEXT_API_URL", "https://text.pollinations.ai/openai")
IMG_API = os.getenv("IMAGE_API_URL", "https://image.pollinations.ai/prompt/")
STYLE = ("photorealistic cinematic film still, anamorphic, volumetric god rays through water, "
         "ocean-blue teal color grade, atmospheric depth, floating particles, 35mm, ultra detailed, "
         "vertical composition, no text, no watermark")

def ffmpeg():
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit("ffmpeg failed:\n" + r.stderr[-2000:])

# ---------- 1-3. research, script, storyboard ----------
FALLBACK = {
 "title": "What if Mumbai went underwater?",
 "research": "Mumbai is a coastal city of ~21M on reclaimed islands; landmarks: Gateway of India (1924), Marine Drive, suburban rail (~7M riders/day).",
 "scenes": [
  {"text": "What if Mumbai... went underwater?", "visual": "Gateway of India completely submerged deep underwater, sunlight beams from surface, fish swimming through its arch"},
  {"text": "Twenty-one million people. One city built on reclaimed islands.", "visual": "aerial view of Mumbai skyline half submerged in a calm blue ocean at dawn, skyscrapers rising from water"},
  {"text": "Marine Drive, the Queen's Necklace, now glows beneath the waves.", "visual": "Marine Drive promenade underwater at night, curved line of street lamps glowing under the sea surface"},
  {"text": "Local trains rest silent, coral claiming every carriage.", "visual": "Mumbai local suburban train resting on the sea floor, coral and seaweed growing on carriages, shafts of light"},
  {"text": "Above the waves, a new city floats, rebuilding everything.", "visual": "futuristic floating Mumbai city on platforms above the ocean, boats, tops of old towers below the clear water"},
  {"text": "Fiction today. But it asks: how ready are our coasts? Follow What If India.", "visual": "diver looking at a submerged Mumbai street sign and taxi underwater, glowing blue light, mysterious mood"}]}

def plan(topic):
    prompt = (f"You write 30-second cinematic speculative documentary trailers for the page 'WHAT IF INDIA?'. "
              f"Topic: {topic}. First give 2-3 sentences of real factual context (research). Then exactly 6 scenes. "
              "Scene 1 is a hook under 8 words that restates the question. Total narration 65-80 words. "
              "Last scene frames it as fiction and says 'Follow What If India.' Each scene has 'text' (narration) and "
              "'visual' (a photorealistic image prompt naming real Indian landmarks, no text in image). "
              'Reply ONLY JSON: {"title":..., "research":..., "scenes":[{"text":...,"visual":...}]}')
    try:
        r = requests.post(TEXT_API, json={"model": "openai", "messages": [{"role": "user", "content": prompt}]}, timeout=60)
        txt = r.json()["choices"][0]["message"]["content"]
        data = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
        assert len(data["scenes"]) >= 4
        return data
    except Exception as e:
        print("LLM step unavailable, using built-in storyboard:", e)
        return FALLBACK

# ---------- 4. visuals ----------
def gen_image(prompt, path, seed):
    if os.path.exists(path) and os.path.getsize(path) > 15000: return
    url = IMG_API + urllib.parse.quote(f"{prompt}, {STYLE}") + f"?width={W}&height={H}&seed={seed}&nologo=true&model=flux"
    key = os.getenv("POLLINATIONS_API_KEY"); hdr = {"Authorization": f"Bearer {key}"} if key else {}
    import time
    for attempt in range(30):
        try:
            r = requests.get(url, timeout=180, headers=hdr)
            if r.status_code == 402 or r.status_code == 429:
                print("rate limited, waiting 46s", flush=True); time.sleep(46); continue
            print("image", seed, r.status_code, len(r.content), flush=True)
            if r.ok and len(r.content) > 15000 and r.content[:3] == b"\xff\xd8\xff":
                open(path, "wb").write(r.content); return
        except Exception as e:
            print("retry image", e)
    print("image generation failed, will reuse another scene:", prompt, flush=True)

# ---------- 5. narration with word timings ----------
async def tts(text, mp3):
    import edge_tts
    c = edge_tts.Communicate(text, VOICE, rate="-4%", pitch="-6Hz", boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words

# ---------- 8. generated (royalty-free) music + ocean SFX ----------
def soundtrack(path, dur, sr=44100):
    t = np.arange(int(dur * sr)) / sr
    rng = np.random.default_rng(7)
    drone = sum(a * np.sin(2 * np.pi * f * t + p) for f, a, p in [(55, .5, 0), (82.4, .3, 1), (110, .2, 2), (164.8, .12, .5)])
    drone *= 0.6 + 0.4 * np.sin(2 * np.pi * t / 8)
    noise = rng.standard_normal(len(t))
    k = np.ones(400) / 400; ocean = np.convolve(noise, k, "same") * 8
    ocean *= 0.5 + 0.5 * np.sin(2 * np.pi * t / 6.5) ** 2          # wave swells
    bub = np.zeros_like(t)
    for s in rng.uniform(0, dur, 40):                               # bubbles
        i = int(s * sr); n = int(.06 * sr)
        if i + n < len(t):
            tt = np.arange(n) / sr; bub[i:i+n] += np.sin(2*np.pi*(600+rng.uniform(0,900))*tt*(1+8*tt)) * np.exp(-tt*60) * .3
    boom = np.zeros_like(t); n = int(2.5 * sr)
    boom[:n] = np.sin(2*np.pi*45*t[:n]) * np.exp(-t[:n]*1.6)        # hook impact
    mix = .22*drone + .35*ocean + .25*bub + .6*boom
    fade = np.minimum(1, np.minimum(t / .3, (dur - t) / 1.5))
    mix = mix * fade / np.max(np.abs(mix)) * .9
    st = (np.stack([mix, np.roll(mix, 300)], 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(st.tobytes())

# ---------- 7. word-level captions (ASS) ----------
def ts(x):
    x = int(x * 100) / 100
    return f"{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}"
def captions(words, path, dur):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Impact,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,2,0,1,6,3,2,80,80,560,1
Style: Brand,Futura,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,6,0,1,3,0,8,60,60,150,1
Style: Tag,Futura,34,&H00F2E6B0,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,4,0,1,2,0,8,60,60,225,1
Style: Disc,Arial,30,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,1,0,3,8,0,2,60,60,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 1,{ts(0)},{ts(dur)},Brand,,0,0,0,,WHAT IF INDIA?",
          f"Dialogue: 1,{ts(0)},{ts(dur)},Tag,,0,0,0,,Imagine the impossible.",
          f"Dialogue: 1,{ts(0)},{ts(dur)},Disc,,0,0,0,,AI-GENERATED FICTIONAL SCENARIO \\N Not real footage or a prediction"]
    # group into chunks of <=3 words; highlight the active word (gold)
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == 3 or re.search(r"[.,?!]$", w[2]): chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    for ci, ch in enumerate(chunks):
        end_chunk = chunks[ci+1][0][0] if ci + 1 < len(chunks) else ch[-1][1] + .4
        for i, w in enumerate(ch):
            s = w[0]; e = (ch[i+1][0] if i + 1 < len(ch) else end_chunk) - 0.02
            txt = " ".join(("{\\c&H00D7FF&\\fscx110\\fscy110}" + x[2].upper() + "{\\r}") if j == i else x[2].upper() for j, x in enumerate(ch))
            pop = "{\\fad(60,0)}" if i == 0 else ""
            ev.append(f"Dialogue: 2,{ts(s)},{ts(e)},Cap,,0,0,0,,{pop}{txt}")
    open(path, "w").write(head + "\n".join(ev) + "\n")

# ---------- 6 + 9. motion, transitions, render ----------
def render(scenes, imgs, durs, voice, music, ass, final):
    F = ffmpeg(); clips = []
    moves = [("1.0+0.0009*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),            # push in
             ("1.18-0.0009*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),           # pull out
             ("1.12", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),                  # pan right
             ("1.12", "(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"),              # pan left
             ("1.05+0.0007*on", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})")]    # tilt up
    for i, (img, d) in enumerate(zip(imgs, durs)):
        n = int(round(d * FPS)); z, x, y = moves[i % len(moves)]
        out = os.path.join(WORK, f"clip{i}.mp4"); clips.append(out)
        vf = (f"crop=iw*0.92:ih*0.92:iw*0.04:0,scale={W*2}:{H*2},zoompan=z='{z}':x='{x.format(n=n)}':y='{y.format(n=n)}':d={n}:s={W}x{H}:fps={FPS},"
              "eq=contrast=1.06:saturation=1.08,colorbalance=bs=.06:bm=.03,vignette=PI/5,"
              f"noise=alls=4:allf=t,format=yuv420p")
        run([F, "-y", "-loop", "1", "-i", img, "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "fast", "-crf", "18", out])
    # chain xfade transitions
    T = 0.5; inputs = sum([["-i", c] for c in clips], []); fc = []; last = "[0:v]"; off = 0
    trans = ["fade", "smoothup", "fadeblack", "circleopen", "slideup", "dissolve"]
    for i in range(1, len(clips)):
        off += durs[i-1] - T
        fc.append(f"{last}[{i}:v]xfade=transition={trans[i % len(trans)]}:duration={T}:offset={off:.3f}[v{i}]"); last = f"[v{i}]"
    total = sum(durs) - T * (len(clips) - 1)
    assp = ass.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fc.append(f"{last}subtitles='{assp}'[vout]")
    nv = len(clips)
    fc.append(f"[{nv}:a]adelay=350|350,volume=1.6,asplit=2[va][vb];[{nv+1}:a]volume=0.55[ma];[ma][va]sidechaincompress=threshold=0.05:ratio=4[duck];"
              f"[duck][vb]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[aout]")
    run([F, "-y", *inputs, "-i", voice, "-i", music, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final])
    return total

def main():
    topic = " ".join(sys.argv[1:]) or "What if Mumbai went underwater?"
    os.makedirs(WORK, exist_ok=True)
    data = plan(topic); scenes = data["scenes"]
    json.dump(data, open(os.path.join(OUT, "storyboard.json"), "w"), indent=2)
    print("Storyboard:", len(scenes), "scenes")
    # narration: one pass for natural prosody; scene durations from word timings
    full = " ".join(s["text"] for s in scenes)
    voice = os.path.join(WORK, "voice.mp3"); words = asyncio.run(tts(full, voice))
    words = [(a + .35, b + .35, t) for a, b, t in words]  # matches adelay
    counts = [len(re.findall(r"[\w'-]+", s["text"])) for s in scenes]
    bounds, k = [0.0], 0
    for c in counts[:-1]:
        k += c; bounds.append(words[min(k, len(words)-1)][0] - .1)
    end = words[-1][1] + 1.2; bounds.append(end)
    T = 0.5; durs = [bounds[i+1] - bounds[i] + (T if i < len(scenes)-1 else 0) for i in range(len(scenes))]
    from concurrent.futures import ThreadPoolExecutor
    imgs = [os.path.join(WORK, f"scene{i}.jpg") for i in range(len(scenes))]
    with ThreadPoolExecutor(6 if os.getenv('POLLINATIONS_API_KEY') else 1) as ex:
        list(ex.map(lambda i: gen_image(scenes[i]["visual"], imgs[i], 1000 + i), range(len(scenes))))
    ok = [p for p in imgs if os.path.exists(p)]
    if not ok: sys.exit("no images generated")
    imgs = [p if os.path.exists(p) else ok[i % len(ok)] for i, p in enumerate(imgs)]
    print("images ok", flush=True)
    music = os.path.join(WORK, "music.wav"); soundtrack(music, end + 1)
    ass = os.path.join(WORK, "captions.ass"); captions(words, ass, end)
    final = os.path.join(OUT, "final.mp4")
    total = render(scenes, imgs, durs, voice, music, ass, final)
    tags = "#WhatIfIndia #Mumbai #AIart #WhatIf #AlternateReality #Cinematic #India #MumbaiUnderwater #SciFi #AIvideo #Shorts #Reels"
    meta = {"title": f"{data['title']} | WHAT IF INDIA? #shorts",
            "caption": f"{data['title']} 🌊\n\nImagine the impossible. An AI-generated fictional scenario — not real footage, news, or a prediction.\n\nWhich Indian city should we reimagine next? 👇\n\n{tags}",
            "hashtags": tags.split(), "duration_s": round(total, 2), "resolution": f"{W}x{H}", "voice": VOICE,
            "disclosure": "AI-generated fictional content", "research": data.get("research", "")}
    json.dump(meta, open(os.path.join(OUT, "metadata.json"), "w"), indent=2, ensure_ascii=False)
    print(f"DONE {final} ({total:.1f}s)")

if __name__ == "__main__":
    main()
