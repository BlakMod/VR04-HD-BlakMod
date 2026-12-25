#!/usr/bin/env python3
"""
BlakMod VR04 HD — 1-Click PC Screen -> Goggles Streamer (1080p60 HEVC, No Python Required)
Streams Windows desktop or FPV simulators (Liftoff / Velocidrone / Uncrashed / Tryp FPV)
directly to BetaFPV VR04 HD over USB-C (192.168.3.1:8089) using hardware HEVC encoding
(AMD AMF / NVIDIA NVENC / Intel QSV / fallback CPU libx265).
"""
import datetime
import json
import os
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path

APP_VERSION = "v1.0.0-beta2"

BG = "#060a12"
CARD = "#0f172a"
BORDER = "#1e293b"
CYAN = "#38bdf8"
ORANGE = "#fb923c"
GREEN = "#22c55e"
RED = "#ef4444"
TEXT = "#f8fafc"
MUTED = "#94a3b8"

TEXTS = {
    "EN": {
        "title": f"BlakMod VR04 HD — PC Screen Stream ({APP_VERSION})",
        "subtitle": "Low-Latency 1080p60 HEVC  •  Play FPV Simulators (Liftoff / Velocidrone / Uncrashed) in Your Goggles!",
        "goggles_wait": "Waiting for VR04 HD on {host}:{port} (power ON in fpvOS HD mode via USB-C)...",
        "goggles_ok": "VR04 HD Ready on {host}:{port} — Click START STREAM!",
        "goggles_live": "STREAMING LIVE  •  {fps:.1f} fps  •  {mbps:.2f} Mbps  •  {el:.0f}s",
        "lbl_enc": "HEVC Encoder:",
        "lbl_cap": "Capture Mode:",
        "lbl_mon": "Monitor #:",
        "lbl_fps": "FPS:",
        "lbl_qual": "Quality:",
        "chk_rec": "Also save local MP4 copy in recordings/",
        "btn_start": "START PC → GOGGLES STREAM",
        "btn_stop": "STOP STREAM",
        "err_no_ff": "Bundled ffmpeg.exe not found!",
        "err_conn": "Could not connect to VR04 HD at {host}:{port}.\nMake sure goggles are powered ON in fpvOS HD mode and connected via USB-C data cable.",
    },
    "PL": {
        "title": f"BlakMod VR04 HD — Stream Ekranu PC na Gogle ({APP_VERSION})",
        "subtitle": "Niskoopóźnieniowe 1080p60 HEVC  •  Lataj w symulatorach FPV (Liftoff / Velocidrone / Uncrashed) w goglach!",
        "goggles_wait": "Czekam na VR04 HD pod {host}:{port} (włączone w trybie fpvOS HD po kablu USB-C)...",
        "goggles_ok": "Gogle VR04 HD gotowe ({host}:{port}) — kliknij START!",
        "goggles_live": "STREAM NA ŻYWO  •  {fps:.1f} fps  •  {mbps:.2f} Mbps  •  {el:.0f}s",
        "lbl_enc": "Enkoder HEVC:",
        "lbl_cap": "Przechwytywanie:",
        "lbl_mon": "Monitor #:",
        "lbl_fps": "FPS:",
        "lbl_qual": "Jakość:",
        "chk_rec": "Zapisz też lokalną kopię MP4 w recordings/",
        "btn_start": "URUCHOM STREAM PC → GOGLE",
        "btn_stop": "ZATRZYMAJ STREAM",
        "err_no_ff": "Nie znaleziono wbudowanego pliku ffmpeg.exe!",
        "err_conn": "Nie udało się połączyć z goglami VR04 HD ({host}:{port}).\nUpewnij się, że gogle są włączone w trybie fpvOS HD i podpięte kablem USB-C z danymi.",
    },
}


def find_ffmpeg() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for cand in (
        base / "bundled" / "ffmpeg.exe",
        base / "ffmpeg.exe",
        Path(__file__).resolve().parent / "bundled" / "ffmpeg.exe",
    ):
        if cand.exists():
            return str(cand)
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    return None


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base / rel
    if p.exists():
        return p
    return Path(__file__).resolve().parent / rel


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def detect_encoder(ffmpeg_exe: str) -> str:
    cf = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        enc_text = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=6, creationflags=cf
        ).stdout
    except Exception:
        enc_text = ""
    try:
        gpu = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController).Name -join ' '"],
            capture_output=True, text=True, timeout=5, creationflags=cf
        ).stdout.lower()
    except Exception:
        gpu = ""
    if ("radeon" in gpu or "amd" in gpu) and "hevc_amf" in enc_text:
        return "hevc_amf"
    if ("nvidia" in gpu or "geforce" in gpu or "rtx" in gpu or "gtx" in gpu) and "hevc_nvenc" in enc_text:
        return "hevc_nvenc"
    if "intel" in gpu and "hevc_qsv" in enc_text:
        return "hevc_qsv"
    return "libx265"


def build_ffmpeg_cmd(ffmpeg_exe: str, encoder: str, fps: int, quality: str, capture_mode: str, monitor_idx: int) -> list[str]:
    q_map = {
        "High (16 Mbps)": (16, 18, 20),
        "Balanced (12 Mbps)": (12, 20, 22),
        "Fast (8 Mbps)": (8, 23, 25),
    }
    mbps, qp_i, qp_p = q_map.get(quality, (12, 18, 20))
    br = f"{mbps}M"

    cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "warning"]
    if capture_mode == "ddagrab":
        cmd += [
            "-filter_complex",
            f"ddagrab=output_idx={monitor_idx}:framerate={fps}:video_size=1920x1080,hwdownload,format=bgra,format=nv12",
        ]
    else:
        cmd += [
            "-f", "gdigrab", "-framerate", str(fps), "-i", "desktop",
            "-vf", "scale=1920:1080,format=nv12",
        ]

    if encoder == "hevc_amf":
        cmd += [
            "-c:v", "hevc_amf", "-usage", "lowlatency", "-quality", "balanced",
            "-rc", "cqp", "-qp_i", str(qp_i), "-qp_p", str(qp_p),
            "-g", str(fps), "-header_insertion_mode", "idr",
        ]
    elif encoder == "hevc_nvenc":
        cmd += [
            "-c:v", "hevc_nvenc", "-preset", "p1", "-tune", "ull",
            "-rc", "cbr", "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-g", str(fps), "-bf", "0", "-repeat_headers", "1",
        ]
    elif encoder == "hevc_qsv":
        cmd += [
            "-c:v", "hevc_qsv", "-preset", "veryfast", "-low_power", "1",
            "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-g", str(fps), "-bf", "0",
        ]
    else:
        cmd += [
            "-c:v", "libx265", "-preset", "ultrafast", "-tune", "zerolatency",
            "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-x265-params", f"bframes=0:repeat-headers=1:keyint={fps}",
        ]

    cmd += ["-an", "-f", "hevc", "-"]
    return cmd


def iter_hevc_access_units(pipe):
    buf = bytearray()
    au = bytearray()
    au_nal = 0
    au_key = False
    au_has_vcl = False
    sc4 = b"\x00\x00\x00\x01"

    def find_sc(b, start):
        i = b.find(b"\x00\x00\x01", start)
        if i < 0:
            return -1, 0
        if i > 0 and b[i - 1] == 0:
            return i - 1, 4
        return i, 3

    def handle_nal(nal_body):
        nonlocal au, au_nal, au_key, au_has_vcl
        out_list = []
        if len(nal_body) < 2:
            return out_list
        nal_type = (nal_body[0] >> 1) & 0x3F
        is_vcl = nal_type <= 31
        first_slice = is_vcl and len(nal_body) >= 3 and ((nal_body[2] & 0x80) != 0)
        if au_has_vcl and ((not is_vcl) or first_slice):
            out_list.append((bytes(au), au_nal, au_key))
            au.clear()
            au_nal = 0
            au_key = False
            au_has_vcl = False
        if nal_type in (32, 33, 34):
            out_list.append((sc4 + nal_body, nal_type, False))
            return out_list
        if is_vcl:
            au += sc4
            au += nal_body
            au_has_vcl = True
            au_nal = nal_type
            if 16 <= nal_type <= 21:
                au_key = True
        return out_list

    while True:
        chunk = pipe.read(65536)
        if not chunk:
            break
        buf += chunk
        pos, sclen = find_sc(buf, 0)
        if pos < 0:
            if len(buf) > 4:
                del buf[:-4]
            continue
        while True:
            nxt, nxt_len = find_sc(buf, pos + sclen)
            if nxt < 0:
                if pos > 0:
                    del buf[:pos]
                break
            nal_body = bytes(buf[pos + sclen : nxt])
            for item in handle_nal(nal_body):
                yield item
            pos, sclen = nxt, nxt_len
    pos, sclen = find_sc(buf, 0)
    if pos >= 0 and len(buf) > pos + sclen:
        for item in handle_nal(bytes(buf[pos + sclen :])):
            yield item
    if au_has_vcl and au:
        yield (bytes(au), au_nal, au_key)


class BlakModPCStreamApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.lang = "EN"
        self.host = "192.168.3.1"
        self.port = 8089
        self.streaming = False
        self.stop_ev = threading.Event()
        self.goggles_ready = False
        self.q: queue.Queue = queue.Queue()
        self.ffmpeg_exe = find_ffmpeg()
        self.auto_enc = detect_encoder(self.ffmpeg_exe) if self.ffmpeg_exe else "libx265"

        self.root.geometry("700x520")
        self.root.minsize(640, 480)
        self.root.configure(bg=BG)
        ico = resource_path("bundled/blakmod.ico")
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        self._build_ui()
        self._apply_lang()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_queue()
        threading.Thread(target=self._probe_loop, daemon=True).start()

    def t(self, key: str, **kw) -> str:
        s = TEXTS[self.lang][key]
        return s.format(**kw) if kw else s

    def _build_ui(self):
        tk.Frame(self.root, bg=ORANGE, height=3).pack(fill="x")

        hdr = tk.Frame(self.root, bg=BG, padx=20, pady=12)
        hdr.pack(fill="x")
        left = tk.Frame(hdr, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        row = tk.Frame(left, bg=BG)
        row.pack(anchor="w")
        tk.Label(row, text="PC STREAM", font=("Segoe UI", 18, "bold"), fg=ORANGE, bg=BG).pack(side="left")
        tk.Label(row, text="  |  ", font=("Segoe UI", 16), fg="#334155", bg=BG).pack(side="left")
        tk.Label(row, text="BLAK", font=("Segoe UI", 18, "bold"), fg=TEXT, bg=BG).pack(side="left")
        tk.Label(row, text="MOD", font=("Segoe UI", 18, "bold"), fg=CYAN, bg=BG).pack(side="left")
        self.lbl_sub = tk.Label(left, text="", font=("Segoe UI", 9), fg=MUTED, bg=BG)
        self.lbl_sub.pack(anchor="w", pady=(2, 0))

        lbar = tk.Frame(hdr, bg=BG)
        lbar.pack(side="right", anchor="n")
        self.btn_en = tk.Button(lbar, text="EN", width=4, font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", command=lambda: self._set_lang("EN"))
        self.btn_en.pack(side="left", padx=2)
        self.btn_pl = tk.Button(lbar, text="PL", width=4, font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", command=lambda: self._set_lang("PL"))
        self.btn_pl.pack(side="left", padx=2)

        card = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=14)
        card.pack(fill="x", padx=20, pady=(0, 12))

        srow = tk.Frame(card, bg=CARD)
        srow.pack(fill="x", pady=(0, 12))
        self.dot_cv = tk.Canvas(srow, width=14, height=14, bg=CARD, highlightthickness=0)
        self.dot_cv.pack(side="left", padx=(0, 8), pady=2)
        self.dot_id = self.dot_cv.create_oval(2, 2, 12, 12, fill=ORANGE, outline="")
        self.lbl_status = tk.Label(srow, text="", font=("Segoe UI", 10, "bold"), fg=ORANGE, bg=CARD)
        self.lbl_status.pack(side="left")

        grid = tk.Frame(card, bg=CARD)
        grid.pack(fill="x", pady=(0, 12))

        self.lbl_enc = tk.Label(grid, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_enc.grid(row=0, column=0, sticky="w", pady=4)
        self.enc_var = tk.StringVar(value=f"Auto ({self.auto_enc})")
        ttk.Combobox(
            grid, textvariable=self.enc_var, state="readonly", width=20,
            values=[f"Auto ({self.auto_enc})", "hevc_amf", "hevc_nvenc", "hevc_qsv", "libx265"],
        ).grid(row=0, column=1, sticky="w", padx=(6, 18), pady=4)

        self.lbl_cap = tk.Label(grid, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_cap.grid(row=0, column=2, sticky="w", pady=4)
        self.cap_var = tk.StringVar(value="ddagrab")
        ttk.Combobox(
            grid, textvariable=self.cap_var, state="readonly", width=12,
            values=["ddagrab", "gdigrab"],
        ).grid(row=0, column=3, sticky="w", padx=6, pady=4)

        self.lbl_mon = tk.Label(grid, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_mon.grid(row=1, column=0, sticky="w", pady=4)
        self.mon_var = tk.StringVar(value="0")
        ttk.Combobox(
            grid, textvariable=self.mon_var, state="readonly", width=6,
            values=["0", "1", "2", "3"],
        ).grid(row=1, column=1, sticky="w", padx=(6, 18), pady=4)

        self.lbl_fps = tk.Label(grid, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_fps.grid(row=1, column=2, sticky="w", pady=4)
        self.fps_var = tk.StringVar(value="60")
        ttk.Combobox(
            grid, textvariable=self.fps_var, state="readonly", width=6,
            values=["60", "30"],
        ).grid(row=1, column=3, sticky="w", padx=6, pady=4)

        self.lbl_qual = tk.Label(grid, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_qual.grid(row=2, column=0, sticky="w", pady=4)
        self.qual_var = tk.StringVar(value="High (16 Mbps)")
        ttk.Combobox(
            grid, textvariable=self.qual_var, state="readonly", width=20,
            values=["High (16 Mbps)", "Balanced (12 Mbps)", "Fast (8 Mbps)"],
        ).grid(row=2, column=1, sticky="w", padx=(6, 18), pady=4)

        self.rec_var = tk.BooleanVar(value=False)
        self.chk_rec = tk.Checkbutton(
            grid, text="", variable=self.rec_var, bg=CARD, fg=TEXT, selectcolor="#1e293b",
            activebackground=CARD, activeforeground=TEXT, font=("Segoe UI", 9),
        )
        self.chk_rec.grid(row=2, column=2, columnspan=2, sticky="w", pady=4)

        self.btn_start = tk.Button(
            card, text="", font=("Segoe UI", 12, "bold"), bg=ORANGE, fg="#04101c",
            activebackground="#fdba74", activeforeground="#04101c", relief="flat", pady=10,
            cursor="hand2", command=self._toggle_stream
        )
        self.btn_start.pack(fill="x", pady=(6, 0))

        log_frame = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=8)
        log_frame.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self.txt_log = tk.Text(log_frame, bg="#080d18", fg="#cbd5e1", font=("Consolas", 9), relief="flat", state="disabled", wrap="word")
        sb = tk.Scrollbar(log_frame, command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt_log.pack(side="left", fill="both", expand=True)

        self._log(f"BlakMod PC Stream {APP_VERSION} ready. Detected GPU encoder: {self.auto_enc}")
        if not self.ffmpeg_exe:
            self._log("WARNING: ffmpeg.exe not found!")

    def _set_lang(self, lang: str):
        self.lang = lang
        self._apply_lang()

    def _apply_lang(self):
        self.root.title(self.t("title"))
        self.lbl_sub.configure(text=self.t("subtitle"))
        self.lbl_enc.configure(text=self.t("lbl_enc"))
        self.lbl_cap.configure(text=self.t("lbl_cap"))
        self.lbl_mon.configure(text=self.t("lbl_mon"))
        self.lbl_fps.configure(text=self.t("lbl_fps"))
        self.lbl_qual.configure(text=self.t("lbl_qual"))
        self.chk_rec.configure(text=self.t("chk_rec"))
        self.btn_start.configure(text=self.t("btn_stop") if self.streaming else self.t("btn_start"))
        self.btn_en.configure(bg=CYAN if self.lang == "EN" else "#1e293b", fg="#04101c" if self.lang == "EN" else MUTED)
        self.btn_pl.configure(bg=CYAN if self.lang == "PL" else "#1e293b", fg="#04101c" if self.lang == "PL" else MUTED)
        if not self.streaming:
            self._refresh_idle_status()

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"[{ts}] {msg}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _refresh_idle_status(self):
        if self.goggles_ready:
            self.dot_cv.itemconfig(self.dot_id, fill=GREEN)
            self.lbl_status.configure(text=self.t("goggles_ok", host=self.host, port=self.port), fg=GREEN)
        else:
            self.dot_cv.itemconfig(self.dot_id, fill=ORANGE)
            self.lbl_status.configure(text=self.t("goggles_wait", host=self.host, port=self.port), fg=ORANGE)

    def _probe_loop(self):
        while not self.stop_ev.is_set():
            if not self.streaming:
                ok = False
                try:
                    s = socket.create_connection((self.host, self.port), timeout=0.8)
                    s.close()
                    ok = True
                except OSError:
                    ok = False
                if ok != self.goggles_ready:
                    self.goggles_ready = ok
                    self.q.put(("probe", ok))
            time.sleep(2.0)

    def _toggle_stream(self):
        if self.streaming:
            self.stop_ev.set()
            return
        if not self.ffmpeg_exe:
            messagebox.showerror("Error", self.t("err_no_ff"))
            return
        enc = self.enc_var.get()
        if enc.startswith("Auto"):
            enc = self.auto_enc
        cap = self.cap_var.get()
        mon = int(self.mon_var.get())
        fps = int(self.fps_var.get())
        qual = self.qual_var.get()
        rec = bool(self.rec_var.get())

        self.streaming = True
        self.stop_ev.clear()
        self.btn_start.configure(text=self.t("btn_stop"), bg=RED, fg=TEXT)
        threading.Thread(target=self._stream_worker, args=(enc, cap, mon, fps, qual, rec), daemon=True).start()

    def _stream_worker(self, enc: str, cap: str, mon: int, fps: int, qual: str, rec: bool):
        log = lambda m: self.q.put(("log", m))
        sock = None
        proc = None
        rec_f = None
        rec_raw = None
        rec_mp4 = None
        try:
            log(f"Connecting to VR04 HD at {self.host}:{self.port}...")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(4.0)
            sock.connect((self.host, self.port))
            sock.settimeout(None)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)

            cmd = build_ffmpeg_cmd(self.ffmpeg_exe, enc, fps, qual, cap, mon)
            log(f"Connected! Starting {enc} ({cap} mon={mon}, 1080p@{fps}, {qual})...")
            cf = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, creationflags=cf)

            if rec:
                rdir = app_dir() / "recordings"
                rdir.mkdir(parents=True, exist_ok=True)
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                rec_mp4 = rdir / f"BlakMod_PCStream_{ts}.mp4"
                rec_raw = rdir / f"BlakMod_PCStream_{ts}.hevc"
                rec_f = open(rec_raw, "wb")

            frames = 0
            total_b = 0
            t0 = time.monotonic()
            t_last = t0
            for au, nal, key in iter_hevc_access_units(proc.stdout):
                if self.stop_ev.is_set():
                    break
                sock.sendall(struct.pack("<IBB", len(au), nal, 1 if key else 0))
                sock.sendall(au)
                if rec_f:
                    rec_f.write(au)
                frames += 1
                total_b += len(au)
                now = time.monotonic()
                if now - t_last >= 1.0:
                    dt = now - t0
                    self.q.put(("live", (frames / dt, (total_b * 8.0) / (dt * 1e6), dt)))
                    t_last = now
            if frames == 0:
                err_txt = ""
                try:
                    err_txt = proc.stderr.read().decode(errors="replace")[-300:]
                except Exception:
                    pass
                log(f"Encoder stopped without frames. Try switching Capture to 'gdigrab' or Encoder to 'libx265'. {err_txt}")
        except OSError as e:
            self.q.put(("err", self.t("err_conn", host=self.host, port=self.port) + f"\n({e})"))
        except Exception as e:
            self.q.put(("err", str(e)))
        finally:
            if proc:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass
            if rec_f:
                rec_f.close()
                if rec_raw and rec_raw.exists() and rec_raw.stat().st_size > 0 and rec_mp4:
                    cf = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    subprocess.run([
                        self.ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                        "-fflags", "+genpts", "-r", str(fps), "-f", "hevc", "-i", str(rec_raw),
                        "-c:v", "copy", "-tag:v", "hvc1", "-movflags", "+faststart", str(rec_mp4),
                    ], check=False, creationflags=cf)
                    try:
                        rec_raw.unlink()
                    except OSError:
                        pass
                    if rec_mp4.exists():
                        log(f"Saved local recording: {rec_mp4.name} ({rec_mp4.stat().st_size / (1024*1024):.2f} MB)")
            self.q.put(("stopped", None))

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "probe" and not self.streaming:
                    self._refresh_idle_status()
                elif kind == "live" and self.streaming:
                    fps, mbps, el = payload
                    self.dot_cv.itemconfig(self.dot_id, fill=CYAN)
                    self.lbl_status.configure(text=self.t("goggles_live", fps=fps, mbps=mbps, el=el), fg=CYAN)
                elif kind == "err":
                    self._log(f"ERROR: {payload}")
                    messagebox.showerror("BlakMod PC Stream", str(payload))
                elif kind == "stopped":
                    self.streaming = False
                    self.stop_ev.clear()
                    self.btn_start.configure(text=self.t("btn_start"), bg=ORANGE, fg="#04101c")
                    self._log("Stream stopped — goggles returned to fpvOS.")
                    self._refresh_idle_status()
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _on_close(self):
        self.stop_ev.set()
        self.root.destroy()


def run_smoke_test() -> int:
    ff = find_ffmpeg()
    enc = detect_encoder(ff) if ff else "MISSING"
    # Verify HEVC Annex-B NAL parser on synthetic VPS(32) + SPS(33) + PPS(34) + IDR(19)
    import io
    raw = (
        b"\x00\x00\x00\x01\x40\x01\xaa\xbb"  # VPS (32)
        b"\x00\x00\x00\x01\x42\x01\xcc\xdd"  # SPS (33)
        b"\x00\x00\x00\x01\x44\x01\xee\xff"  # PPS (34)
        b"\x00\x00\x00\x01\x26\x01\x80\x11\x22"  # IDR_W_RADL (19), first_slice=1
    )
    aus = list(iter_hevc_access_units(io.BytesIO(raw)))
    ok_parse = [a[1] for a in aus] == [32, 33, 34, 19] and aus[3][2] is True
    print(json.dumps({
        "app": "BlakMod_PC_Stream",
        "version": APP_VERSION,
        "ffmpeg_found": bool(ff),
        "detected_encoder": enc,
        "hevc_parser_ok": ok_parse,
    }, indent=2))
    return 0 if (ff and ok_parse) else 1


def main():
    if "--smoke-test" in sys.argv:
        sys.exit(run_smoke_test())
    root = tk.Tk()
    BlakModPCStreamApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
