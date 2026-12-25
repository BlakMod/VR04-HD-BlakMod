# Installation Guide — fpvOS · BlakMod Edition (BetaFPV VR04 HD)

> ⚠️ **For BetaFPV VR04 HD (non-Pro) ONLY!**
> This installer flashes exclusively to **Bank 2** — stock BetaFPV firmware in **Bank 1**, the `factory` partition, and stock bootloaders remain **100% untouched**.

📺 **Video Presentation:** https://youtu.be/gDYycnnQeLA  
💬 **Feedback, Testing & Bug Reports:** [GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues) or comments on YouTube!

---

## 1. Requirements
- **BetaFPV VR04 HD (non-Pro)** goggles (`AR9311` + `AR8030` SDIO) with battery charged (50%+)
- Quality **USB-C data cable**
- PC running **Windows 10/11** (or Linux/macOS) with **Python 3** installed (`https://www.python.org/downloads/`, check *"Add Python to PATH"*)
- **microSD card** inserted in the goggles (recommended for Analog config & DVR storage)

---

## 2. Starting from Stock BetaFPV Firmware (First-Time Setup)
If your VR04 HD goggles have never had `fpvOS` installed before:
1. First install base **`fpvOS`** into Bank 2 using the official **[fpvOS Flasher](https://gehee.github.io/fpvOS_flasher/)** in Chrome/Edge (this preserves stock BetaFPV safely in Bank 1 — you can always return via `Tools → Switch to stock`).
2. **Important for Digital HD:** `fpvOS` on VR04 HD runs the open-source **Open8030** radio firmware — for clean Digital HD video (especially if your drone is on BetaFPV stock `2.0.x`), flash **`fpvOS` onto your P1 Air Unit** from the same `fpvOS Flasher` page too (also Dual-Bank safe!).
3. Once `fpvOS` boots normally, continue to **Step 3** below to install **fpvOS · BlakMod Edition**.

---

## 3. Flashing fpvOS · BlakMod Edition (`v1.0.0-beta2`)
### Easiest Way — Standalone Windows GUI Installer (No Python Needed!)
1. Download **`BlakMod_VR04_Installer.exe`** from **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)** *(includes the verified `beta2` `.fwu`, `32 KB` sliced USB fix for Windows `usbser.sys`, VR04 HD vs Pro safety check, and `LOWEST DELAY` microSD config)*.
2. Power ON your goggles in `fpvOS` mode, connect USB-C, and click **`INSTALL fpvOS · BLAKMOD (Bank 2)`** (~50 seconds).
3. Click **`Prepare microSD Card (Analog Config)`** in the same window to copy the low-latency Analog config automatically.

### CLI / Manual Install (Windows / Linux / macOS)
1. Download from **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)**:
   - **`BlakMod-VR04-HD-v1.0.0-beta2-Windows-Pack.zip`**, **OR**
   - **`fpvos-vr04-hd-2026.11.beta2-blakmod.fwu`** + the `tools/` folder from this repo.
2. *(Recommended)* Verify the SHA256 checksum:
   ```powershell
   Get-FileHash fpvos-vr04-hd-2026.11.beta2-blakmod.fwu -Algorithm SHA256
   ```
   Expected checksum (`SHA256SUMS.txt`):
   ```text
   220DD0BF6703D11C0071E16744E6DCD86E8EE3AD4AD09BC07B7D03436068E921
   ```
3. **Power ON your goggles** and wait for the `fpvOS` HD screen.
4. **Connect USB-C** between your goggles and PC (Windows will detect the USB CDC COM port and USB network `192.168.3.1`).
5. **Run the flasher:**
   ```bash
   pip install pyserial
   python client_win.py --board p1-gnd install fpvos-vr04-hd-2026.11.beta2-blakmod.fwu
   ```
6. **Do not unplug during flashing (~50 seconds).** The goggles will reboot into clean RAM mode, verify the checksum, flash Bank 2, and boot into **fpvOS · BlakMod**.
7. Once you see:
   ```json
   "installed": true,
   "boot_verified": true
   ```
   wait 5 seconds, then unplug safely.

---

## 4. Recommended microSD Config (Zero-Drop 50 fps PAL Analog)
For rock-solid 0-drop analog reception on dual-core AR9311:
1. Create a `fpvos` folder on your microSD card (if not already present).
2. Copy [`patches/analogascention.conf`](patches/analogascention.conf) to:
   ```text
   <SD_CARD>\fpvos\analogascention.conf
   ```
3. Key performance & low-latency flags already enabled in this file:
   - `display: 1` (**`LOWEST DELAY`** — races scanout beam, saves ~25–35 ms vs `TEAR-FREE`)
   - `noise_reduction: 0`
   - `field_display: 0`
   - `reception_log: 0`
   - *(Adjust `Gamma`, `Brightness`, `Contrast`, `Saturation` freely inside the Analog `Picture` menu. If your analog camera supports **NTSC 60 Hz**, it aligns especially well with VR04 HD's 60 Hz panel.)*

---

## 5. Using the Features

### Standalone HD ↔ Analog Switching (No PC Required)
- **Hardware shortcut:** Hold the **`BACK` button for ~2.5 seconds** anywhere to toggle between HD (`fpvOS`) and 5.8 GHz Analog (`AnalogAscention`).
- **HD Menu:** `AIR UNIT → RADIO → Receiver: HD → ANALOG`
- **Analog Menu:** `SYSTEM → Back to HD`

### Hardware Analog DVR (Wave5 VPU H.264)
1. Switch goggles to **Analog** mode.
2. Press **`REC`** to start/stop hardware H.264 recording (`640×480 @ 50 fps`, `6 Mbit/s`).
3. Recordings are stored cleanly in **`/fpvos/analog-dvr/`** on the microSD card (isolated from HD HEVC recordings).
4. **In-goggle playback:** stay in **Analog** mode and open **`DVR → Recordings` → `OK`** — hardware-decoded via Wave5 VPU and centered at exact live-view 4:3 scale with clean black sidebars.

### Live PC Viewer & Recorder (`BlakMod_Viewer.exe`)
1. Connect powered-on goggles via USB-C (works in both **HD** and **Analog** modes).
2. Run **`BlakMod_Viewer.exe`** (no Python or ffmpeg required!).
   - Live resizable 16:9 goggles feed (**`F11`** toggles clean borderless mode for **OBS Window Capture**).
   - 1-click continuous 1080p MP4 recording (`● Record MP4`) and PNG snapshots.

### PC Screen → VR04 HD Stream (`BlakMod_PC_Stream.exe`)
1. Keep goggles in **HD (`fpvOS`)** mode and connect via USB-C.
2. Run **`BlakMod_PC_Stream.exe`** (no Python or ffmpeg required!) — pick your monitor, FPS (`60`/`30`), quality preset, and click **`START PC → GOGGLES STREAM`**.
   - Auto-detects **AMD AMF**, **NVIDIA NVENC**, **Intel QSV**, or falls back to `libx265`. Great for flying **Liftoff / Velocidrone / Uncrashed** inside your goggles!
   - Click **STOP** to return the goggles immediately to `fpvOS`.

---

## 6. Feedback & Testing
Tested it on your VR04 HD? Please share your experience, VTX/camera setup, or any bugs:
- **[GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues)**
- **YouTube comments:** https://youtu.be/gDYycnnQeLA
