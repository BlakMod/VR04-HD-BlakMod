#!/usr/bin/env python3
"""
BlakMod VR04 HD — Live USB Screen Viewer & 1080p MP4 Recorder (No Python Required)
Connects to 192.168.3.1:8088 (served by both kestrel-gnd and aa-vr04),
displays a live resizable 16:9 window (OBS Window Capture friendly), seamlessly follows
HD <-> Analog mode switches, and records 1080p MP4 / PNG snapshots with 1 click.
"""
import datetime
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

import numpy as np
from PIL import Image, ImageTk

APP_VERSION = "v1.0.0-beta2"
MAGIC = b"BMFR"
HDR_FMT = "<4sHHBBHI"
HDR_SIZE = struct.calcsize(HDR_FMT)

KIND_HD_UI_SPAN = 1
KIND_ANALOG_I420 = 2
KIND_ANALOG_NV12 = 3
KIND_ANALOG_OSD = 4
KIND_OSD_HIDE = 5
KIND_KEEPALIVE = 6

OUT_W, OUT_H = 1920, 1080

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
        "title": f"BlakMod VR04 HD — Live Viewer & Recorder ({APP_VERSION})",
        "wait_title": "Waiting for VR04 HD Goggles on {host}:{port}",
        "wait_sub": (
            "1. Power ON your VR04 HD goggles (fpvOS · BlakMod Edition)\n"
            "2. Connect via USB-C data cable (creates 192.168.3.1 USB network)\n"
            "3. Live feed starts automatically in both HD and Analog modes!"
        ),
        "btn_rec": "● Record MP4",
        "btn_stop_rec": "■ Stop REC",
        "btn_snap": "Snapshot PNG",
        "btn_obs": "OBS Clean (F11)",
        "btn_folder": "Recordings",
        "status_wait": "Waiting for {host}:{port}...",
        "status_conn": "LIVE  •  {mode}  •  {fps:.1f} fps",
        "status_switch": "Switching HD ↔ Analog...",
        "rec_started": "Recording 1080p MP4: {name}",
        "rec_saved": "Saved MP4 ({dur:.1f}s, {mb:.1f} MB): {name}",
        "snap_saved": "Saved snapshot: {name}",
        "obs_hint": "Press ESC or F11 to show controls again",
        "err_no_frame": "Wait for the goggles feed to appear before recording or taking a snapshot.",
        "err_ffmpeg": "Bundled ffmpeg executable not found!",
    },
    "PL": {
        "title": f"BlakMod VR04 HD — Podgląd na żywo i Nagrywanie ({APP_VERSION})",
        "wait_title": "Czekam na gogle VR04 HD pod {host}:{port}",
        "wait_sub": (
            "1. Włącz gogle VR04 HD (fpvOS · BlakMod Edition)\n"
            "2. Podłącz kabel USB-C z transmisją danych (tworzy sieć 192.168.3.1)\n"
            "3. Podgląd uruchomi się automatycznie zarówno w trybie HD, jak i Analog!"
        ),
        "btn_rec": "● Nagraj MP4",
        "btn_stop_rec": "■ Stop REC",
        "btn_snap": "Zrzut PNG",
        "btn_obs": "Tryb OBS (F11)",
        "btn_folder": "Nagrania",
        "status_wait": "Czekam na {host}:{port}...",
        "status_conn": "NA ŻYWO  •  {mode}  •  {fps:.1f} fps",
        "status_switch": "Przełączanie HD ↔ Analog...",
        "rec_started": "Nagrywanie 1080p MP4: {name}",
        "rec_saved": "Zapisano MP4 ({dur:.1f}s, {mb:.1f} MB): {name}",
        "snap_saved": "Zapisano zrzut: {name}",
        "obs_hint": "Naciśnij ESC lub F11, aby przywrócić pasek narzędzi",
        "err_no_frame": "Poczekaj na obraz z gogli przed nagraniem lub zrobieniem zrzutu.",
        "err_ffmpeg": "Nie znaleziono wbudowanego pliku ffmpeg.exe!",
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


def recv_exact(sock: socket.socket, n: int) -> bytes | None:
    buf = bytearray(n)
    mv = memoryview(buf)
    got = 0
    while got < n:
        chunk = sock.recv(n - got)
        if not chunk:
            return None
        mv[got : got + len(chunk)] = chunk
        got += len(chunk)
    return bytes(buf)


def apply_spans_bgra(canvas: np.ndarray, payload: bytes, keyframe: bool) -> np.ndarray:
    if keyframe:
        canvas.fill(0)
    flat = canvas.view(np.uint32).ravel()
    total_px = flat.size
    mv = memoryview(payload)
    pos = 0
    plen = len(payload)
    cursor = 0
    while pos + 8 <= plen:
        skip_px, copy_px = struct.unpack_from("<II", mv, pos)
        pos += 8
        cursor += skip_px
        nbytes = copy_px * 4
        if pos + nbytes > plen or cursor + copy_px > total_px:
            break
        if copy_px > 0:
            flat[cursor : cursor + copy_px] = np.frombuffer(mv[pos : pos + nbytes], dtype=np.uint32)
            cursor += copy_px
            pos += nbytes
    return canvas


def scale_nearest(img: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    h, w = img.shape[:2]
    if w == out_w and h == out_h:
        return img
    if out_w == w * 2 and out_h == h * 2:
        return np.repeat(np.repeat(img, 2, axis=0), 2, axis=1)
    if out_w == w * 4 and out_h == h * 4:
        return np.repeat(np.repeat(img, 4, axis=0), 4, axis=1)
    yi = (np.arange(out_h) * h // out_h).astype(np.intp)
    xi = (np.arange(out_w) * w // out_w).astype(np.intp)
    return img[yi][:, xi]


def yuv420_to_rgb(payload: bytes, w: int, h: int, is_nv12: bool) -> np.ndarray:
    y_sz = w * h
    cw, ch = w // 2, h // 2
    y = np.frombuffer(payload, dtype=np.uint8, count=y_sz, offset=0).reshape(h, w).astype(np.int16)
    if is_nv12:
        uv = np.frombuffer(payload, dtype=np.uint8, count=cw * ch * 2, offset=y_sz).reshape(ch, cw, 2)
        u, v = uv[:, :, 0], uv[:, :, 1]
    else:
        u = np.frombuffer(payload, dtype=np.uint8, count=cw * ch, offset=y_sz).reshape(ch, cw)
        v = np.frombuffer(payload, dtype=np.uint8, count=cw * ch, offset=y_sz + cw * ch).reshape(ch, cw)
    u = np.repeat(np.repeat(u, 2, axis=0), 2, axis=1).astype(np.int16) - 128
    v = np.repeat(np.repeat(v, 2, axis=0), 2, axis=1).astype(np.int16) - 128
    r = y + ((359 * v) >> 8)
    g = y - ((88 * u + 183 * v) >> 8)
    b = y + ((454 * u) >> 8)
    rgb = np.empty((h, w, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.clip(r, 0, 255)
    rgb[:, :, 1] = np.clip(g, 0, 255)
    rgb[:, :, 2] = np.clip(b, 0, 255)
    return rgb


def composite_analog(vid_rgb: np.ndarray | None, osd_bgra: np.ndarray | None, osd_vis: bool) -> np.ndarray:
    if vid_rgb is None:
        base = np.zeros((OUT_H, OUT_W, 3), dtype=np.uint8)
    else:
        base = scale_nearest(vid_rgb, OUT_W, OUT_H)
        if not base.flags["WRITEABLE"]:
            base = base.copy()
    if osd_vis and osd_bgra is not None:
        osd = scale_nearest(osd_bgra, OUT_W, OUT_H)
        a = osd[:, :, 3]
        mask = a > 0
        if np.any(mask):
            inv_a = (255 - a[mask]).astype(np.uint16)[:, None]
            bg = base[mask].astype(np.uint16)
            fg_rgb = osd[mask][:, [2, 1, 0]].astype(np.uint16)
            base[mask] = np.clip(fg_rgb + ((bg * inv_a + 127) // 255), 0, 255).astype(np.uint8)
    return base


class ViewerState:
    def __init__(self, host: str = "192.168.3.1", port: int = 8088):
        self.host = host
        self.port = port
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.frame_rgb: np.ndarray | None = None
        self.frame_seq = 0
        self.connected = False
        self.switching = False
        self.mode_label = ""
        self.rx_count = 0
        self.rx_fps = 0.0
        self.hd_canvas: np.ndarray | None = None
        self.osd_canvas: np.ndarray | None = None
        self.osd_vis = False
        self.analog_vid_rgb: np.ndarray | None = None

    def run_receiver(self):
        fps_t0 = time.monotonic()
        fps_n = 0
        while not self.stop.is_set():
            sock = None
            try:
                sock = socket.create_connection((self.host, self.port), timeout=2.5)
                sock.settimeout(5.0)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with self.lock:
                    self.connected = True
                    self.switching = False
                while not self.stop.is_set():
                    raw_hdr = recv_exact(sock, HDR_SIZE)
                    if raw_hdr is None:
                        break
                    magic, w, h, kind, flags, _res, plen = struct.unpack(HDR_FMT, raw_hdr)
                    if magic != MAGIC or plen > 32 * 1024 * 1024:
                        break
                    payload = recv_exact(sock, plen) if plen > 0 else b""
                    if payload is None:
                        break
                    if kind == KIND_KEEPALIVE:
                        continue

                    new_rgb = None
                    new_mode = None
                    if kind == KIND_HD_UI_SPAN:
                        if self.hd_canvas is None or self.hd_canvas.shape[0] != h or self.hd_canvas.shape[1] != w:
                            self.hd_canvas = np.zeros((h, w, 4), dtype=np.uint8)
                        apply_spans_bgra(self.hd_canvas, payload, bool(flags & 1))
                        rgb = self.hd_canvas[:, :, [2, 1, 0]]
                        new_rgb = scale_nearest(rgb, OUT_W, OUT_H) if (w != OUT_W or h != OUT_H) else np.ascontiguousarray(rgb)
                        new_mode = f"HD fpvOS ({w}x{h})"
                    elif kind in (KIND_ANALOG_I420, KIND_ANALOG_NV12):
                        self.analog_vid_rgb = yuv420_to_rgb(payload, w, h, kind == KIND_ANALOG_NV12)
                        new_rgb = composite_analog(self.analog_vid_rgb, self.osd_canvas, self.osd_vis)
                        new_mode = f"ANALOG 5.8G ({w}x{h})"
                    elif kind == KIND_ANALOG_OSD:
                        if self.osd_canvas is None or self.osd_canvas.shape[0] != h or self.osd_canvas.shape[1] != w:
                            self.osd_canvas = np.zeros((h, w, 4), dtype=np.uint8)
                        apply_spans_bgra(self.osd_canvas, payload, bool(flags & 1))
                        self.osd_vis = True
                        new_rgb = composite_analog(self.analog_vid_rgb, self.osd_canvas, True)
                        new_mode = f"ANALOG 5.8G + OSD"
                    elif kind == KIND_OSD_HIDE:
                        self.osd_vis = False
                        new_rgb = composite_analog(self.analog_vid_rgb, None, False)

                    if new_rgb is not None:
                        fps_n += 1
                        now = time.monotonic()
                        dt = now - fps_t0
                        if dt >= 1.0:
                            cur_fps = fps_n / dt
                            fps_t0 = now
                            fps_n = 0
                        else:
                            cur_fps = None
                        with self.lock:
                            self.frame_rgb = new_rgb
                            self.frame_seq += 1
                            self.rx_count += 1
                            if new_mode:
                                self.mode_label = new_mode
                            if cur_fps is not None:
                                self.rx_fps = cur_fps
            except (OSError, TimeoutError):
                with self.lock:
                    if self.frame_rgb is not None:
                        self.switching = True
                    self.connected = False
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
            if not self.stop.is_set():
                time.sleep(0.35)


class BlakModViewerApp:
    def __init__(self, root: tk.Tk, host: str = "192.168.3.1", port: int = 8088):
        self.root = root
        self.lang = "EN"
        self.obs_mode = False
        self.state = ViewerState(host=host, port=port)
        self.last_drawn_seq = -1
        self.photo: ImageTk.PhotoImage | None = None
        self.canvas_img_id = None
        self.rec_dir = app_dir() / "recordings"
        self.rec_dir.mkdir(parents=True, exist_ok=True)

        self.recording = False
        self.rec_stop = threading.Event()
        self.rec_thread: threading.Thread | None = None
        self.rec_start_t = 0.0
        self.rec_path: Path | None = None
        self.notice_text = ""
        self.notice_until = 0.0

        self.root.geometry("1120x690")
        self.root.minsize(640, 420)
        self.root.configure(bg=BG)
        ico = resource_path("bundled/blakmod.ico")
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        self._build_ui()
        self._apply_lang()
        self.root.bind("<F11>", lambda e: self._toggle_obs_mode())
        self.root.bind("<Escape>", lambda e: self._exit_obs_mode())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        threading.Thread(target=self.state.run_receiver, daemon=True).start()
        self._tick()

    def t(self, key: str, **kw) -> str:
        s = TEXTS[self.lang][key]
        return s.format(**kw) if kw else s

    def _build_ui(self):
        self.top_stripe = tk.Frame(self.root, bg=CYAN, height=3)
        self.top_stripe.pack(fill="x")

        self.toolbar = tk.Frame(self.root, bg=CARD, padx=14, pady=8)
        self.toolbar.pack(fill="x")

        # Brand
        brand = tk.Frame(self.toolbar, bg=CARD)
        brand.pack(side="left")
        tk.Label(brand, text="BLAK", font=("Segoe UI", 13, "bold"), fg=TEXT, bg=CARD).pack(side="left")
        tk.Label(brand, text="MOD", font=("Segoe UI", 13, "bold"), fg=ORANGE, bg=CARD).pack(side="left")
        tk.Label(brand, text="  VIEWER", font=("Segoe UI", 10, "bold"), fg=CYAN, bg=CARD).pack(side="left", pady=(2, 0))

        # Host entry
        host_box = tk.Frame(self.toolbar, bg=CARD)
        host_box.pack(side="left", padx=(18, 8))
        self.host_var = tk.StringVar(value=f"{self.state.host}:{self.state.port}")
        self.ent_host = tk.Entry(
            host_box, textvariable=self.host_var, width=18, font=("Consolas", 9),
            bg="#080d18", fg=TEXT, insertbackground=CYAN, relief="flat", highlightbackground=BORDER, highlightthickness=1
        )
        self.ent_host.pack(side="left", ipady=3)
        self.ent_host.bind("<Return>", lambda e: self._apply_host())

        # Action buttons
        self.btn_rec = tk.Button(
            self.toolbar, text="", font=("Segoe UI", 9, "bold"), bg=RED, fg=TEXT,
            activebackground="#dc2626", activeforeground=TEXT, relief="flat", padx=12, pady=4,
            cursor="hand2", command=self._toggle_record
        )
        self.btn_rec.pack(side="left", padx=4)

        self.btn_snap = tk.Button(
            self.toolbar, text="", font=("Segoe UI", 9, "bold"), bg="#1e293b", fg=TEXT,
            activebackground="#334155", activeforeground=CYAN, relief="flat", padx=10, pady=4,
            cursor="hand2", command=self._take_snapshot
        )
        self.btn_snap.pack(side="left", padx=4)

        self.btn_obs = tk.Button(
            self.toolbar, text="", font=("Segoe UI", 9, "bold"), bg="#1e293b", fg=CYAN,
            activebackground="#334155", activeforeground=TEXT, relief="flat", padx=10, pady=4,
            cursor="hand2", command=self._toggle_obs_mode
        )
        self.btn_obs.pack(side="left", padx=4)

        self.btn_folder = tk.Button(
            self.toolbar, text="", font=("Segoe UI", 9), bg="#1e293b", fg=MUTED,
            activebackground="#334155", activeforeground=TEXT, relief="flat", padx=10, pady=4,
            cursor="hand2", command=self._open_folder
        )
        self.btn_folder.pack(side="left", padx=4)

        # Lang toggle
        self.btn_pl = tk.Button(
            self.toolbar, text="PL", width=3, font=("Segoe UI", 8, "bold"), relief="flat",
            cursor="hand2", command=lambda: self._set_lang("PL")
        )
        self.btn_pl.pack(side="right", padx=2)
        self.btn_en = tk.Button(
            self.toolbar, text="EN", width=3, font=("Segoe UI", 8, "bold"), relief="flat",
            cursor="hand2", command=lambda: self._set_lang("EN")
        )
        self.btn_en.pack(side="right", padx=2)

        # Video canvas
        self.canvas = tk.Canvas(self.root, bg="#000000", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # Status bar
        self.statusbar = tk.Frame(self.root, bg=CARD, padx=14, pady=5)
        self.statusbar.pack(fill="x")
        self.dot_cv = tk.Canvas(self.statusbar, width=12, height=12, bg=CARD, highlightthickness=0)
        self.dot_cv.pack(side="left", padx=(0, 8))
        self.dot_id = self.dot_cv.create_oval(2, 2, 10, 10, fill=ORANGE, outline="")
        self.lbl_status = tk.Label(self.statusbar, text="", font=("Segoe UI", 9, "bold"), fg=ORANGE, bg=CARD)
        self.lbl_status.pack(side="left")
        self.lbl_notice = tk.Label(self.statusbar, text="", font=("Segoe UI", 9), fg=CYAN, bg=CARD)
        self.lbl_notice.pack(side="right")

    def _set_lang(self, lang: str):
        self.lang = lang
        self._apply_lang()

    def _apply_lang(self):
        self.root.title(self.t("title"))
        self.btn_rec.configure(text=self.t("btn_stop_rec") if self.recording else self.t("btn_rec"))
        self.btn_snap.configure(text=self.t("btn_snap"))
        self.btn_obs.configure(text=self.t("btn_obs"))
        self.btn_folder.configure(text=self.t("btn_folder"))
        self.btn_en.configure(bg=CYAN if self.lang == "EN" else "#1e293b", fg="#04101c" if self.lang == "EN" else MUTED)
        self.btn_pl.configure(bg=CYAN if self.lang == "PL" else "#1e293b", fg="#04101c" if self.lang == "PL" else MUTED)

    def _apply_host(self):
        raw = self.host_var.get().strip()
        if ":" in raw:
            h, p = raw.rsplit(":", 1)
            try:
                self.state.host = h.strip()
                self.state.port = int(p.strip())
            except ValueError:
                pass
        elif raw:
            self.state.host = raw

    def _set_notice(self, msg: str, sec: float = 5.0):
        self.notice_text = msg
        self.notice_until = time.monotonic() + sec

    def _toggle_obs_mode(self):
        self.obs_mode = not self.obs_mode
        if self.obs_mode:
            self.top_stripe.pack_forget()
            self.toolbar.pack_forget()
            self.statusbar.pack_forget()
            self.root.title("BlakMod VR04 HD — Live Feed (OBS)")
        else:
            self._exit_obs_mode()

    def _exit_obs_mode(self):
        if not self.obs_mode:
            return
        self.obs_mode = False
        self.canvas.pack_forget()
        self.top_stripe.pack(fill="x")
        self.toolbar.pack(fill="x")
        self.canvas.pack(fill="both", expand=True)
        self.statusbar.pack(fill="x")
        self.root.title(self.t("title"))

    def _open_folder(self):
        try:
            os.startfile(str(self.rec_dir))
        except Exception:
            pass

    def _take_snapshot(self):
        with self.state.lock:
            frm = None if self.state.frame_rgb is None else self.state.frame_rgb.copy()
        if frm is None:
            messagebox.showinfo("BlakMod Viewer", self.t("err_no_frame"))
            return
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out = self.rec_dir / f"BlakMod_VR04_{ts}.png"
        Image.fromarray(frm).save(out)
        self._set_notice(self.t("snap_saved", name=out.name))

    def _toggle_record(self):
        if self.recording:
            self.rec_stop.set()
            return
        with self.state.lock:
            has_frame = self.state.frame_rgb is not None
        if not has_frame:
            messagebox.showinfo("BlakMod Viewer", self.t("err_no_frame"))
            return
        ffmpeg_exe = find_ffmpeg()
        if not ffmpeg_exe:
            messagebox.showerror("Error", self.t("err_ffmpeg"))
            return
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.rec_path = self.rec_dir / f"BlakMod_VR04_{ts}.mp4"
        self.recording = True
        self.rec_stop.clear()
        self.rec_start_t = time.monotonic()
        self.btn_rec.configure(text=self.t("btn_stop_rec"), bg="#991b1b")
        self._set_notice(self.t("rec_started", name=self.rec_path.name), sec=10.0)
        self.rec_thread = threading.Thread(target=self._record_worker, args=(ffmpeg_exe, self.rec_path), daemon=True)
        self.rec_thread.start()

    def _record_worker(self, ffmpeg_exe: str, out_path: Path):
        fps = 30
        cmd = [
            ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(fps),
            "-i", "pipe:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out_path),
        ]
        cf = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, creationflags=cf)
        t0 = time.monotonic()
        dt = 1.0 / fps
        written = 0
        try:
            while not self.rec_stop.is_set() and not self.state.stop.is_set():
                now = time.monotonic()
                target = t0 + written * dt
                if now < target:
                    time.sleep(min(0.01, target - now))
                    continue
                with self.state.lock:
                    frm = self.state.frame_rgb
                    raw = frm.tobytes() if frm is not None else bytes(OUT_W * OUT_H * 3)
                proc.stdin.write(raw)
                written += 1
        except Exception:
            pass
        finally:
            try:
                if proc.stdin:
                    proc.stdin.close()
                proc.wait(timeout=15)
            except Exception:
                proc.kill()
            dur = written / fps
            mb = out_path.stat().st_size / (1024 * 1024) if out_path.exists() else 0.0
            self.root.after(0, lambda: self._on_record_done(out_path.name, dur, mb))

    def _on_record_done(self, name: str, dur: float, mb: float):
        self.recording = False
        self.btn_rec.configure(text=self.t("btn_rec"), bg=RED)
        self._set_notice(self.t("rec_saved", dur=dur, mb=mb, name=name), sec=8.0)

    def _draw_waiting(self, cw: int, ch: int):
        self.canvas.delete("all")
        self.canvas_img_id = None
        cx, cy = cw // 2, ch // 2
        self.canvas.create_text(cx, cy - 58, text="fpvOS  |  BLAKMOD", fill=CYAN, font=("Segoe UI", 22, "bold"))
        self.canvas.create_text(
            cx, cy - 18,
            text=self.t("wait_title", host=self.state.host, port=self.state.port),
            fill=TEXT, font=("Segoe UI", 13, "bold"),
        )
        self.canvas.create_text(
            cx, cy + 44,
            text=self.t("wait_sub"),
            fill=MUTED, font=("Segoe UI", 10), justify="center",
        )

    def _tick(self):
        if self.state.stop.is_set():
            return
        with self.state.lock:
            frm = self.state.frame_rgb
            seq = self.state.frame_seq
            conn = self.state.connected
            sw = self.state.switching
            mode = self.state.mode_label
            fps = self.state.rx_fps

        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())

        if frm is None:
            if self.last_drawn_seq != -2:
                self._draw_waiting(cw, ch)
                self.last_drawn_seq = -2
        elif seq != self.last_drawn_seq or self.canvas_img_id is None:
            # Fit 16:9 inside canvas preserving aspect ratio
            scale = min(cw / OUT_W, ch / OUT_H)
            dw = max(2, int(OUT_W * scale))
            dh = max(2, int(OUT_H * scale))
            img = Image.fromarray(frm).resize((dw, dh), Image.Resampling.BILINEAR)
            self.photo = ImageTk.PhotoImage(img)
            if self.canvas_img_id is None:
                self.canvas.delete("all")
                self.canvas_img_id = self.canvas.create_image(cw // 2, ch // 2, image=self.photo, anchor="center")
            else:
                self.canvas.coords(self.canvas_img_id, cw // 2, ch // 2)
                self.canvas.itemconfig(self.canvas_img_id, image=self.photo)
            self.last_drawn_seq = seq

        if not self.obs_mode:
            if self.recording:
                el = time.monotonic() - self.rec_start_t
                self.dot_cv.itemconfig(self.dot_id, fill=RED)
                self.lbl_status.configure(text=f"● REC {el:05.1f}s  •  {mode}  •  {fps:.1f} fps", fg=RED)
            elif conn:
                self.dot_cv.itemconfig(self.dot_id, fill=GREEN)
                self.lbl_status.configure(text=self.t("status_conn", mode=mode or "VR04 HD", fps=fps), fg=GREEN)
            elif sw:
                self.dot_cv.itemconfig(self.dot_id, fill=CYAN)
                self.lbl_status.configure(text=self.t("status_switch"), fg=CYAN)
            else:
                self.dot_cv.itemconfig(self.dot_id, fill=ORANGE)
                self.lbl_status.configure(text=self.t("status_wait", host=self.state.host, port=self.state.port), fg=ORANGE)

            if self.notice_text and time.monotonic() < self.notice_until:
                self.lbl_notice.configure(text=self.notice_text)
            else:
                self.lbl_notice.configure(text="F11: OBS Clean Mode" if conn else "github.com/BlakMod")

        self.root.after(25, self._tick)

    def _on_close(self):
        self.rec_stop.set()
        self.state.stop.set()
        if self.rec_thread and self.rec_thread.is_alive():
            self.rec_thread.join(timeout=3.0)
        self.root.destroy()


def run_smoke_test() -> int:
    # Verify BMFR decoder (HD span + Analog I420 + OSD) & ffmpeg presence
    hd = np.zeros((16, 16, 4), dtype=np.uint8)
    px = struct.pack("<II", 0, 4) + (b"\x10\x20\x30\xff" * 4)
    apply_spans_bgra(hd, px, True)
    ok_hd = bool(hd[0, 0, 2] == 0x30 and hd[0, 0, 0] == 0x10)

    w, h = 16, 16
    y_plane = bytes([180] * (w * h))
    u_plane = bytes([128] * ((w // 2) * (h // 2)))
    v_plane = bytes([128] * ((w // 2) * (h // 2)))
    rgb = yuv420_to_rgb(y_plane + u_plane + v_plane, w, h, is_nv12=False)
    ok_yuv = bool(rgb.shape == (16, 16, 3) and abs(int(rgb[0, 0, 0]) - 180) <= 2)

    ff = find_ffmpeg()
    print(json.dumps({
        "app": "BlakMod_Viewer",
        "version": APP_VERSION,
        "ffmpeg_found": bool(ff),
        "ffmpeg_path": ff or "MISSING",
        "hd_span_decode_ok": ok_hd,
        "yuv420_decode_ok": ok_yuv,
    }, indent=2))
    return 0 if (ok_hd and ok_yuv and ff) else 1


def main():
    if "--smoke-test" in sys.argv:
        sys.exit(run_smoke_test())
    host, port = "192.168.3.1", 8088
    if "--host" in sys.argv:
        idx = sys.argv.index("--host")
        if idx + 1 < len(sys.argv):
            host = sys.argv[idx + 1]
    if "--port" in sys.argv:
        idx = sys.argv.index("--port")
        if idx + 1 < len(sys.argv):
            port = int(sys.argv[idx + 1])
    root = tk.Tk()
    BlakModViewerApp(root, host=host, port=port)
    root.mainloop()


if __name__ == "__main__":
    main()
