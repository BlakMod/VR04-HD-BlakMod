# fpvOS · BlakMod Edition — BetaFPV VR04 HD

**Standalone Dual-Mode Custom Firmware (Digital HD + 5.8 GHz Analog + Hardware Wave5 DVR + 1080p60 PC Screen Stream)** for **BetaFPV VR04 HD** *(non-Pro, Artosyn AR9311 + AR8030 SDIO)*.

[![Watch Presentation on YouTube](assets/banner_blakmod_vr04.jpg)](https://youtu.be/gDYycnnQeLA)

> **▶ Watch the full 1080p60 hardware presentation on YouTube:** https://youtu.be/gDYycnnQeLA

---

## 💬 Testing & Feedback / Prośba o testy i opinie

> **🇬🇧 EN:** This firmware is an active community beta tested on real BetaFPV VR04 HD hardware. **Please test it on your goggles and share your feedback, bug reports, VTX/camera compatibility, and feature ideas!**
> - Open an issue or discussion right here on GitHub: **[GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues)**
> - Or leave a comment directly under the presentation video on YouTube: **https://youtu.be/gDYycnnQeLA**
>
> **🇵🇱 PL:** To wydanie beta przetestowane na prawdziwych goglach BetaFPV VR04 HD. **Będę ogromnie wdzięczny za testy na Waszych goglach, opinie, raporty z działania różnych nadajników VTX/kamer oraz pomysły na kolejne funkcje!**
> - Zgłaszaj uwagi i opinie w zakładce **[GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues)**
> - Albo zostaw komentarz bezpośrednio pod filmem prezentacyjnym na YouTube: **https://youtu.be/gDYycnnQeLA**

---

## ✨ Key Features / Główne funkcje

| Feature | Details |
| :--- | :--- |
| **Digital HD (`fpvOS`)** | Full `fpvOS` ground-unit interface with custom **BlakMod** theme (`1920×1080`). |
| **5.8 GHz Analog PAL/NTSC (Low Latency)** | Built-in `AnalogAscention` over AR8030 SDIO — **50 fps PAL colour, 0 dropped frames**, CPU0/CPU1 isolated, real-time SDIO reader (`SCHED_FIFO`), half-res PAL NEON, **`LOWEST DELAY` beam-racing default (`beta2`)**. |
| **Standalone Switching (No PC needed)** | Switch **HD ↔ Analog** directly from the menu (`AIR UNIT → RADIO → Receiver`) **OR** by holding the physical **`BACK` button for 2.5 seconds** (`vr04-mode-switch`). |
| **Hardware Analog DVR (Wave5 VPU)** | Hardware H.264 `640×480 @ 50 fps` (`6 Mbit/s`) encoding via `/dev/video1` + hardware decoding/playback via `/dev/video0` directly inside the goggles (stored cleanly in `/mnt/sd/fpvos/analog-dvr/`, isolated from HD HEVC recordings). |
| **PC → VR04 HD Screen Stream (1080p60)** | Stream your Windows desktop or FPV simulators (**Liftoff / Velocidrone / Uncrashed**) to the goggles over USB-C at **1920×1080 @ 60 fps HEVC** via hardware Wave5 decoder (`TCP :8089`, standalone **`BlakMod_PC_Stream.exe`** — no Python or ffmpeg needed!). |
| **Live PC Viewer & Recorder (`TCP :8088`)** | Standalone **`BlakMod_Viewer.exe`** (no Python needed!) — live resizable 16:9 goggles window with **OBS Clean Mode (`F11`)**, 1-click 1080p MP4 recording & PNG snapshots across HD ↔ Analog switches. |
| **Safe Dual-Bank Install** | Flashes **only to Bank 2**. Stock BetaFPV firmware (`Bank 1`), `factory`, and stock bootloaders are **never touched**. |

---

## ⚠️ Hardware Compatibility / Kompatybilność

- ✅ **Supported:** **BetaFPV VR04 HD (non-Pro)** (`AR9311` dual-core Cortex-A53 + `AR8030` over SDIO, `1920×1080 @ 60 Hz` panel)
- ❌ **NOT for:** BetaFPV VR04 HD **Pro** (`p1-hd-vrx` / `vr04-hd-pro` require their own builds)

---

## 🚀 Quick Installation / Szybka instalacja

Full step-by-step guides with screenshots/commands & rollback instructions:
- 🇵🇱 **Polska instrukcja instalacji:** [INSTALL_PL.md](INSTALL_PL.md)
- 🇬🇧 **English Installation Guide:** [INSTALL_EN.md](INSTALL_EN.md)

### Easiest Way — Standalone Windows GUI Tools (No Python or ffmpeg Needed!)
1. Download **`BlakMod_VR04_Installer.exe`** from **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)** *(includes the verified `beta2` `.fwu` firmware, `32 KB` sliced USB transfer fix, automatic VR04 HD vs Pro check, and `LOWEST DELAY` microSD Analog config)*.
2. Double-click **`BlakMod_VR04_Installer.exe`** (switch **EN / PL** in the top-right corner).
3. Power ON your VR04 HD goggles (running `fpvOS`), plug in USB-C, and click **`INSTALL fpvOS · BLAKMOD (Bank 2)`** (~50 seconds, auto-verifies SHA256 & boot).
4. *(Recommended for Analog)* Click **`Prepare microSD Card (Analog Config)`** in the same app and pick your microSD card drive to copy the low-latency 0-drop config automatically.
5. *(Optional PC Apps)* Download **`BlakMod_Viewer.exe`** (live goggles screen on PC / OBS + 1-click MP4 recording) and **`BlakMod_PC_Stream.exe`** (stream PC / FPV simulators to goggles at 1080p60 HEVC).

> **Important for Digital HD:** `fpvOS` on VR04 HD uses the open-source **Open8030** radio firmware — for Digital HD to link cleanly with your drone (especially if updated to BetaFPV stock `2.0.x`), flash **`fpvOS` onto your P1 Air Unit** too using the official **[fpvOS Flasher](https://gehee.github.io/fpvOS_flasher/)** (also safe Dual-Bank!).

### CLI / Manual Install (Windows / Linux / macOS)
1. Download **`fpvos-vr04-hd-2026.11.beta2-blakmod.fwu`** (or `BlakMod-VR04-HD-v1.0.0-beta2-Windows-Pack.zip`) from **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)**.
2. Verify checksum against [`SHA256SUMS.txt`](SHA256SUMS.txt):
   ```text
   220dd0bf6703d11c0071e16744e6dcd86e8ee3ad4ad09bc07b7d03436068e921  fpvos-vr04-hd-2026.11.beta2-blakmod.fwu
   ```
3. Power on your VR04 HD goggles, connect via **USB-C data cable**, and run:
   ```bash
   pip install pyserial
   python tools/client_win.py --board p1-gnd install fpvos-vr04-hd-2026.11.beta2-blakmod.fwu
   ```
4. Wait for `"installed": true` and `"boot_verified": true` (~50 seconds). Goggles reboot automatically into **fpvOS · BlakMod**!

> **Starting from stock BetaFPV firmware?** First install base `fpvOS` into Bank 2 using the official **[fpvOS Flasher](https://gehee.github.io/fpvOS_flasher/)** (keeping stock BetaFPV intact in Bank 1), then flash `v1.0.0-beta2` above. See [INSTALL_EN.md](INSTALL_EN.md) / [INSTALL_PL.md](INSTALL_PL.md) for details.

---

## 🎮 Controls & Usage / Sterowanie i funkcje

### Switching HD ↔ Analog
- **Hardware shortcut (works anywhere):** Hold **`BACK` for 2.5 seconds** to toggle between Digital HD (`fpvOS`) and 5.8 GHz Analog (`AnalogAscention`).
- **From HD menu:** `AIR UNIT → RADIO → Receiver: HD → ANALOG`
- **From Analog menu:** `SYSTEM → Back to HD`

### Analog Hardware DVR (Recording & In-Goggle Playback)
1. Switch to **Analog** mode.
2. Press **`REC`** to start/stop hardware H.264 recording (`640×480 @ 50 fps`, saved to `/mnt/sd/fpvos/analog-dvr/`).
3. To watch recordings inside the goggles, stay in **Analog** mode and open **`DVR → Recordings` → `OK`**. *(HD mode's player only decodes `1920×1080 HEVC` in `/mnt/sd/fpvos/recordings/`.)*

### PC Screen → VR04 HD (1080p @ 60 fps HEVC over USB)
1. Keep goggles in **HD (`fpvOS`)** mode and connect via USB-C (`192.168.3.1`).
2. Install Python dependencies once: `pip install imageio-ffmpeg`
3. Double-click **`tools/ekran_na_gogle.bat`** (or run `python tools/pc_to_vr04.py`).
   - Supports hardware HEVC encoding on **AMD AMF**, **NVIDIA NVENC**, **Intel QSV** (with automatic `libx265` fallback).
   - Press `Ctrl+C` to stop — goggles instantly return to `fpvOS`.

---

## 📂 Repository Contents

- `README.md` — Project overview (EN + PL)
- `INSTALL_PL.md` / `INSTALL_EN.md` — Full installation, SD config, PC Stream & rollback guides
- `SHA256SUMS.txt` — Verified SHA256 checksum of the release `.fwu`
- `tools/` — Windows/CLI dual-bank flasher (`client_win.py`, `flash_vr04_blakmod.bat`), PC Screen Streamer (`pc_to_vr04.py`, `ekran_na_gogle.bat`), USB Screen Recorder (`vr04_screen_rec.py`, `nagraj_ekran.bat`)
- `patches/` — Custom BlakMod components (`vr04_pcstream.h`, `vr04_screentap.h`, `vr04-mode-switch.c`, `vr04-analog-ctl`, `analogascention.conf`)
- `assets/` — Interface preview images

---

## 🙏 Credits & Upstream Projects

Built on top of the incredible open-source FPV ecosystem:
- **[fpvOS (`gehee/fpvOS`)](https://github.com/gehee/fpvOS)** — Open-source operating system & ground-unit UI for Artosyn AR9311/AR8030 hardware
- **[AnalogAscention (`abdukir/AnalogAscention`)](https://github.com/abdukir/AnalogAscention)** — Software-defined 5.8 GHz analog receiver for AR8030
- **[Open8030 (`gehee/Open8030`)](https://github.com/gehee/Open8030)** — Open-source AR8030 SDIO radio firmware

*Use at your own risk. Always verify SHA256 checksums before flashing.*
