# Send_file (`send`) — Instant Wi-Fi & QR File Transfer

Send files between **Mac / Windows / Linux**, **iPhone / iPad**, and **Android** with one command: type **`send`** in your terminal and the webpage opens automatically with live QR codes.

---

## 1. Setup from GitHub

### Option A: Clone & Install (Recommended — Always Latest)
- **Mac / Linux:**
  ```bash
  git clone https://github.com/buildmyceo/Send_fiel.git
  cd Send_fiel
  ./install.sh
  ```
- **Windows (PowerShell):**
  ```powershell
  git clone https://github.com/buildmyceo/Send_fiel.git
  cd Send_fiel
  powershell -ExecutionPolicy Bypass -File .\install.ps1
  ```

### Option B: Download Script Only (No `git` Needed)
- **Mac / Linux:**
  ```bash
  curl -fsSLO "https://raw.githubusercontent.com/buildmyceo/Send_fiel/main/install.sh" && bash install.sh && rm -f install.sh
  ```
- **Windows (PowerShell):**
  ```powershell
  irm "https://raw.githubusercontent.com/buildmyceo/Send_fiel/main/install.ps1" -OutFile install.ps1; powershell -ExecutionPolicy Bypass -File .\install.ps1; Remove-Item install.ps1
  ```
  *(If you fork or push under a different repo name, set `QRDROP_REPO="youruser/yourrepo"` before running. On Windows, the installer automatically avoids the Microsoft Store `python` stub and sets up a portable Python 3.12 runtime if Python isn't installed yet.)*

---

## 2. Use Anytime with `send`

Open any terminal anywhere and type:
```bash
send
```
The QRDrop webpage opens automatically in your browser!

- `send` — Start on local Wi-Fi (fastest for large videos/files)
- `send --tunnel` — Start with an `https://` Cloudflare Quick Tunnel (works across VPNs, firewall/AP isolation, or 4G/5G mobile data)
- `send photo.jpg notes.pdf` — Pre-share specific files immediately and show their Download QR code
- `send --dir ~/Desktop/Inbox` — Save incoming mobile files to a custom folder
- `send --lock` — Protect access with a QR token + 4-digit PIN

*(Or double-click `Start QRDrop.command` / `Start QRDrop (Anywhere HTTPS).command` on Mac, or the `.bat` files on Windows.)*

---

## 3. Transferring Files & Installing the Mobile App

### Mobile &rarr; PC / Mac
1. Scan the **"Receive from Mobile"** QR code on the PC webpage with your iPhone or Android camera.
2. Pick photos, videos, or any files — they stream directly to `~/Downloads/QRDrop`.

### PC / Mac &rarr; Mobile
1. Drop files or folders into **"Send to Mobile"** on the PC webpage (or pass file paths to `send file1 file2`).
2. Scan the generated **Download QR code** on your phone and tap **Download** (or **Download All (.zip)** for batches).

### Install as a Mobile App + Device-to-Device
1. Switch the left QR card to **App QR** (or tap **Install Mobile App** on your phone):
   - **iPhone / iPad (Safari):** Tap **Share** &rarr; **Add to Home Screen**.
   - **Android (Chrome):** Tap **Menu (&vellip;)** &rarr; **Add to home screen** / **Install app**.
2. From the mobile app, pick **PC**, **All Devices**, or another connected device — or tap **Show QR** after uploading to display a QR code right on your phone screen for another phone or PC to grab.

### If the Phone Cannot Open the Local Wi-Fi IP
VPNs (such as Cloudflare WARP), macOS Firewall / Local Network Privacy, or Wi-Fi router AP isolation can block direct `192.168.x.x` connections:
- Click **"Use HTTPS Tunnel"** right inside the PC webpage, **or** run `send --tunnel` (requires `cloudflared`).
- Tunnel mode automatically enables QR token + 4-digit PIN protection.

---

## 4. Push Updates to GitHub

```bash
cd /Users/chintukumar/Send_fiel
git push origin main
```
