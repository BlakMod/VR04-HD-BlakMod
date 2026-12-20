#!/usr/bin/env python3
"""
BlakMod VR04 HD — Low-Latency PC Screen -> Goggles Streamer (1080p @ 60 fps HEVC)
Captures Windows desktop/games via DirectX Desktop Duplication (ddagrab) +
hardware HEVC encoder (AMD AMF / NVIDIA NVENC / Intel QSV / fallback libx265)
and streams directly to the VR04 HD Wave5 hardware decoder over USB (192.168.3.1:8089).
"""
import argparse
import socket
import struct
import subprocess
import sys
import time
import imageio_ffmpeg


def detect_encoder(ffmpeg_exe):
    """Pick fastest available hardware HEVC encoder on this PC."""
    r = subprocess.run([ffmpeg_exe, "-hide_banner", "-encoders"], capture_output=True, text=True)
    enc_text = r.stdout
    # Check GPU vendor via PowerShell WMI
    try:
        g = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController).Name -join ' '"],
            capture_output=True, text=True, timeout=4
        ).stdout.lower()
    except Exception:
        g = ""

    if ("radeon" in g or "amd" in g) and "hevc_amf" in enc_text:
        return "hevc_amf"
    if ("nvidia" in g or "geforce" in g or "rtx" in g or "gtx" in g) and "hevc_nvenc" in enc_text:
        return "hevc_nvenc"
    if "intel" in g and "hevc_qsv" in enc_text:
        return "hevc_qsv"
    return "libx265"


def build_ffmpeg_cmd(ffmpeg_exe, encoder, fps, bitrate_mbps, capture_mode):
    cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "warning"]
    if capture_mode == "ddagrab":
        cmd += [
            "-filter_complex",
            f"ddagrab=framerate={fps}:video_size=1920x1080,hwdownload,format=bgra,format=nv12",
        ]
    else:
        cmd += [
            "-f", "gdigrab", "-framerate", str(fps), "-i", "desktop",
            "-vf", "scale=1920:1080,format=nv12",
        ]

    br = f"{bitrate_mbps}M"
    if encoder == "hevc_amf":
        cmd += [
            "-c:v", "hevc_amf",
            "-usage", "lowlatency",
            "-quality", "balanced",
            "-rc", "cqp",
            "-qp_i", "18",
            "-qp_p", "20",
            "-g", str(fps),
            "-header_insertion_mode", "idr",
        ]
    elif encoder == "hevc_nvenc":
        cmd += [
            "-c:v", "hevc_nvenc",
            "-preset", "p1", "-tune", "ull",
            "-rc", "cbr", "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-g", str(fps), "-bf", "0", "-repeat_headers", "1",
        ]
    elif encoder == "hevc_qsv":
        cmd += [
            "-c:v", "hevc_qsv",
            "-preset", "veryfast", "-low_power", "1",
            "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-g", str(fps), "-bf", "0",
        ]
    else:
        cmd += [
            "-c:v", "libx265",
            "-preset", "ultrafast", "-tune", "zerolatency",
            "-b:v", br, "-maxrate", br, "-bufsize", "2M",
            "-x265-params", f"bframes=0:repeat-headers=1:keyint={fps}",
        ]

    cmd += ["-an", "-f", "hevc", "-"]
    return cmd


def iter_hevc_access_units(pipe):
    """
    Parse raw HEVC Annex-B bitstream from ffmpeg stdout into NAL packets expected
    by kestrel-gnd's Wave5 V4L2 decoder:
      - VPS (32), SPS (33), PPS (34) are yielded individually with their exact nal_type.
      - VCL slices belonging to one picture are grouped into one Access Unit with
        the slice nal_type and is_keyframe=(16 <= nal_type <= 21).
    """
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

        # Flush pending VCL picture before parameter sets, AUD, SEI, or a new picture's first slice
        if au_has_vcl and ((not is_vcl) or first_slice):
            out_list.append((bytes(au), au_nal, au_key))
            au.clear()
            au_nal = 0
            au_key = False
            au_has_vcl = False

        if nal_type in (32, 33, 34):
            # Send VPS / SPS / PPS individually so Wave5 V4L2 decoder captures parameter sets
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
            nal_body = bytes(buf[pos + sclen:nxt])
            for item in handle_nal(nal_body):
                yield item
            pos, sclen = nxt, nxt_len

    if au_has_vcl and au:
        yield (bytes(au), au_nal, au_key)


def main():
    ap = argparse.ArgumentParser(description="Stream PC screen to BetaFPV VR04 HD (BlakMod)")
    ap.add_argument("--host", default="192.168.3.1", help="Goggles IP (default: 192.168.3.1)")
    ap.add_argument("--port", type=int, default=8089, help="PC Stream TCP port (default: 8089)")
    ap.add_argument("--fps", type=int, default=60, help="Target framerate (default: 60)")
    ap.add_argument("--bitrate", type=int, default=12, help="Bitrate in Mbps (default: 12)")
    ap.add_argument("--capture", choices=["ddagrab", "gdigrab"], default="ddagrab",
                    help="Capture backend (default: ddagrab)")
    ap.add_argument("--encoder", default="auto", help="HEVC encoder (auto/hevc_amf/hevc_nvenc/hevc_qsv/libx265)")
    ap.add_argument("--record", default="", help="Optional MP4 path to save the exact HEVC stream sent to goggles")
    ap.add_argument("--duration", type=float, default=0.0, help="Optional auto-stop duration in seconds (0 = manual)")
    args = ap.parse_args()

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    enc = detect_encoder(ffmpeg_exe) if args.encoder == "auto" else args.encoder
    print(f"[BlakMod PC->VR04] Encoder: {enc} | Capture: {args.capture} | 1920x1080@{args.fps}fps {args.bitrate}Mbps")
    print(f"[BlakMod PC->VR04] Connecting to {args.host}:{args.port}...")

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    try:
        sock.connect((args.host, args.port))
    except Exception as e:
        print(f"ERROR: Could not connect to VR04 HD at {args.host}:{args.port}: {e}")
        print("Make sure goggles are connected via USB and in HD (fpvOS) mode.")
        sys.exit(1)
    sock.settimeout(None)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)
    print("[BlakMod PC->VR04] Connected! Streaming PC screen to goggles... Press Ctrl+C to stop.")

    cmd = build_ffmpeg_cmd(ffmpeg_exe, enc, args.fps, args.bitrate, args.capture)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    rec_raw_path = (args.record + ".hevc") if args.record else ""
    rec_f = open(rec_raw_path, "wb") if rec_raw_path else None

    frames = 0
    total_bytes = 0
    t0 = time.monotonic()
    t_last = t0
    try:
        for au, nal, key in iter_hevc_access_units(proc.stdout):
            hdr = struct.pack("<IBB", len(au), nal, 1 if key else 0)
            sock.sendall(hdr)
            sock.sendall(au)
            if rec_f:
                rec_f.write(au)
            frames += 1
            total_bytes += len(au)
            now = time.monotonic()
            if now - t_last >= 2.0:
                dt = now - t0
                mbps = (total_bytes * 8.0) / (dt * 1e6)
                fps_now = frames / dt
                print(f"  LIVE: {fps_now:5.1f} fps | {mbps:5.2f} Mbps | frames={frames}", flush=True)
                t_last = now
            if args.duration > 0 and (now - t0) >= args.duration:
                print(f"[BlakMod PC->VR04] Reached target duration ({args.duration:.1f}s) — stopping cleanly.")
                break
    except KeyboardInterrupt:
        print("\n[BlakMod PC->VR04] Stopping...")
    except (BrokenPipeError, ConnectionResetError):
        print("\n[BlakMod PC->VR04] Goggles closed connection.")
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            proc.kill()
        sock.close()
        if rec_f:
            rec_f.close()
            import os
            if os.path.exists(rec_raw_path) and os.path.getsize(rec_raw_path) > 0:
                mux = [
                    ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                    "-fflags", "+genpts", "-r", str(args.fps), "-f", "hevc", "-i", rec_raw_path,
                    "-c:v", "copy", "-tag:v", "hvc1", "-movflags", "+faststart", args.record,
                ]
                subprocess.run(mux, check=False)
                try:
                    os.remove(rec_raw_path)
                except OSError:
                    pass
                if os.path.exists(args.record):
                    print(f"[BlakMod PC->VR04] Saved MP4: {args.record} ({os.path.getsize(args.record)} bytes)")
        print("[BlakMod PC->VR04] Done — goggles returned to fpvOS.")


if __name__ == "__main__":
    main()
