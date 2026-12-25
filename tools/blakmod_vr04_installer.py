#!/usr/bin/env python3
"""
BlakMod VR04 HD — Standalone Windows 1-Click Firmware Installer (No Python Required)
Flashes fpvOS · BlakMod Edition safely to Bank 2 of BetaFPV VR04 HD (non-Pro)
using the verified fpvOS USB CDC updater protocol, plus 1-click microSD analog config setup.
"""
import hashlib
import json
import os
import queue
import shutil
import struct
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser
import zlib
from pathlib import Path

import serial
import serial.tools.list_ports

APP_VERSION = "v1.0.0-beta2"
DEFAULT_FWU_NAME = "fpvos-vr04-hd-2026.11.beta2-blakmod.fwu"
EXPECTED_SHA256 = "220dd0bf6703d11c0071e16744e6dcd86e8ee3ad4ad09bc07b7d03436068e921"
GITHUB_URL = "https://github.com/BlakMod/VR04-HD-BlakMod"
FPVOS_URL = "https://gehee.github.io/fpvOS_flasher/"
YOUTUBE_URL = "https://youtu.be/gDYycnnQeLA"

HEADER = struct.Struct("<IHHHHIHHIIII")
DESTINATION = "/tmp/pc/fpvos.fwu"
VERIFY_DESTINATION = "/tmp/pc/fpvos.verify"

P1_GND_BOARD = {
    "name": "p1-gnd",
    "board_id": 1345406788,
    "hardware": "P1_GND",
    "usb_identity": ["1d6b", "0104", "fpvos-p1-gnd"],
}

TEXTS = {
    "EN": {
        "title": f"fpvOS · BlakMod Installer ({APP_VERSION}) — BetaFPV VR04 HD",
        "subtitle": "Standalone Dual-Mode Firmware  •  Digital HD + 5.8 GHz Analog + Wave5 HW DVR + 1080p60 PC Stream",
        "warn": "BetaFPV VR04 HD (non-Pro) ONLY  •  Safe Bank 2 install (Stock Bank 1 stays untouched)",
        "usb_waiting": "Waiting for VR04 HD goggles over USB-C (power ON in fpvOS HD mode)...",
        "usb_found": "VR04 HD Connected on {port} — Ready to Install!",
        "usb_busy": "Flashing in progress — DO NOT unplug USB-C or turn off goggles!",
        "fw_label": "Firmware image:",
        "fw_bundled": "Bundled verified image",
        "fw_custom": "Custom .fwu",
        "btn_browse": "Browse .fwu...",
        "btn_install": "INSTALL fpvOS · BLAKMOD (Bank 2)",
        "btn_sd": "Prepare microSD Card (Analog Config)",
        "btn_stock": "First time from Stock BetaFPV?",
        "btn_github": "GitHub / Issues",
        "btn_yt": "YouTube Demo",
        "step_idle": "Ready. Plug in your VR04 HD goggles (powered ON in fpvOS) via USB-C data cable.",
        "confirm_title": "Confirm Bank 2 Firmware Install",
        "confirm_msg": (
            "Ready to flash fpvOS · BlakMod Edition onto BetaFPV VR04 HD (non-Pro).\n\n"
            "• Installs to Bank 2 ONLY (Stock BetaFPV Bank 1 is never touched)\n"
            "• Takes ~50 seconds (goggles reboot to RAM, flash, and auto-verify boot)\n"
            "• Make sure battery is 50%+ and DO NOT unplug USB-C during flashing!\n\n"
            "Firmware: {name}\nSHA256: {sha}...\n\nStart installation now?"
        ),
        "err_no_port": (
            "VR04 HD goggles (fpvOS USB CDC port) were not detected.\n\n"
            "Checklist:\n"
            "1. Power ON the goggles in HD (fpvOS) mode.\n"
            "2. Use a proper USB-C DATA cable (not charging-only).\n"
            "3. Coming from stock BetaFPV firmware? Click 'First time from Stock BetaFPV?' first!"
        ),
        "done_title": "Installation Verified!",
        "done_msg": (
            "fpvOS · BlakMod Edition has been flashed and boot-verified!\n\n"
            "• installed: true\n"
            "• boot_verified: true\n"
            "• Version: {ver}\n\n"
            "Wait 5 seconds, then you can safely unplug the USB-C cable.\n"
            "Tip: Click 'Prepare microSD Card' to copy the 0-drop Analog config!"
        ),
        "sd_pick": "Select the root folder of your VR04 HD microSD card (e.g. E:\\)",
        "sd_done_title": "microSD Card Ready!",
        "sd_done_msg": (
            "Created optimal Analog config & DVR folders on microSD:\n\n"
            "• {conf}\n"
            "• {dvr}\n\n"
            "Insert the microSD card into your VR04 HD goggles and hold BACK for 2.5s to switch HD ↔ Analog!"
        ),
        "stock_title": "First Time Coming From Stock BetaFPV Firmware?",
        "stock_body": (
            "Why isn't it a simple SD card update?\n"
            "BetaFPV's stock firmware blocks third-party OS updates from SD card, so the very first "
            "switch to fpvOS must happen over USB-C into Bank 2.\n"
            "The big safety advantage: your factory BetaFPV system stays 100% untouched in Bank 1!\n\n"
            "Easy 2-Step First-Time Setup:\n"
            "1. Open the official web 'fpvOS Flasher' (Chrome/Edge, link below) to install "
            "base fpvOS onto Bank 2 (1-click USB install — takes ~1 minute).\n"
            "2. Once the goggles boot into fpvOS, plug in USB-C and click 'INSTALL fpvOS · BLAKMOD' "
            "right here in this installer (~50 seconds, no Python needed!).\n\n"
            "IMPORTANT FOR DIGITAL HD: fpvOS uses Open8030 radio firmware — remember to also flash "
            "fpvOS onto your drone's P1 Air Unit from the same fpvOS Flasher page (also safe Bank 2)!"
        ),
        "stock_open_fpvos": "Open official fpvOS Flasher",
        "stock_close": "Close",
        "err_wrong_model": (
            "Hardware mismatch detected BEFORE flashing (goggles untouched & 100% safe)!\n\n"
            "Detected device tree: {tree}\n"
            "This bundled firmware is for standard BetaFPV VR04 HD (non-Pro: betafpv,p1-goggle) ONLY.\n\n"
            "If you have a VR04 HD Pro or P1 HD Nano VRX, please open an Issue on github.com/BlakMod/VR04-HD-BlakMod "
            "to request a matching build."
        ),
    },
    "PL": {
        "title": f"Instalator fpvOS · BlakMod ({APP_VERSION}) — BetaFPV VR04 HD",
        "subtitle": "Samodzielny firmware Dual-Mode  •  Digital HD + Analog 5.8 GHz + Wave5 HW DVR + PC Stream 1080p60",
        "warn": "TYLKO BetaFPV VR04 HD (NIE Pro)  •  Bezpieczny zapis na Bank 2 (fabryczny Bank 1 nietknięty)",
        "usb_waiting": "Czekam na gogle VR04 HD po kablu USB-C (włączone w trybie fpvOS HD)...",
        "usb_found": "Wykryto VR04 HD na porcie {port} — gotowe do instalacji!",
        "usb_busy": "Trwa wgrywanie — NIE odłączaj kabla USB-C i NIE wyłączaj gogli!",
        "fw_label": "Obraz firmware:",
        "fw_bundled": "Wbudowany zweryfikowany obraz",
        "fw_custom": "Własny plik .fwu",
        "btn_browse": "Wybierz .fwu...",
        "btn_install": "ZAINSTALUJ fpvOS · BLAKMOD (Bank 2)",
        "btn_sd": "Przygotuj kartę microSD (Config Analog)",
        "btn_stock": "Pierwszy raz z fabrycznego BetaFPV?",
        "btn_github": "GitHub / Opinie",
        "btn_yt": "Film YouTube",
        "step_idle": "Gotowe. Podłącz włączone gogle VR04 HD (z fpvOS) kablem USB-C z transmisją danych.",
        "confirm_title": "Potwierdź instalację na Bank 2",
        "confirm_msg": (
            "Gotowy do wgrania fpvOS · BlakMod Edition na BetaFPV VR04 HD (zwykła wersja, NIE Pro).\n\n"
            "• Zapisuje TYLKO na Bank 2 (fabryczny system BetaFPV w Bank 1 pozostaje nietknięty)\n"
            "• Trwa ok. 50 sekund (restart do RAM, zapis NAND i automatyczna weryfikacja startu)\n"
            "• Bateria min. 50% — NIE odłączaj kabla USB-C w trakcie wgrywania!\n\n"
            "Plik: {name}\nSHA256: {sha}...\n\nRozpocząć instalację teraz?"
        ),
        "err_no_port": (
            "Nie wykryto gogli VR04 HD (port USB CDC fpvOS).\n\n"
            "Sprawdź:\n"
            "1. Gogle muszą być WŁĄCZONE w trybie HD (fpvOS).\n"
            "2. Użyj dobrego kabla USB-C z transmisją danych (nie tylko do ładowania).\n"
            "3. Masz jeszcze fabryczny system BetaFPV? Kliknij najpierw 'Pierwszy raz z fabrycznego BetaFPV?'."
        ),
        "done_title": "Instalacja zweryfikowana!",
        "done_msg": (
            "fpvOS · BlakMod Edition został wgrany i zweryfikowany po restarcie!\n\n"
            "• installed: true\n"
            "• boot_verified: true\n"
            "• Wersja: {ver}\n\n"
            "Odczekaj 5 sekund, a potem możesz bezpiecznie odpiąć kabel USB-C.\n"
            "Wskazówka: kliknij 'Przygotuj kartę microSD', aby skopiować optymalny config Analoga!"
        ),
        "sd_pick": "Wybierz główny katalog karty microSD z gogli VR04 HD (np. E:\\)",
        "sd_done_title": "Karta microSD gotowa!",
        "sd_done_msg": (
            "Zapisano optymalną konfigurację Analoga i katalogi DVR na karcie microSD:\n\n"
            "• {conf}\n"
            "• {dvr}\n\n"
            "Włóż kartę do gogli VR04 HD i przytrzymaj BACK przez 2,5 s, aby przełączać HD ↔ Analog!"
        ),
        "stock_title": "Pierwszy raz z fabrycznego systemu BetaFPV?",
        "stock_body": (
            "Dlaczego nie wystarczy wrzucić pliku na kartę SD?\n"
            "Fabryczny system BetaFPV blokuje wgrywanie innych systemów z karty SD, więc pierwsza "
            "instalacja fpvOS musi przejść po USB-C do Bank 2.\n"
            "Ogromna zaleta: fabryczny system BetaFPV zostaje w 100% nienaruszony w Bank 1!\n\n"
            "Prosta instalacja w 2 krokach:\n"
            "1. Otwórz oficjalny webowy 'fpvOS Flasher' w Chrome/Edge (link poniżej), "
            "żeby wgrać bazowy fpvOS na Bank 2 (~1 minuta).\n"
            "2. Gdy gogle uruchomią się w fpvOS, podepnij kabel USB-C i kliknij 'ZAINSTALUJ fpvOS · BLAKMOD' "
            "tutaj w instalatorze (~50 sekund, bez Pythona!).\n\n"
            "WAŻNE DLA DIGITAL HD: fpvOS używa otwartego radia Open8030 — wgraj fpvOS również na Air Unit "
            "w dronie z tej samej strony fpvOS Flasher (tam też zostaje bezpieczny fabryczny Bank 1)!"
        ),
        "stock_open_fpvos": "Otwórz oficjalny fpvOS Flasher",
        "stock_close": "Zamknij",
        "err_wrong_model": (
            "Wykryto inny model sprzętu PRZED zapisem (gogle nietknięte i w 100% bezpieczne)!\n\n"
            "Wykryte drzewo urządzenia (unit_tree): {tree}\n"
            "Wbudowany obraz jest WYŁĄCZNIE dla zwykłych BetaFPV VR04 HD (non-Pro: betafpv,p1-goggle).\n\n"
            "Jeśli masz VR04 HD Pro lub P1 HD Nano VRX, załóż Issue na github.com/BlakMod/VR04-HD-BlakMod."
        ),
    },
}


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base / rel
    if p.exists():
        return p
    return Path(__file__).resolve().parent / rel


# ---- Verified fpvOS USB CDC updater protocol (identical to client_win.py) ----
def packet(command: int, data: bytes = b"", sequence: int = 1) -> bytes:
    header = bytearray(
        HEADER.pack(0x4152544F, 0xCDC, 1, 0, 0xABCD, command, 2, 0, len(data), sequence, 0, 0)
    )
    struct.pack_into("<I", header, 32, zlib.crc32(header + data))
    return bytes(header) + data


def find_fpvos_port(board: dict) -> str | None:
    vid = int(board["usb_identity"][0], 16)
    pid = int(board["usb_identity"][1], 16)
    want_ser = board["usb_identity"][2].lower()
    for p in serial.tools.list_ports.comports():
        if p.vid == vid and p.pid == pid:
            ser = (p.serial_number or "").lower()
            if not want_ser or ser == want_ser:
                return p.device
    return None


class WinClient:
    def __init__(self, ser: serial.Serial, board: dict, timeout: float = 45.0):
        self.ser = ser
        self.board = board
        self.timeout = timeout
        self.sequence = 1

    def exact(self, length: int, deadline: float) -> bytes:
        buf = bytearray()
        while len(buf) < length:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("USB response timeout")
            self.ser.timeout = min(rem, 1.0)
            chunk = self.ser.read(length - len(buf))
            if chunk:
                buf.extend(chunk)
        return bytes(buf)

    def _write_all(self, data: bytes, deadline: float):
        """Write in 16 KB USB slices so Windows usbser.sys stays fast without stalling on large bursts."""
        mv = memoryview(data)
        off = 0
        total = len(mv)
        while off < total:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("USB write timeout")
            self.ser.write_timeout = min(rem, 5.0)
            end = min(off + 16384, total)
            sent = self.ser.write(mv[off:end])
            if not sent:
                raise TimeoutError("USB write stalled (0 bytes sent)")
            off += sent
        self.ser.flush()

    def exchange(self, command: int, data: bytes = b"", limit: int = 4096) -> bytes:
        seq = self.sequence
        self.sequence += 1
        req = packet(command, data, seq)
        deadline = time.monotonic() + self.timeout
        self._write_all(req, deadline)
        header = self.exact(36, deadline)
        fields = HEADER.unpack(header)
        if (
            fields[:3] != (0x4152544F, 0xCDC, 2)
            or fields[5] != command
            or fields[6] != 2
            or fields[9] != seq
            or fields[8] > limit
        ):
            raise ValueError(f"invalid/mismatched response header: {fields}")
        body = self.exact(fields[8], deadline)
        blank = bytearray(header)
        struct.pack_into("<I", blank, 32, 0)
        if zlib.crc32(bytes(blank) + body) != fields[-1]:
            raise ValueError("response CRC mismatch")
        return body

    def ack(self, command: int, data: bytes = b"") -> bytes:
        body = self.exchange(command, data)
        data_ack = command in (0x74, 0x75)
        if len(body) != (80 if data_ack else 68):
            raise ValueError(f"invalid ACK size: {len(body)}")
        offset = 12 if data_ack else 0
        status = struct.unpack_from("<i", body, offset)[0]
        detail = body[offset + 4 :].split(b"\0")[0].decode(errors="replace")
        if status:
            raise ValueError(f"receiver rejected 0x{command:02x}: {detail}")
        return body

    def info(self) -> dict:
        body = self.exchange(0x3C)
        if len(body) != 300:
            raise ValueError("invalid device info")
        text = lambda off, n: body[off : off + n].split(b"\0")[0].decode(errors="replace")
        res = dict(
            device=text(36, 64),
            hardware=text(200, 32),
            sdk=text(4, 32),
            detail=text(236, 64),
            firmware=text(104, 64),
            chunk_limit=struct.unpack_from("<I", body)[0],
            cpu_temp=struct.unpack_from("<i", body, 100)[0],
            unit_tree=text(68, 32),
        )
        if res["device"] != "fpvOS updater" or res["hardware"] != self.board["hardware"]:
            raise ValueError(f"board mismatch: {res}")
        return res

    def clean(self) -> bool:
        reply = self.ack(3, b"clean".ljust(32, b"\0"))
        return reply[4:].startswith(b"rebooting into ")

    def transfer(self, payload: bytes, log_cb, prog_cb, install: bool = True) -> dict:
        info = self.info()
        self.ack(0x72)
        dest = DESTINATION if install else VERIFY_DESTINATION
        meta = struct.pack(
            "<64sii128s128s",
            hashlib.md5(payload).hexdigest().encode(),
            len(payload),
            1,
            dest.encode(),
            b"host",
        )
        self.ack(0x73, meta)
        # 64 KB protocol chunks (written in 16 KB USB slices) balance speed and usbser.sys reliability
        chunk = min(info["chunk_limit"], 64 * 1024)
        cur = 0
        last_pct = -1
        for off in range(0, len(payload), chunk):
            part = payload[off : off + chunk]
            reply = self.ack(0x74, part)
            cur += len(part)
            if struct.unpack_from("<II", reply, 4) != (cur, len(payload)):
                raise ValueError("receiver byte-count mismatch")
            pct = cur * 100 // len(payload)
            prog_cb(15 + int(pct * 0.55), f"Uploading firmware: {pct}% ({cur // 1024} / {len(payload) // 1024} KB)")
            if pct >= last_pct + 10 or cur == len(payload):
                log_cb(f"Upload: {pct}% ({cur}/{len(payload)} B)")
                last_pct = pct
        self.ack(0x75)
        deadline = time.monotonic() + 600
        last_msg = ""
        while True:
            body = self.exchange(0x76)
            progress, state = struct.unpack_from("<Ii", body)
            detail = body[8:].split(b"\0")[0].decode(errors="replace")
            msg = f"State {state} ({progress}%): {detail}"
            if msg != last_msg:
                log_cb(msg)
                prog_cb(70 + int(min(progress, 100) * 0.2), f"Installing NAND Bank 2: {detail} ({progress}%)")
                last_msg = msg
            if state < 0:
                raise RuntimeError(f"update failed ({state}): {detail}")
            if state == (4 if install else 2):
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"update timed out: {detail}")
            time.sleep(0.5)
        return dict(
            bytes=cur,
            sha256=hashlib.sha256(payload).hexdigest(),
            progress=progress,
            state=state,
            detail=detail,
            installed=install,
        )


def open_client(board: dict, port: str | None = None):
    dev = port or find_fpvos_port(board)
    if not dev:
        raise FileNotFoundError("fpvOS USB CDC port not found")
    ser = serial.Serial(dev, baudrate=115200, timeout=1.0, write_timeout=30.0)
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    return ser, WinClient(ser, board)


def reconnect(board: dict, clean: bool = False, image_hash: str | None = None, timeout: int = 180):
    deadline = time.monotonic() + timeout
    last_err = "waiting for USB"
    while time.monotonic() < deadline:
        time.sleep(1.5)
        ser = None
        try:
            ser, cli = open_client(board)
            info = cli.info()
            if clean and info["detail"] != "clean RAM mode":
                raise ValueError(f"still in {info['detail']}")
            if image_hash and info["firmware"] != image_hash:
                raise ValueError(f"firmware {info['firmware']} != {image_hash}")
            return ser, cli, info
        except Exception as e:
            last_err = str(e)
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass
    raise TimeoutError(f"reconnect failed: {last_err}")


# ---- BlakMod Dark GUI ----
BG = "#060a12"
CARD = "#0f172a"
BORDER = "#1e293b"
CYAN = "#38bdf8"
ORANGE = "#fb923c"
GREEN = "#22c55e"
TEXT = "#f8fafc"
MUTED = "#94a3b8"


class BlakModInstallerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.lang = "EN"
        self.busy = False
        self.detected_port: str | None = None
        self.q: queue.Queue = queue.Queue()

        bundled = resource_path(f"bundled/{DEFAULT_FWU_NAME}")
        if not bundled.exists():
            # Fallback when running from repo without PyInstaller bundling
            alt = Path(__file__).resolve().parent.parent / "flash" / DEFAULT_FWU_NAME
            bundled = alt if alt.exists() else bundled
        self.bundled_fwu = bundled
        self.selected_fwu: Path = bundled
        self.is_custom_fwu = False

        self.root.geometry("760x620")
        self.root.minsize(720, 580)
        self.root.configure(bg=BG)
        ico = resource_path("bundled/blakmod.ico")
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        self._build_ui()
        self._apply_lang()
        self._poll_queue()
        self._poll_usb()

    def t(self, key: str, **kw) -> str:
        s = TEXTS[self.lang][key]
        return s.format(**kw) if kw else s

    def _build_ui(self):
        # Top accent stripe
        tk.Frame(self.root, bg=CYAN, height=3).pack(fill="x")

        # Header
        hdr = tk.Frame(self.root, bg=BG, padx=22, pady=14)
        hdr.pack(fill="x")

        left = tk.Frame(hdr, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        brand_row = tk.Frame(left, bg=BG)
        brand_row.pack(anchor="w")
        tk.Label(brand_row, text="fpvOS", font=("Segoe UI", 20, "bold"), fg=CYAN, bg=BG).pack(side="left")
        tk.Label(brand_row, text="  |  ", font=("Segoe UI", 18), fg="#334155", bg=BG).pack(side="left")
        tk.Label(brand_row, text="BLAK", font=("Segoe UI", 20, "bold"), fg=TEXT, bg=BG).pack(side="left")
        tk.Label(brand_row, text="MOD", font=("Segoe UI", 20, "bold"), fg=ORANGE, bg=BG).pack(side="left")
        tk.Label(brand_row, text=f"  {APP_VERSION}", font=("Segoe UI", 10, "bold"), fg=MUTED, bg=BG).pack(
            side="left", pady=(8, 0)
        )

        self.lbl_sub = tk.Label(left, text="", font=("Segoe UI", 9), fg=MUTED, bg=BG)
        self.lbl_sub.pack(anchor="w", pady=(2, 0))

        # Language switcher
        lang_bar = tk.Frame(hdr, bg=BG)
        lang_bar.pack(side="right", anchor="n")
        self.btn_en = tk.Button(
            lang_bar, text="EN", width=4, font=("Segoe UI", 9, "bold"),
            relief="flat", cursor="hand2", command=lambda: self._set_lang("EN")
        )
        self.btn_en.pack(side="left", padx=2)
        self.btn_pl = tk.Button(
            lang_bar, text="PL", width=4, font=("Segoe UI", 9, "bold"),
            relief="flat", cursor="hand2", command=lambda: self._set_lang("PL")
        )
        self.btn_pl.pack(side="left", padx=2)

        # Safety warning banner
        warn_box = tk.Frame(self.root, bg="#1f1508", highlightbackground=ORANGE, highlightthickness=1, padx=14, pady=7)
        warn_box.pack(fill="x", padx=22, pady=(0, 12))
        self.lbl_warn = tk.Label(warn_box, text="", font=("Segoe UI", 9, "bold"), fg=ORANGE, bg="#1f1508")
        self.lbl_warn.pack(anchor="w")

        # Main card: USB status + Firmware + Install button
        card = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=16)
        card.pack(fill="x", padx=22, pady=(0, 12))

        # USB status row
        usb_row = tk.Frame(card, bg=CARD)
        usb_row.pack(fill="x", pady=(0, 12))
        self.usb_dot = tk.Canvas(usb_row, width=14, height=14, bg=CARD, highlightthickness=0)
        self.usb_dot.pack(side="left", padx=(0, 8), pady=2)
        self.dot_id = self.usb_dot.create_oval(2, 2, 12, 12, fill=ORANGE, outline="")
        self.lbl_usb = tk.Label(usb_row, text="", font=("Segoe UI", 10, "bold"), fg=ORANGE, bg=CARD)
        self.lbl_usb.pack(side="left")

        # Firmware picker row
        fw_row = tk.Frame(card, bg=CARD)
        fw_row.pack(fill="x", pady=(0, 14))
        self.lbl_fw_cap = tk.Label(fw_row, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_fw_cap.pack(side="left")
        self.lbl_fw_name = tk.Label(fw_row, text="", font=("Segoe UI", 9, "bold"), fg=TEXT, bg=CARD)
        self.lbl_fw_name.pack(side="left", padx=(6, 10))
        self.btn_browse = tk.Button(
            fw_row, text="", font=("Segoe UI", 8, "bold"), bg="#1e293b", fg=TEXT,
            activebackground="#334155", activeforeground=TEXT, relief="flat", padx=10, pady=3,
            cursor="hand2", command=self._browse_fwu
        )
        self.btn_browse.pack(side="right")

        # Big Install button
        self.btn_install = tk.Button(
            card, text="", font=("Segoe UI", 12, "bold"), bg=CYAN, fg="#04101c",
            activebackground="#7dd3fc", activeforeground="#04101c", disabledforeground="#475569",
            relief="flat", pady=11, cursor="hand2", command=self._start_install
        )
        self.btn_install.pack(fill="x", pady=(0, 12))

        # Progress bar + step text
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "BlakMod.Horizontal.TProgressbar",
            troughcolor="#1e293b", background=CYAN, bordercolor="#1e293b", lightcolor=CYAN, darkcolor=CYAN, thickness=12
        )
        self.pbar = ttk.Progressbar(card, style="BlakMod.Horizontal.TProgressbar", maximum=100, value=0)
        self.pbar.pack(fill="x", pady=(0, 6))
        self.lbl_step = tk.Label(card, text="", font=("Segoe UI", 9), fg=MUTED, bg=CARD)
        self.lbl_step.pack(anchor="w")

        # Secondary utility buttons row
        util = tk.Frame(self.root, bg=BG)
        util.pack(fill="x", padx=22, pady=(0, 12))

        self.btn_sd = tk.Button(
            util, text="", font=("Segoe UI", 9, "bold"), bg="#162033", fg=TEXT,
            activebackground="#1e293b", activeforeground=CYAN, relief="flat", padx=12, pady=8,
            highlightbackground=BORDER, highlightthickness=1, cursor="hand2", command=self._prepare_sd
        )
        self.btn_sd.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_stock = tk.Button(
            util, text="", font=("Segoe UI", 9, "bold"), bg="#162033", fg=ORANGE,
            activebackground="#1e293b", activeforeground=ORANGE, relief="flat", padx=12, pady=8,
            highlightbackground=BORDER, highlightthickness=1, cursor="hand2", command=self._show_stock_help
        )
        self.btn_stock.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # Log console
        log_frame = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=8)
        log_frame.pack(fill="both", expand=True, padx=22, pady=(0, 10))
        self.txt_log = tk.Text(
            log_frame, bg="#080d18", fg="#cbd5e1", font=("Consolas", 9),
            relief="flat", state="disabled", wrap="word", height=9
        )
        sb = tk.Scrollbar(log_frame, command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt_log.pack(side="left", fill="both", expand=True)

        # Footer links
        foot = tk.Frame(self.root, bg=BG, padx=22, pady=6)
        foot.pack(fill="x")
        self.btn_gh = tk.Button(
            foot, text="", font=("Segoe UI", 9, "underline"), fg=CYAN, bg=BG,
            activebackground=BG, activeforeground="#7dd3fc", relief="flat", cursor="hand2",
            command=lambda: webbrowser.open(GITHUB_URL)
        )
        self.btn_gh.pack(side="left")
        self.btn_yt = tk.Button(
            foot, text="", font=("Segoe UI", 9, "underline"), fg=ORANGE, bg=BG,
            activebackground=BG, activeforeground="#fdba74", relief="flat", cursor="hand2",
            command=lambda: webbrowser.open(YOUTUBE_URL)
        )
        self.btn_yt.pack(side="left", padx=(16, 0))
        tk.Label(foot, text="github.com/BlakMod", font=("Segoe UI", 9), fg="#475569", bg=BG).pack(side="right")

        self._log(f"BlakMod VR04 HD Installer {APP_VERSION} ready.")
        if self.selected_fwu.exists():
            self._log(f"Bundled firmware found: {self.selected_fwu.name} ({self.selected_fwu.stat().st_size:,} B)")
        else:
            self._log("No bundled .fwu found — click 'Browse .fwu...' to select firmware file.")

    def _set_lang(self, lang: str):
        self.lang = lang
        self._apply_lang()

    def _apply_lang(self):
        self.root.title(self.t("title"))
        self.lbl_sub.configure(text=self.t("subtitle"))
        self.lbl_warn.configure(text=self.t("warn"))
        self.lbl_fw_cap.configure(text=self.t("fw_label"))
        self.btn_browse.configure(text=self.t("btn_browse"))
        self.btn_install.configure(text=self.t("btn_install"))
        self.btn_sd.configure(text=self.t("btn_sd"))
        self.btn_stock.configure(text=self.t("btn_stock"))
        self.btn_gh.configure(text=self.t("btn_github"))
        self.btn_yt.configure(text=self.t("btn_yt"))

        self.btn_en.configure(bg=CYAN if self.lang == "EN" else "#1e293b", fg="#04101c" if self.lang == "EN" else MUTED)
        self.btn_pl.configure(bg=CYAN if self.lang == "PL" else "#1e293b", fg="#04101c" if self.lang == "PL" else MUTED)

        tag = self.t("fw_custom") if self.is_custom_fwu else self.t("fw_bundled")
        self.lbl_fw_name.configure(text=f"{self.selected_fwu.name}  ({tag})")
        if not self.busy:
            self.lbl_step.configure(text=self.t("step_idle"))
            self._update_usb_label()

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"[{ts}] {msg}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _update_usb_label(self):
        if self.busy:
            self.usb_dot.itemconfig(self.dot_id, fill=CYAN)
            self.lbl_usb.configure(text=self.t("usb_busy"), fg=CYAN)
        elif self.detected_port:
            self.usb_dot.itemconfig(self.dot_id, fill=GREEN)
            self.lbl_usb.configure(text=self.t("usb_found", port=self.detected_port), fg=GREEN)
        else:
            self.usb_dot.itemconfig(self.dot_id, fill=ORANGE)
            self.lbl_usb.configure(text=self.t("usb_waiting"), fg=ORANGE)

    def _poll_usb(self):
        if not self.busy:
            try:
                port = find_fpvos_port(P1_GND_BOARD)
            except Exception:
                port = None
            if port != self.detected_port:
                self.detected_port = port
                if port:
                    self._log(f"Detected VR04 HD (fpvos-p1-gnd) on {port}")
            self._update_usb_label()
        self.root.after(1500, self._poll_usb)

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "prog":
                    val, text = payload
                    self.pbar["value"] = val
                    self.lbl_step.configure(text=text)
                elif kind == "done":
                    self.busy = False
                    self._set_controls_state("normal")
                    self.pbar["value"] = 100
                    self.lbl_step.configure(text=self.t("done_title"))
                    self._update_usb_label()
                    messagebox.showinfo(self.t("done_title"), self.t("done_msg", ver=payload.get("fpvos_version", "fpvOS BlakMod")))
                elif kind == "err":
                    self.busy = False
                    self._set_controls_state("normal")
                    self._update_usb_label()
                    self._log(f"ERROR: {payload}")
                    messagebox.showerror("Error", str(payload))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _set_controls_state(self, state: str):
        for b in (self.btn_install, self.btn_browse, self.btn_sd, self.btn_stock):
            b.configure(state=state)
        self.btn_install.configure(bg=CYAN if state == "normal" else "#1e293b")

    def _browse_fwu(self):
        p = filedialog.askopenfilename(
            title="Select fpvOS BlakMod .fwu file",
            filetypes=[("fpvOS Firmware (*.fwu)", "*.fwu"), ("All files", "*.*")],
        )
        if p:
            self.selected_fwu = Path(p)
            self.is_custom_fwu = True
            self._apply_lang()
            self._log(f"Selected custom firmware: {self.selected_fwu}")

    def _start_install(self):
        if self.busy:
            return
        if not self.selected_fwu.exists():
            messagebox.showerror("Error", f"Firmware file not found:\n{self.selected_fwu}")
            return
        port = find_fpvos_port(P1_GND_BOARD)
        if not port:
            messagebox.showwarning("VR04 HD", self.t("err_no_port"))
            return

        payload = self.selected_fwu.read_bytes()
        sha = hashlib.sha256(payload).hexdigest()
        if not self.is_custom_fwu and sha != EXPECTED_SHA256:
            messagebox.showerror("SHA256 Mismatch", f"Bundled firmware checksum mismatch!\nGot: {sha}")
            return

        if not messagebox.askyesno(
            self.t("confirm_title"),
            self.t("confirm_msg", name=self.selected_fwu.name, sha=sha[:16]),
        ):
            return

        self.busy = True
        self._set_controls_state("disabled")
        self._update_usb_label()
        self.pbar["value"] = 2
        threading.Thread(target=self._flash_worker, args=(payload, sha), daemon=True).start()

    def _flash_worker(self, payload: bytes, sha: str):
        log = lambda m: self.q.put(("log", m))
        prog = lambda v, t: self.q.put(("prog", (v, t)))
        ser = None
        try:
            prog(5, "Connecting to VR04 HD updater...")
            ser, cli = open_client(P1_GND_BOARD)
            info = cli.info()
            tree = (info.get("unit_tree") or "").strip()
            log(f"Connected: {info['sdk']} | tree: {tree or 'unknown'} | detail: {info['detail']} | hw: {info['hardware']}")
            log(f"SHA256 verified: {sha}")

            if (not self.is_custom_fwu) and tree in ("betafpv,p1-goggle-pro", "betafpv,p1-nano-vrx"):
                raise RuntimeError(self.t("err_wrong_model", tree=tree))

            if cli.clean():
                prog(10, "Rebooting goggles into clean RAM mode (~10s)...")
                log("Rebooting goggles into clean RAM mode...")
                ser.close()
                ser = None
                ser, cli, info = reconnect(P1_GND_BOARD, clean=True)
                log("Reconnected in clean RAM mode!")

            res = cli.transfer(payload, log_cb=log, prog_cb=prog, install=True)
            prog(92, "Rebooting into new fpvOS · BlakMod & verifying boot...")
            log("Requesting reboot into new fpvOS BlakMod...")
            cli.ack(3, b"reboot".ljust(32, b"\0"))
            ser.close()
            ser = None
            ser, cli, info = reconnect(P1_GND_BOARD, image_hash=res["sha256"])
            res["boot_verified"] = True
            res["fpvos_version"] = info["sdk"]
            log(f"BOOT VERIFIED! Running: {info['sdk']} (SHA256: {res['sha256'][:16]}...)")
            self.q.put(("done", res))
        except Exception as e:
            self.q.put(("err", str(e)))
        finally:
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass

    def _prepare_sd(self):
        sd_root = filedialog.askdirectory(title=self.t("sd_pick"))
        if not sd_root:
            return
        try:
            fpvos_dir = Path(sd_root) / "fpvos"
            dvr_dir = fpvos_dir / "analog-dvr"
            rec_dir = fpvos_dir / "recordings"
            fpvos_dir.mkdir(parents=True, exist_ok=True)
            dvr_dir.mkdir(parents=True, exist_ok=True)
            rec_dir.mkdir(parents=True, exist_ok=True)

            conf_src = resource_path("bundled/analogascention.conf")
            if not conf_src.exists():
                conf_src = Path(__file__).resolve().parent.parent / "github-release" / "patches" / "analogascention.conf"
            conf_dst = fpvos_dir / "analogascention.conf"
            shutil.copy2(conf_src, conf_dst)
            self._log(f"microSD prepared: {conf_dst}")
            messagebox.showinfo(self.t("sd_done_title"), self.t("sd_done_msg", conf=str(conf_dst), dvr=str(dvr_dir)))
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _show_stock_help(self):
        win = tk.Toplevel(self.root)
        win.title(self.t("stock_title"))
        win.geometry("560x360")
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()
        tk.Frame(win, bg=ORANGE, height=3).pack(fill="x")
        body = tk.Frame(win, bg=BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=self.t("stock_title"), font=("Segoe UI", 13, "bold"), fg=ORANGE, bg=BG).pack(anchor="w", pady=(0, 10))
        tk.Label(body, text=self.t("stock_body"), font=("Segoe UI", 10), fg=TEXT, bg=BG, justify="left", wraplength=510).pack(anchor="w", pady=(0, 18))
        btns = tk.Frame(body, bg=BG)
        btns.pack(fill="x")
        tk.Button(
            btns, text=self.t("stock_open_fpvos"), font=("Segoe UI", 10, "bold"),
            bg=CYAN, fg="#04101c", relief="flat", padx=14, pady=7, cursor="hand2",
            command=lambda: webbrowser.open(FPVOS_URL),
        ).pack(side="left")
        tk.Button(
            btns, text=self.t("stock_close"), font=("Segoe UI", 10),
            bg="#1e293b", fg=TEXT, relief="flat", padx=14, pady=7, cursor="hand2",
            command=win.destroy,
        ).pack(side="right")


def main():
    if "--smoke-test" in sys.argv:
        fwu = resource_path(f"bundled/{DEFAULT_FWU_NAME}")
        conf = resource_path("bundled/analogascention.conf")
        sha = hashlib.sha256(fwu.read_bytes()).hexdigest() if fwu.exists() else "MISSING"
        print(json.dumps({
            "version": APP_VERSION,
            "fwu_exists": fwu.exists(),
            "fwu_sha256": sha,
            "sha256_match": sha == EXPECTED_SHA256,
            "conf_exists": conf.exists(),
            "usb_port": find_fpvos_port(P1_GND_BOARD),
        }, indent=2))
        return
    root = tk.Tk()
    BlakModInstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
