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
1. First install base **`fpvOS`** into Bank 2 using the official **[fpvOS Recovery](https://github.com/gehee/fpvOS/releases)** utility (this preserves stock BetaFPV safely in Bank 1).
2. Once `fpvOS` boots normally, continue to **Step 3** below to install **fpvOS · BlakMod Edition**.

---

## 3. Flashing fpvOS · BlakMod Edition
1. Download from **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)**:
   - **`BlakMod-VR04-HD-v1.0.0-beta1-Windows-Pack.zip`** (all-in-one bundle with `.fwu`, flasher, PC Stream scripts, and guides), **OR**
   - **`fpvos-vr04-hd-2026.11.beta1-blakmod.fwu`** + the `tools/` folder from this repo.
2. *(Recommended)* Verify the SHA256 checksum:
   ```powershell
   Get-FileHash fpvos-vr04-hd-2026.11.beta1-blakmod.fwu -Algorithm SHA256
   ```
   Expected checksum (`SHA256SUMS.txt`):
   ```text
   FC5963AFB50E42AF44243B1A2F1A8742B9B205DC1BBAC4CA3E67DD5BC551371B
   ```
3. **Power ON your goggles** and wait for the `fpvOS` HD screen.
4. **Connect USB-C** between your goggles and PC (Windows will detect the USB CDC COM port and USB RNDIS adapter `192.168.3.1`).
5. **Run the flasher:**
   - **Windows 1-click:** double-click **`flash_vr04_blakmod.bat`** (auto-installs `pyserial` if missing).
   - **CLI (Windows / Linux / macOS):**
     ```bash
     pip install pyserial
     python client_win.py --board p1-gnd install fpvos-vr04-hd-2026.11.beta1-blakmod.fwu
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
3. Key performance flags already enabled in this file:
   - `noise_reduction: 0`
   - `field_display: 0`
   - `reception_log: 0`
   - *(Adjust `Gamma`, `Brightness`, `Contrast`, `Saturation` freely inside the Analog `Picture` menu to match your camera.)*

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

### PC Screen → VR04 HD Stream (`1920×1080 @ 60 fps HEVC` via USB)
1. Keep goggles in **HD (`fpvOS`)** mode and connect via USB-C.
2. Install `imageio-ffmpeg` once:
   ```bash
   pip install imageio-ffmpeg
   ```
3. Double-click **`ekran_na_gogle.bat`** (or run `python pc_to_vr04.py`).
   - Automatically uses **AMD AMF**, **NVIDIA NVENC**, **Intel QSV**, or falls back to `libx265`.
   - Press `Ctrl+C` to stop — goggles return immediately to `fpvOS`.
   - Optional local MP4 recording while streaming:
     ```bash
     python pc_to_vr04.py --record my_stream.mp4 --duration 30
     ```

---

## 6. Feedback & Testing
Tested it on your VR04 HD? Please share your experience, VTX/camera setup, or any bugs:
- **[GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues)**
- **YouTube comments:** https://youtu.be/gDYycnnQeLA
