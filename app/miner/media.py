import os, re, subprocess, sys, threading
NOWIN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
VIDEO = {".mp4",".mkv",".mov",".avi",".webm",".m4v",".wmv",".mpg",".mpeg",".ts",".flv",".3gp"}
AUDIO = {".mp3",".wav",".m4a",".aac",".ogg",".opus",".flac",".wma"}
def ffmpeg():
    if os.environ.get("LM_FFMPEG"): return os.environ["LM_FFMPEG"]
    import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
class MediaError(Exception): pass
def run(args, cwd=None, timeout=None):
    return subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", *args], cwd=cwd, timeout=timeout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **NOWIN)
def probe(path):
    e = run(["-i", path]).stderr.decode("utf-8", "replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", e)
    v = re.search(r"Stream #.*?Video: (\w+)(?!.*attached pic).*", e); a = re.search(r"Stream #.*?Audio: (\w+)", e)
    if not a and not v: raise MediaError("This file could not be read as audio or video.")
    return {"duration": int(m[1])*3600 + int(m[2])*60 + float(m[3]) if m else 0.0, "video": v[1] if v else None, "audio": a[1] if a else None}
def to_pcm(path, out):
    r = run(["-y", "-i", path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "s16le", out])
    if r.returncode or not os.path.exists(out) or os.path.getsize(out) < 3200:
        raise MediaError("No usable sound track was found. " + r.stderr.decode("utf-8", "replace").strip().split("\n")[-1][:200])
def slides(path, folder, every=8, cap=150):
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder): os.remove(os.path.join(folder, f))
    vf = f"scale=640:-2,select='isnan(prev_selected_t)+gt(scene,0.08)*gte(t-prev_selected_t,{every})',showinfo"
    for pre in (["-skip_frame", "nokey"], []):
        r = run(["-y", *pre, "-i", path, "-an", "-vf", vf, "-fps_mode", "vfr", "-frames:v", str(cap), "-q:v", "4", "f%04d.jpg"], cwd=folder)
        ts = [float(x) for x in re.findall(r"Parsed_showinfo.*?pts_time:([\d.]+)", r.stderr.decode("utf-8", "replace"))]
        files = sorted(os.listdir(folder))
        if len(files) >= 2 or pre == []: break
    return [{"t": t, "file": f} for t, f in zip(ts, files)]
def web_ready(path, info):
    e = os.path.splitext(path)[1].lower()
    if not info["video"]: return e in {".mp3",".wav",".m4a",".ogg",".opus",".flac",".aac"}
    return e in {".mp4",".m4v",".mov",".webm"} and info["video"] in {"h264","vp8","vp9","av1"} and (info["audio"] or "aac") in {"aac","mp3","opus","vorbis"}
def proxy(path, out, info):
    if info["video"]: a = ["-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"]
    else: a = ["-vn", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"]
    r = run(["-y", "-i", path, *a, out])
    if r.returncode: raise MediaError("Preview copy failed.")
def clip(path, a, b, out, srt=None, video=True):
    wd = os.path.dirname(out); args = ["-y", "-ss", f"{a:.2f}", "-i", path, "-t", f"{b-a:.2f}"]
    if video:
        vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        if srt:
            with open(os.path.join(wd, "_burn.srt"), "w", encoding="utf-8") as f: f.write(srt)
            vf += ",subtitles=_burn.srt:force_style='FontSize=18,Outline=1,MarginV=24'"
        args += ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
    r = run(args + ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], cwd=wd)
    p = os.path.join(wd, "_burn.srt")
    if os.path.exists(p): os.remove(p)
    if r.returncode: raise MediaError("Clip failed: " + r.stderr.decode("utf-8", "replace").strip().split("\n")[-1][:200])
