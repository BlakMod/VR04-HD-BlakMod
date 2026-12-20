#!/usr/bin/env python3
"""
BlakMod VR04 HD — Continuous 1080p MP4 USB Screen Recorder.
Connects to 192.168.3.1:8088 (served by both kestrel-gnd and aa-vr04),
seamlessly follows HD <-> Analog switches into ONE continuous 1920x1080 MP4 file.
"""
import argparse
import datetime
import msvcrt
import os
import socket
import struct
import subprocess
import sys
import threading
import time

import imageio_ffmpeg
import numpy as np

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
    """Apply [u32 skip_px][u32 copy_px][copy_px * 4B BGRA] spans to flat uint32 view."""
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


def scale_nearest_rgb(img: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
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


def scale_nearest_rgba(img: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    return scale_nearest_rgb(img, out_w, out_h)


def yuv420_to_rgb(payload: bytes, w: int, h: int, is_nv12: bool) -> np.ndarray:
    """Fast vectorized BT.601 full-range YUV420 (I420 or NV12) -> RGB24 uint8."""
    y_sz = w * h
    cw, ch = w // 2, h // 2
    y = np.frombuffer(payload, dtype=np.uint8, count=y_sz, offset=0).reshape(h, w).astype(np.int16)
    if is_nv12:
        uv = np.frombuffer(payload, dtype=np.uint8, count=cw * ch * 2, offset=y_sz).reshape(ch, cw, 2)
        u = uv[:, :, 0]
        v = uv[:, :, 1]
    else:
        u = np.frombuffer(payload, dtype=np.uint8, count=cw * ch, offset=y_sz).reshape(ch, cw)
        v = np.frombuffer(payload, dtype=np.uint8, count=cw * ch, offset=y_sz + cw * ch).reshape(ch, cw)
    u = np.repeat(np.repeat(u, 2, axis=0), 2, axis=1).astype(np.int16) - 128
    v = np.repeat(np.repeat(v, 2, axis=0), 2, axis=1).astype(np.int16) - 128

    # BT.601 full-range integer approximation (matches AnalogAscention drmout.c)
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
        base = scale_nearest_rgb(vid_rgb, OUT_W, OUT_H)
        if not base.flags["WRITEABLE"]:
            base = base.copy()
    if osd_vis and osd_bgra is not None:
        osd = scale_nearest_rgba(osd_bgra, OUT_W, OUT_H)
        a = osd[:, :, 3]
        mask = a > 0
        if np.any(mask):
            # AnalogAscention OSD uses premultiplied alpha BGRA8888
            inv_a = (255 - a[mask]).astype(np.uint16)[:, None]
            bg = base[mask].astype(np.uint16)
            fg_rgb = osd[mask][:, [2, 1, 0]].astype(np.uint16)
            out = fg_rgb + ((bg * inv_a + 127) // 255)
            base[mask] = np.clip(out, 0, 255).astype(np.uint8)
    return base


class RecorderState:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.frame_rgb = np.zeros((OUT_H, OUT_W, 3), dtype=np.uint8)
        self.have_first_frame = threading.Event()
        self.mode_label = "Łączenie..."
        self.rx_frames = 0
        self.hd_canvas: np.ndarray | None = None
        self.osd_canvas: np.ndarray | None = None
        self.osd_vis = False
        self.analog_vid_rgb: np.ndarray | None = None


def receiver_loop(host: str, port: int, st: RecorderState):
    last_status = ""
    while not st.stop.is_set():
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=3.0)
            sock.settimeout(6.0)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            msg = f"Połączono z {host}:{port}"
            if msg != last_status:
                print(f"[REC] {msg}", flush=True)
                last_status = msg
            while not st.stop.is_set():
                raw_hdr = recv_exact(sock, HDR_SIZE)
                if raw_hdr is None:
                    break
                magic, w, h, kind, flags, _res, plen = struct.unpack(HDR_FMT, raw_hdr)
                if magic != MAGIC:
                    print(f"[REC] Zły nagłówek {magic!r}, ponowne łączenie...", flush=True)
                    break
                payload = b""
                if plen > 0:
                    if plen > 32 * 1024 * 1024:
                        break
                    payload = recv_exact(sock, plen)
                    if payload is None:
                        break

                if kind == KIND_KEEPALIVE:
                    continue

                if kind == KIND_HD_UI_SPAN:
                    if st.hd_canvas is None or st.hd_canvas.shape[0] != h or st.hd_canvas.shape[1] != w:
                        st.hd_canvas = np.zeros((h, w, 4), dtype=np.uint8)
                    apply_spans_bgra(st.hd_canvas, payload, bool(flags & 1))
                    # BGRA -> RGB (opaque wallpaper/UI over black)
                    rgb = st.hd_canvas[:, :, [2, 1, 0]]
                    if w != OUT_W or h != OUT_H:
                        rgb = scale_nearest_rgb(rgb, OUT_W, OUT_H)
                    else:
                        rgb = np.ascontiguousarray(rgb)
                    with st.lock:
                        st.frame_rgb = rgb
                        st.rx_frames += 1
                        if st.mode_label != "HD (fpvOS BlakMod)":
                            st.mode_label = "HD (fpvOS BlakMod)"
                            print(f"[REC] Aktywny tryb: {st.mode_label} ({w}x{h})", flush=True)
                    st.have_first_frame.set()

                elif kind in (KIND_ANALOG_I420, KIND_ANALOG_NV12):
                    st.analog_vid_rgb = yuv420_to_rgb(payload, w, h, kind == KIND_ANALOG_NV12)
                    comp = composite_analog(st.analog_vid_rgb, st.osd_canvas, st.osd_vis)
                    with st.lock:
                        st.frame_rgb = comp
                        st.rx_frames += 1
                        if st.mode_label != "ANALOG 5.8G (aa-vr04)":
                            st.mode_label = "ANALOG 5.8G (aa-vr04)"
                            print(f"[REC] Aktywny tryb: {st.mode_label} ({w}x{h})", flush=True)
                    st.have_first_frame.set()

                elif kind == KIND_ANALOG_OSD:
                    if st.osd_canvas is None or st.osd_canvas.shape[0] != h or st.osd_canvas.shape[1] != w:
                        st.osd_canvas = np.zeros((h, w, 4), dtype=np.uint8)
                    apply_spans_bgra(st.osd_canvas, payload, bool(flags & 1))
                    st.osd_vis = True
                    comp = composite_analog(st.analog_vid_rgb, st.osd_canvas, True)
                    with st.lock:
                        st.frame_rgb = comp
                        st.rx_frames += 1
                        if st.mode_label != "ANALOG 5.8G (aa-vr04)":
                            st.mode_label = "ANALOG 5.8G (aa-vr04)"
                            print(f"[REC] Aktywny tryb: {st.mode_label} (OSD {w}x{h})", flush=True)
                    st.have_first_frame.set()

                elif kind == KIND_OSD_HIDE:
                    st.osd_vis = False
                    comp = composite_analog(st.analog_vid_rgb, None, False)
                    with st.lock:
                        st.frame_rgb = comp
                        st.rx_frames += 1

        except (OSError, TimeoutError):
            if st.have_first_frame.is_set() and last_status != "switch":
                print("[REC] Przełączanie trybu HD <-> Analog (trzymam ciągłość nagrania)...", flush=True)
                last_status = "switch"
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        if not st.stop.is_set():
            time.sleep(0.25)


def main():
    ap = argparse.ArgumentParser(description="BlakMod VR04 HD Continuous USB Screen Recorder")
    ap.add_argument("--host", default="192.168.3.1")
    ap.add_argument("--port", type=int, default=8088)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--duration", type=float, default=0.0, help="Auto-stop after N seconds (0 = until ENTER/Ctrl+C)")
    ap.add_argument("--out", default="", help="Output MP4 path")
    args = ap.parse_args()

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
    os.makedirs(out_dir, exist_ok=True)
    if args.out:
        out_path = args.out
    else:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(out_dir, f"BlakMod_VR04_{ts}.mp4")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    print("============================================================")
    print("  BlakMod VR04 HD — Nagrywanie ekranu 1080p MP4 po USB")
    print("============================================================")
    print(f"Gogle:  {args.host}:{args.port}")
    print(f"Plik:   {out_path}")
    print("Czekam na pierwszą klatkę z gogli...")

    st = RecorderState()
    rx_thr = threading.Thread(target=receiver_loop, args=(args.host, args.port, st), daemon=True)
    rx_thr.start()

    wait_t0 = time.monotonic()
    while not st.have_first_frame.wait(timeout=0.5):
        if args.duration > 0 and (time.monotonic() - wait_t0) > 15.0:
            print("[BŁĄD] Brak odpowiedzi z gogli na 192.168.3.1:8088 po 15 s.")
            st.stop.set()
            sys.exit(1)
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\r", "\n", "q", "Q", "\x03"):
                st.stop.set()
                sys.exit(0)

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel", "warning",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{OUT_W}x{OUT_H}",
        "-r", str(args.fps),
        "-i", "pipe:0",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    print("\n>>> NAGRYWANIE AKTYWNE! Naciśnij [ENTER] lub [Ctrl+C], aby zakończyć i zapisać MP4. <<<\n", flush=True)

    t0 = time.monotonic()
    frame_dt = 1.0 / args.fps
    written = 0
    last_print = t0
    try:
        while not st.stop.is_set():
            now = time.monotonic()
            elapsed = now - t0
            if args.duration > 0 and elapsed >= args.duration:
                break
            if args.duration == 0 and msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n", "q", "Q", "\x03"):
                    break

            target_time = t0 + written * frame_dt
            if now < target_time:
                time.sleep(min(0.01, target_time - now))
                continue

            with st.lock:
                frame_bytes = st.frame_rgb.tobytes()
                mode = st.mode_label
                rx_n = st.rx_frames
            proc.stdin.write(frame_bytes)
            written += 1

            if now - last_print >= 2.0:
                print(f"  [REC] {elapsed:5.1f} s | zapisano {written} kl. ({args.fps} fps) | odebrano {rx_n} zm. | {mode}", flush=True)
                last_print = now
    except KeyboardInterrupt:
        pass
    finally:
        st.stop.set()
        if proc.stdin:
            try:
                proc.stdin.close()
            except OSError:
                pass
        proc.wait(timeout=15)

    dur = written / args.fps
    size_mb = os.path.getsize(out_path) / (1024 * 1024) if os.path.exists(out_path) else 0.0
    print(f"\n[GOTOWE] Zapisano {dur:.1f} s ({written} klatek, {size_mb:.2f} MB):")
    print(f"  {out_path}")


if __name__ == "__main__":
    main()
