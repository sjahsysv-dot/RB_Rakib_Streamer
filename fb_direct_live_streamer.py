#!/usr/bin/env python3
"""
RB RAKIB STREAMER
Camera / Screen / Screen+Camera diye direct Facebook Live e stream korar desktop tool.
Needs: Python 3.9+ and ffmpeg (EXE build e ffmpeg bundle thake).
Stream key is YOUR own Facebook stream key - never share it with anyone.
Shudhu nijer camera / screen / nijer content diye live koro.
"""
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser

RTMP_DEFAULT = "rtmps://live-api-s.facebook.com:443/rtmp"

PRESETS = {
    # Low-latency (v3 "Super Fast"): bufsize = bitrate (1x VBV) - age 2x chilo
    "1080p (6000 kbps)": {"scale": "1920:1080", "vbitrate": "6000k", "maxrate": "6000k", "bufsize": "6000k"},
    "720p (4500 kbps)": {"scale": "1280:720", "vbitrate": "4500k", "maxrate": "4500k", "bufsize": "4500k"},
    "480p (2500 kbps)": {"scale": "854:480", "vbitrate": "2500k", "maxrate": "2500k", "bufsize": "2500k"},
}

# GUI radio button er value -> internal mode name
MODE_CAMERA = "camera"
MODE_SCREEN = "screen"
MODE_SCREEN_CAMERA = "screen_camera"

# Audio dropdown er synthetic (PC sound) entry - ashol device na, select korle resolve hoy
AUDIO_PC_STEREO = "PC Sound (Stereo Mix / system)"
AUDIO_PC_WASAPI = "PC Sound (WASAPI loopback)"
AUDIO_SYNTHETIC = (AUDIO_PC_STEREO, AUDIO_PC_WASAPI)


def _normalize_mode(mode):
    m = str(mode or "").strip().lower().replace(" ", "_").replace("-", "_").replace("+", "_")
    if m in ("camera", "cam", "1", "mode_camera"):
        return MODE_CAMERA
    if m in ("screen_camera", "screen__camera", "screen_and_camera", "screen+camera", "both", "3"):
        return MODE_SCREEN_CAMERA
    if m in ("screen", "desktop", "2"):
        return MODE_SCREEN
    # "Screen + Camera" er moto raw label ele
    if "camera" in m and "screen" in m:
        return MODE_SCREEN_CAMERA
    if "camera" in m:
        return MODE_CAMERA
    return MODE_SCREEN


def _clean_device(name):
    return str(name or "").strip()


def _has_mic(mic):
    m = _clean_device(mic)
    return bool(m) and m.lower() not in ("none", "no mic", "mic nai", "no_mic", "-")


def resolve_audio(mic, audio_devices=None):
    """Audio dropdown er value ke ashol ffmpeg audio source e resolve kore.

    - "PC Sound (Stereo Mix / system)" synthetic entry: device list e 'Stereo Mix'
      namer ashol dshow device thakle setar exact name, na thakle default "Stereo Mix".
    - "PC Sound (WASAPI loopback)" synthetic entry: oporibortito thake -
      build_command eta dekhlei wasapi loopback input banay.
    - Baki shob (ashol mic name / faka) jemon ache temon-i ferot jay.
    """
    m = _clean_device(mic)
    if m == AUDIO_PC_STEREO:
        for d in audio_devices or []:
            name = str(d or "").strip()
            if name and name not in AUDIO_SYNTHETIC and "stereo mix" in name.lower():
                return name
        return "Stereo Mix"
    return m


def find_ffmpeg():
    """Bundled ffmpeg (EXE er vitore / pashe) age khuje, na pele system PATH e khuje."""
    from shutil import which
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates += [os.path.join(meipass, "ffmpeg.exe"), os.path.join(meipass, "ffmpeg")]
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe"))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates += [os.path.join(here, "ffmpeg.exe"), os.path.join(here, "ffmpeg")]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return which("ffmpeg") or which("ffmpeg.exe")


def parse_devices(ffmpeg_output):
    """ffmpeg -list_devices er output theke DirectShow video/audio device name parse kore.
    Line er format hoy emon:
        [dshow @ 0000]  "Integrated Camera" (video)
        [dshow @ 0000]  "Microphone (Realtek)" (audio)
    Return: (video_devices_list, audio_devices_list)
    """
    videos, audios = [], []
    if not ffmpeg_output:
        return videos, audios
    for match in re.finditer(r'"([^"]+)"\s*\((video|audio)\)', ffmpeg_output):
        name, kind = match.group(1).strip(), match.group(2)
        if not name:
            continue
        target = videos if kind == "video" else audios
        if name not in target:
            target.append(name)
    return videos, audios


def list_devices():
    """ffmpeg diye DirectShow device list ney. ffmpeg/device na thakle ( [], [] ) return kore - crash kore na."""
    ff = find_ffmpeg()
    if not ff:
        return [], []
    try:
        proc = subprocess.run(
            [ff, "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=15,
        )
        # ffmpeg device list stderr e dey
        return parse_devices((proc.stderr or "") + "\n" + (proc.stdout or ""))
    except Exception:
        return [], []


def build_command(mode, camera, mic, rtmp_url, preset_name, fps=30):
    """Direct live er ffmpeg command banay (pure function - kono side effect nai).

    mode: "camera" / "screen" / "screen_camera" (raw GUI label o cholbe)
    camera: DirectShow video device name
    mic: DirectShow audio device name, ba synthetic "PC Sound" entry
         (Stereo Mix resolve hoy / WASAPI loopback hole PC er system sound jay).
         Faka/None hole silent lavfi audio track jabe - Facebook Live video-only
         stream onek somoy activate/preview kore na, tai output e shob somoy
         ekta AAC audio track thaka dorkar.
    """
    mode = _normalize_mode(mode)
    preset = PRESETS.get(preset_name) or PRESETS["720p (4500 kbps)"]
    w, h = preset["scale"].split(":")
    try:
        fps_str = str(max(1, int(float(fps))))
    except Exception:
        fps_str = "30"
    camera = _clean_device(camera) or "Integrated Camera"
    # Synthetic "PC Sound" entry ele age resolve kore ney (device list ekhane nai bole
    # Stereo Mix er khetre default name tai ashe; GUI list theke exact name resolve kore dey)
    mic = resolve_audio(mic)
    # Audio source er dhoron: "mic" (dshow device) / "wasapi" (PC sound loopback) / "silent" (fallback)
    if mic == AUDIO_PC_WASAPI:
        audio_kind = "wasapi"
    elif _has_mic(mic):
        audio_kind = "mic"
    else:
        audio_kind = "silent"

    scale_pad = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"

    # Low-latency global flags (v3): input buffering nai, low delay mode
    cmd = [find_ffmpeg() or "ffmpeg", "-fflags", "nobuffer", "-flags", "low_delay"]
    # Mic na thakle silent audio input (lavfi anullsrc) - jate output e shob somoy audio track thake
    silent_audio = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    wasapi_audio = ["-f", "wasapi", "-loopback", "1", "-i", "default"]

    def extra_audio_input():
        """Alada ekta audio input er args (mic dshow / wasapi loopback / silent lavfi)."""
        if audio_kind == "wasapi":
            return list(wasapi_audio)
        if audio_kind == "mic":
            return ["-f", "dshow", "-i", f'audio="{mic}"']
        return list(silent_audio)

    if mode == MODE_CAMERA:
        # Mic (dshow) hole camera er sathe ek-i dshow input e audio jay (input 0).
        # WASAPI / silent hole alada input 1 theke audio ashe.
        input_arg = f'video="{camera}"'
        if audio_kind == "mic":
            input_arg += f':audio="{mic}"'
        cmd += ["-f", "dshow", "-i", input_arg]
        if audio_kind != "mic":
            cmd += extra_audio_input()
        cmd += ["-vf", scale_pad, "-map", "0:v"]
        if audio_kind == "mic":
            cmd += ["-map", "0:a"]
        else:
            cmd += ["-map", "1:a"]
    elif mode == MODE_SCREEN_CAMERA:
        # Input 0: screen (gdigrab), Input 1: camera video (dshow),
        # Input 2: audio (mic dshow / wasapi loopback / silent lavfi) - jekono ekta thakbei
        cmd += ["-f", "gdigrab", "-framerate", fps_str, "-i", "desktop"]
        cmd += ["-f", "dshow", "-i", f'video="{camera}"']
        cmd += extra_audio_input()
        filter_complex = (
            f"[1:v]scale=320:-1[cam];"
            f"[0:v][cam]overlay=W-w-16:H-h-16[tmp];"
            f"[tmp]{scale_pad}[v]"
        )
        cmd += ["-filter_complex", filter_complex, "-map", "[v]"]
        cmd += ["-map", "2:a"]
    else:  # MODE_SCREEN
        # Input 0: screen (gdigrab), Input 1: audio (mic dshow / wasapi loopback / silent lavfi)
        cmd += ["-f", "gdigrab", "-framerate", fps_str, "-i", "desktop"]
        cmd += extra_audio_input()
        cmd += ["-vf", scale_pad, "-map", "0:v"]
        cmd += ["-map", "1:a"]

    # Encode (shob mode ei common) - audio track shob somoy thake (mic ba silent)
    # Low-latency (v3 "Super Fast"): ultrafast + zerolatency, keyframe proti 1s (g=30 @30fps),
    # VBV bufsize = bitrate (preset e set kora), packet flush sathe sathe, muxer delay nai
    cmd += [
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", preset["vbitrate"], "-maxrate", preset["maxrate"], "-bufsize", preset["bufsize"],
        "-pix_fmt", "yuv420p", "-g", "30", "-keyint_min", "30", "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
    ]
    cmd += ["-flush_packets", "1", "-max_delay", "0", "-f", "flv", rtmp_url]
    return cmd


def run_selftest():
    """GUI chara basic check. ffmpeg na thakle o PASS (shudhu warning) - command banano tai ashol check."""
    ff = find_ffmpeg()
    print("ffmpeg:", ff or "NOT FOUND (warning only - Linux VM e na thaka normal, Windows EXE te bundle thakbe)")
    test_url = RTMP_DEFAULT + "/TESTKEY"

    cmd_cam = build_command(MODE_CAMERA, "Test Camera", "Test Mic", test_url, "720p (4500 kbps)", 30)
    print("camera command:", " ".join(cmd_cam))
    joined = " ".join(cmd_cam)
    assert "dshow" in joined, "camera mode e dshow missing"
    assert 'video="Test Camera"' in joined and 'audio="Test Mic"' in joined, "camera/mic input wrong"
    assert "flv" in cmd_cam and cmd_cam[-1] == test_url and cmd_cam[-1].endswith("/TESTKEY"), "camera rtmp/flv wrong"

    assert "anullsrc" not in joined, "mic thakle camera mode e anullsrc thaka uchit na"

    cmd_cam_nomic = build_command(MODE_CAMERA, "Test Camera", "", test_url, "720p (4500 kbps)", 30)
    print("camera (no mic) command:", " ".join(cmd_cam_nomic))
    joined_nomic = " ".join(cmd_cam_nomic)
    assert "audio=" not in joined_nomic, "mic faka hole audio= thaka uchit na"
    assert "anullsrc=channel_layout=stereo:sample_rate=44100" in joined_nomic, "camera no-mic e silent audio (anullsrc) missing"
    assert "lavfi" in cmd_cam_nomic, "camera no-mic e lavfi input missing"
    assert "1:a" in cmd_cam_nomic, "camera no-mic e silent audio map (1:a) missing"
    assert "-an" not in cmd_cam_nomic, "camera no-mic e -an thaka uchit na (audio track lagbei)"
    assert "aac" in cmd_cam_nomic, "camera no-mic e aac encode missing"

    cmd_scr = build_command(MODE_SCREEN, "", "Test Mic", test_url, "1080p (6000 kbps)", 30)
    print("screen command:", " ".join(cmd_scr))
    joined = " ".join(cmd_scr)
    assert "gdigrab" in joined and "desktop" in cmd_scr, "screen mode e gdigrab/desktop missing"
    assert "dshow" in joined, "screen mode e mic er dshow missing"
    assert "6000k" in cmd_scr, "1080p bitrate wrong"
    assert "flv" in cmd_scr and cmd_scr[-1].endswith("/TESTKEY"), "screen rtmp/flv wrong"
    assert "anullsrc" not in joined, "mic thakle screen mode e anullsrc thaka uchit na"

    # v3 "Super Fast" low-latency check (screen mode, 1080p preset)
    assert "ultrafast" in cmd_scr, "v3: x264 preset ultrafast missing"
    assert "zerolatency" in cmd_scr, "v3: tune zerolatency missing"
    assert "nobuffer" in cmd_scr, "v3: fflags nobuffer missing"
    assert "low_delay" in cmd_scr, "v3: flags low_delay missing"
    assert "-flush_packets" in cmd_scr and "flush_packets" in " ".join(cmd_scr), "v3: flush_packets missing"
    assert cmd_scr[cmd_scr.index("-g") + 1] == "30", "v3: keyframe interval -g 30 na"
    assert cmd_scr[cmd_scr.index("-keyint_min") + 1] == "30", "v3: keyint_min 30 na"
    assert cmd_scr[cmd_scr.index("-bufsize") + 1] == cmd_scr[cmd_scr.index("-b:v") + 1] == "6000k", \
        "v3: bufsize bitrate er soman (1x VBV) na"
    assert "veryfast" not in cmd_scr, "v3: purano veryfast preset roye geche"

    cmd_scr_nomic = build_command(MODE_SCREEN, "", "", test_url, "720p (4500 kbps)", 30)
    print("screen (no mic) command:", " ".join(cmd_scr_nomic))
    joined_scr_nomic = " ".join(cmd_scr_nomic)
    assert "gdigrab" in joined_scr_nomic and "desktop" in cmd_scr_nomic, "screen no-mic e gdigrab/desktop missing"
    assert "anullsrc=channel_layout=stereo:sample_rate=44100" in joined_scr_nomic, "screen no-mic e silent audio (anullsrc) missing"
    assert "1:a" in cmd_scr_nomic, "screen no-mic e silent audio map (1:a) missing"
    assert "-an" not in cmd_scr_nomic, "screen no-mic e -an thaka uchit na (audio track lagbei)"
    assert "aac" in cmd_scr_nomic, "screen no-mic e aac encode missing"
    assert cmd_scr_nomic[-1].endswith("/TESTKEY"), "screen no-mic rtmp wrong"

    cmd_both = build_command(MODE_SCREEN_CAMERA, "Test Camera", "Test Mic", test_url, "480p (2500 kbps)", 30)
    print("screen+camera command:", " ".join(cmd_both))
    joined = " ".join(cmd_both)
    assert "gdigrab" in joined and "dshow" in joined, "screen+camera mode e gdigrab/dshow missing"
    assert "overlay=W-w-16:H-h-16" in joined, "overlay filter missing"
    assert "scale=320:-1" in joined, "camera overlay scale missing"
    assert "[v]" in cmd_both, "overlay output map [v] missing"
    assert "2:a" in cmd_both, "mic audio map (input 2) missing"
    assert "2500k" in cmd_both, "480p bitrate wrong"
    assert "flv" in cmd_both and cmd_both[-1].endswith("/TESTKEY"), "screen+camera rtmp/flv wrong"
    assert "anullsrc" not in joined, "mic thakle screen+camera mode e anullsrc thaka uchit na"

    cmd_both_nomic = build_command(MODE_SCREEN_CAMERA, "Test Camera", "", test_url, "720p (4500 kbps)", 30)
    print("screen+camera (no mic) command:", " ".join(cmd_both_nomic))
    joined_both_nomic = " ".join(cmd_both_nomic)
    assert "overlay=W-w-16:H-h-16" in joined_both_nomic, "screen+camera no-mic e overlay missing"
    assert "anullsrc=channel_layout=stereo:sample_rate=44100" in joined_both_nomic, "screen+camera no-mic e silent audio (anullsrc) missing"
    assert "2:a" in cmd_both_nomic, "screen+camera no-mic e silent audio map (2:a) missing"
    assert "-an" not in cmd_both_nomic, "screen+camera no-mic e -an thaka uchit na (audio track lagbei)"
    assert "aac" in cmd_both_nomic, "screen+camera no-mic e aac encode missing"
    assert cmd_both_nomic[-1].endswith("/TESTKEY"), "screen+camera no-mic rtmp wrong"

    # PC Sound (Stereo Mix) resolve check
    resolved = resolve_audio(AUDIO_PC_STEREO, ["Microphone (USB)", "Stereo Mix (Realtek(R) Audio)"])
    assert resolved == "Stereo Mix (Realtek(R) Audio)", f"Stereo Mix resolve (exact device) wrong: {resolved}"
    assert resolve_audio(AUDIO_PC_STEREO, ["Microphone (USB)"]) == "Stereo Mix", "Stereo Mix resolve (default name) wrong"
    assert resolve_audio(AUDIO_PC_STEREO, []) == "Stereo Mix", "Stereo Mix resolve (no devices) wrong"
    assert resolve_audio("Microphone (USB)", ["Microphone (USB)"]) == "Microphone (USB)", "resolve_audio ashol mic bodle dilo"
    assert resolve_audio("", ["Microphone (USB)"]) == "", "resolve_audio faka value bodle dilo"
    assert resolve_audio(AUDIO_PC_WASAPI, []) == AUDIO_PC_WASAPI, "resolve_audio WASAPI entry bodle dilo"

    cmd_sm = build_command(MODE_SCREEN, "", resolved, test_url, "720p (4500 kbps)", 30)
    print("screen (Stereo Mix) command:", " ".join(cmd_sm))
    joined_sm = " ".join(cmd_sm)
    assert 'audio="Stereo Mix (Realtek(R) Audio)"' in joined_sm, "screen Stereo Mix dshow audio input missing"
    assert "dshow" in joined_sm, "screen Stereo Mix e dshow missing"
    assert "1:a" in cmd_sm, "screen Stereo Mix e audio map (1:a) missing"
    assert "anullsrc" not in joined_sm, "Stereo Mix thakle anullsrc thaka uchit na"

    cmd_sm_default = build_command(MODE_SCREEN, "", AUDIO_PC_STEREO, test_url, "720p (4500 kbps)", 30)
    assert 'audio="Stereo Mix"' in " ".join(cmd_sm_default), "synthetic Stereo Mix entry default name e resolve holo na"
    assert AUDIO_PC_STEREO not in " ".join(cmd_sm_default), "synthetic entry name tai device hishebe chole gelo"

    # PC Sound (WASAPI loopback) check
    cmd_wasapi = build_command(MODE_SCREEN, "", AUDIO_PC_WASAPI, test_url, "720p (4500 kbps)", 30)
    print("screen (WASAPI loopback) command:", " ".join(cmd_wasapi))
    joined_wasapi = " ".join(cmd_wasapi)
    assert "wasapi" in cmd_wasapi, "screen WASAPI mode e wasapi missing"
    assert any("loopback" in part for part in cmd_wasapi), "screen WASAPI mode e loopback missing"
    assert "default" in cmd_wasapi, "screen WASAPI mode e default device missing"
    assert "1:a" in cmd_wasapi, "screen WASAPI mode e audio map (1:a) missing"
    assert "anullsrc" not in joined_wasapi, "WASAPI thakle anullsrc thaka uchit na"
    assert "-an" not in cmd_wasapi, "WASAPI mode e -an thaka uchit na"

    cmd_both_wasapi = build_command(MODE_SCREEN_CAMERA, "Test Camera", AUDIO_PC_WASAPI, test_url, "720p (4500 kbps)", 30)
    joined_both_wasapi = " ".join(cmd_both_wasapi)
    assert "wasapi" in cmd_both_wasapi and any("loopback" in part for part in cmd_both_wasapi), "screen+camera WASAPI input missing"
    assert "2:a" in cmd_both_wasapi, "screen+camera WASAPI mode e audio map (2:a) missing"
    assert "anullsrc" not in joined_both_wasapi, "screen+camera WASAPI te anullsrc thaka uchit na"

    cmd_cam_wasapi = build_command(MODE_CAMERA, "Test Camera", AUDIO_PC_WASAPI, test_url, "720p (4500 kbps)", 30)
    assert "wasapi" in cmd_cam_wasapi and "1:a" in cmd_cam_wasapi, "camera WASAPI mode e wasapi/1:a missing"
    assert 'audio=' not in " ".join(cmd_cam_wasapi), "camera WASAPI mode e dshow audio= thaka uchit na"

    # Device parser check (sample output diye - ashol device lagbe na)
    sample = '[dshow @ 0000]  "Integrated Camera" (video)\n[dshow @ 0000]  "Microphone (USB)" (audio)\n'
    vids, auds = parse_devices(sample)
    assert vids == ["Integrated Camera"] and auds == ["Microphone (USB)"], f"parse_devices wrong: {vids} {auds}"
    assert parse_devices("") == ([], []), "parse_devices empty output e crash/ vul result"

    print("SELFTEST: PASS")
    return 0


# ---------------- GUI ----------------
def main_gui():
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title("RB RAKIB STREAMER")
            self.geometry("700x650")
            self.minsize(640, 590)
            self.proc = None
            self.streaming = False
            self.start_time = None

            self.mode_var = tk.StringVar(value=MODE_CAMERA)
            self.camera_var = tk.StringVar()
            self.mic_var = tk.StringVar()
            self.key_var = tk.StringVar()
            self.preset_var = tk.StringVar(value="720p (4500 kbps)")
            self.rtmp_var = tk.StringVar(value=RTMP_DEFAULT)
            self.fps_var = tk.StringVar(value="30")
            self.status_var = tk.StringVar(value="Status: Stopped")
            self.time_var = tk.StringVar(value="Elapsed: 00:00:00")

            self._build_ui()
            self._tick()
            self.protocol("WM_DELETE_WINDOW", self._on_close)

        def _build_ui(self):
            pad = {"padx": 10, "pady": 5}
            frm = tk.Frame(self)
            frm.pack(fill="both", expand=True, padx=8, pady=8)

            tk.Label(frm, text="Source Mode:", font=("", 10, "bold")).grid(row=0, column=0, sticky="w", **pad)
            modes = tk.Frame(frm)
            modes.grid(row=0, column=1, columnspan=2, sticky="w", **pad)
            tk.Radiobutton(modes, text="1) Camera", variable=self.mode_var, value=MODE_CAMERA).pack(side="left")
            tk.Radiobutton(modes, text="2) Screen", variable=self.mode_var, value=MODE_SCREEN).pack(side="left")
            tk.Radiobutton(modes, text="3) Screen + Camera", variable=self.mode_var, value=MODE_SCREEN_CAMERA).pack(side="left")

            tk.Label(frm, text="Camera:").grid(row=1, column=0, sticky="w", **pad)
            self.camera_combo = ttk.Combobox(frm, textvariable=self.camera_var, width=50)
            self.camera_combo.grid(row=1, column=1, sticky="we", **pad)
            tk.Button(frm, text="Refresh Devices", command=self._refresh_devices).grid(row=1, column=2, **pad)

            tk.Label(frm, text="Microphone:").grid(row=2, column=0, sticky="w", **pad)
            self.mic_combo = ttk.Combobox(frm, textvariable=self.mic_var, width=50)
            self.mic_combo.grid(row=2, column=1, sticky="we", **pad)
            # PC sound er synthetic entry gula shuru thekei dropdown e thake (Refresh dile ashol device shoho)
            self.mic_combo["values"] = list(AUDIO_SYNTHETIC)
            tk.Button(frm, text="Check ffmpeg", command=self._check_ffmpeg).grid(row=2, column=2, **pad)

            tk.Label(frm, text="PC er sound (video/gan) live e shonate chaile 'PC Sound' select koro. "
                               "Stereo Mix kaj na korle Windows Sound settings > Recording theke Stereo Mix "
                               "Enable koro, ba WASAPI loopback try koro.",
                     font=("", 8), fg="gray", wraplength=540, justify="left").grid(row=3, column=1, sticky="w", padx=10, pady=0)

            tk.Label(frm, text="Facebook Stream Key:").grid(row=4, column=0, sticky="w", **pad)
            self.key_entry = tk.Entry(frm, textvariable=self.key_var, width=52, show="*")
            self.key_entry.grid(row=4, column=1, sticky="we", **pad)
            self.show_btn = tk.Button(frm, text="Show", command=self._toggle_key)
            self.show_btn.grid(row=4, column=2, **pad)

            tk.Label(frm, text="Quality:").grid(row=5, column=0, sticky="w", **pad)
            tk.OptionMenu(frm, self.preset_var, *PRESETS.keys()).grid(row=5, column=1, sticky="w", **pad)

            tk.Label(frm, text="Screen FPS:").grid(row=6, column=0, sticky="w", **pad)
            tk.Entry(frm, textvariable=self.fps_var, width=8).grid(row=6, column=1, sticky="w", **pad)

            tk.Label(frm, text="RTMPS Server:").grid(row=7, column=0, sticky="w", **pad)
            tk.Entry(frm, textvariable=self.rtmp_var, width=52).grid(row=7, column=1, sticky="we", **pad)

            btns = tk.Frame(frm)
            btns.grid(row=8, column=0, columnspan=3, **pad)
            self.start_btn = tk.Button(btns, text="▶  Start Direct Live", bg="#c0392b", fg="white",
                                       font=("", 11, "bold"), width=20, command=self._start)
            self.start_btn.pack(side="left", padx=5)
            self.stop_btn = tk.Button(btns, text="■  Stop", width=14, state="disabled", command=self._stop_manual)
            self.stop_btn.pack(side="left", padx=5)
            tk.Button(btns, text="Facebook Live Producer kholo", command=self._open_producer).pack(side="left", padx=5)

            tk.Label(frm, textvariable=self.status_var, font=("", 10, "bold")).grid(row=9, column=0, columnspan=2, sticky="w", **pad)
            tk.Label(frm, textvariable=self.time_var).grid(row=9, column=2, sticky="e", **pad)

            tk.Label(frm, text="Log:").grid(row=10, column=0, sticky="w", **pad)
            self.log = scrolledtext.ScrolledText(frm, height=14, state="disabled", font=("Consolas", 8))
            self.log.grid(row=11, column=0, columnspan=3, sticky="nsew", **pad)
            tk.Label(frm, text="Derite dekhale: Live Producer > Settings > Stream latency 'Low' select koro. "
                               "RTMP live e 5-10 second delay savabik, browser-er direct live er moto instant hoy na.",
                     font=("", 8), fg="gray", wraplength=640, justify="left").grid(row=12, column=0, columnspan=3, sticky="w", padx=10, pady=2)
            frm.rowconfigure(11, weight=1)
            frm.columnconfigure(1, weight=1)

            self._log_line("Ready. Age Facebook > Live video > Go Live (Live Producer) e giye stream key nao, ekhane boshao.")
            self._log_line("Refresh Devices chap diye camera/mic select koro, tarpor mode bechhe Start Direct Live chap dao.")
            self._log_line("Note: Screen + Camera mode e camera chhoto kore bottom-right corner e dekhabe (320 wide).")

        # ---------- helpers ----------
        def _open_producer(self):
            webbrowser.open("https://www.facebook.com/live/producer")

        def _toggle_key(self):
            if self.key_entry.cget("show") == "*":
                self.key_entry.config(show="")
                self.show_btn.config(text="Hide")
            else:
                self.key_entry.config(show="*")
                self.show_btn.config(text="Show")

        def _check_ffmpeg(self):
            ff = find_ffmpeg()
            if ff:
                messagebox.showinfo("ffmpeg", f"ffmpeg pawa geche:\n{ff}")
            else:
                messagebox.showerror("ffmpeg", "ffmpeg pawa jay ni!\nEXE build e ffmpeg bundle thake - shei EXE use koro.")

        def _refresh_devices(self):
            if not find_ffmpeg():
                self._check_ffmpeg()
                return
            self._log_line("Device khujchi... (ffmpeg -list_devices)")
            vids, auds = list_devices()
            if vids:
                self.camera_combo["values"] = vids
                # Field faka thakle prothom camera ta auto-select kore dey
                if not self.camera_var.get().strip():
                    self.camera_var.set(vids[0])
            # Audio dropdown: synthetic PC Sound entry gula shobar upore, tarpor ashol device gula
            self.mic_combo["values"] = list(AUDIO_SYNTHETIC) + auds
            if auds:
                # Field faka thakle prothom ashol mic ta auto-select kore dey
                if not self.mic_var.get().strip():
                    self.mic_var.set(auds[0])
            if vids or auds:
                self._log_line(f"Device pawa geche - Camera: {len(vids)} ta, Mic/Audio: {len(auds)} ta.")
            else:
                self._log_line("Kono device list pawa jay ni. Camera/mic er name haate likhe o deya jabe (dropdown editable).")

        def _log_line(self, text):
            self.log.config(state="normal")
            self.log.insert("end", str(text).rstrip() + "\n")
            self.log.see("end")
            self.log.config(state="disabled")

        # ---------- streaming ----------
        def _start(self):
            mode = self.mode_var.get()
            key = self.key_var.get().strip()
            self.key_var.set(key)
            if not key:
                messagebox.showerror("Error", "Facebook stream key boshao.")
                return
            if len(key) < 20:
                messagebox.showerror("Error", "Stream key ta vul mone hocche (onek chhoto). Live Producer theke notun kore sothik key ta copy kore boshao.")
                return
            if mode in (MODE_CAMERA, MODE_SCREEN_CAMERA) and not self.camera_var.get().strip():
                messagebox.showerror("Error", "Age Refresh Devices diye camera select koro, ba camera er name likho.")
                return
            if not find_ffmpeg():
                self._check_ffmpeg()
                return
            try:
                fps = int(float(self.fps_var.get().strip() or "30"))
            except Exception:
                messagebox.showerror("Error", "Screen FPS thik kore number boshao (jemon 30).")
                return
            self.fps_var.set(str(fps))
            self.streaming = True
            self.start_time = time.time()
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.status_var.set("Status: LIVE (direct)")
            self._launch_ffmpeg()

        def _launch_ffmpeg(self):
            rtmp_full = self.rtmp_var.get().strip().rstrip("/") + "/" + self.key_var.get().strip()
            try:
                fps = int(float(self.fps_var.get().strip() or "30"))
            except Exception:
                fps = 30
            # "PC Sound" synthetic entry select kora thakle ashol device/loopback e resolve kore ney
            audio_devices = [v for v in self.mic_combo["values"] if v not in AUDIO_SYNTHETIC]
            audio = resolve_audio(self.mic_var.get().strip(), audio_devices)
            if audio != self.mic_var.get().strip():
                self._log_line(f"Audio source: {audio}")
            cmd = build_command(self.mode_var.get(), self.camera_var.get().strip(),
                                audio, rtmp_full, self.preset_var.get(), fps)
            safe_cmd = cmd[:-1] + ["<RTMP_URL_HIDDEN>"]
            self._log_line("Starting: " + " ".join(safe_cmd))
            try:
                self.proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            except Exception as e:
                self._log_line(f"ffmpeg start fail: {e}")
                self._stopped_ui()
                return
            threading.Thread(target=self._read_output, daemon=True).start()

        def _read_output(self):
            try:
                for line in self.proc.stdout:
                    self.after(0, self._log_line, line)
            except Exception:
                pass
            code = self.proc.wait() if self.proc else None
            self.after(0, self._on_ffmpeg_exit, code)

        def _on_ffmpeg_exit(self, code):
            if not self.streaming:
                return
            self._log_line(f"ffmpeg bondho hoye geche (code {code}). Direct live e auto-restart nai - dorkar hole abar Start chap dao.")
            self._stopped_ui()

        def _stop_manual(self):
            self.streaming = False
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.terminate()
                except Exception:
                    pass
            self._stopped_ui()
            self._log_line("Stream bondho kora hoyeche.")

        def _stopped_ui(self):
            self.streaming = False
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
            self.status_var.set("Status: Stopped")

        def _tick(self):
            if self.streaming and self.start_time:
                s = int(time.time() - self.start_time)
                self.time_var.set(f"Elapsed: {s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}")
            self.after(1000, self._tick)

        def _on_close(self):
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.terminate()
                except Exception:
                    pass
            self.destroy()

    app = App()
    app.mainloop()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(run_selftest())
    main_gui()
