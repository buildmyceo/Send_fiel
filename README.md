# QRDrop (`send`) — Instant Wi-Fi & QR File Transfer

Send files between **Mac / Windows / Linux**, **iPhone / iPad**, and **Android** with one command: type **`send`** in your terminal and the webpage opens automatically with live QR codes.

---

## 1. End-User Setup (Download from Supabase & Run `send`)

### Option A: One-Line Install from Supabase Storage
Once you publish the release to your Supabase Storage bucket (`qrdrop-releases`), any user installs it with:

- **Mac / Linux:**
  ```bash
  curl -fsSL "https://<YOUR_PROJECT_REF>.supabase.co/storage/v1/object/public/qrdrop-releases/install.sh" | bash
  ```
- **Windows (PowerShell):**
  ```powershell
  irm "https://<YOUR_PROJECT_REF>.supabase.co/storage/v1/object/public/qrdrop-releases/install.ps1" | iex
  ```

### Option B: Download ZIP from Supabase (or GitHub) & Install Locally
1. Download `qrdrop.zip` from your Supabase Storage public link and unzip it.
2. Run the setup script inside the extracted folder:
   - **Mac / Linux:**
     ```bash
     ./install.sh
     ```
   - **Windows (PowerShell):**
     ```powershell
     .\install.ps1
     ```

### Run Anytime After Setup
Open any terminal anywhere and run:
```bash
send
```
Your browser opens the QRDrop webpage automatically!

- `send` — Open QRDrop on local Wi-Fi (fastest for huge videos/files)
- `send --tunnel` — Open with an `https://` Cloudflare Quick Tunnel (works across VPNs, firewall/AP isolation, or 4G/5G mobile data)
- `send photo.jpg notes.pdf` — Pre-share specific files immediately and show their Download QR code
- `send --dir ~/Desktop/Inbox` — Save incoming mobile files to a custom folder
- `send --lock` — Protect access with a QR token + 4-digit PIN

---

## 2. How to Host the Download Bundle on Supabase

1. Create a Supabase project (or use an existing one) in the [Supabase Dashboard](https://supabase.com/dashboard).
2. Create the `qrdrop-releases` public bucket (either by running [supabase/migrations/20261209000000_qrdrop_downloads_bucket.sql](supabase/migrations/20261209000000_qrdrop_downloads_bucket.sql) in the SQL Editor / `supabase db push`, or automatically via the publish script below).
3. Run the release publisher from this folder (using your project's URL and `service_role` key — never commit the key):
   ```bash
   export SUPABASE_URL="https://<YOUR_PROJECT_REF>.supabase.co"
   export SUPABASE_SERVICE_ROLE_KEY="<YOUR_SERVICE_ROLE_KEY>"
   python3 scripts/publish_to_supabase.py
   ```
   This packages `dist/qrdrop.tar.gz`, `dist/qrdrop.zip`, `dist/install.sh`, and `dist/install.ps1` with your exact Supabase public URLs pre-filled, creates the `qrdrop-releases` public bucket if missing, uploads all 4 files, and prints the ready-to-share install commands.

*(Alternatively, run `python3 scripts/build_release.py --supabase-url "https://<YOUR_PROJECT_REF>.supabase.co"` and upload the files inside `dist/` manually in **Supabase Dashboard → Storage → qrdrop-releases**.)*

---

## 3. How to Push This Repository to GitHub

1. Log in with GitHub CLI (or configure SSH):
   ```bash
   gh auth login -h github.com
   ```
2. Create a GitHub repository and push from this folder:
   ```bash
   gh repo create qrdrop --public --source=. --remote=origin --push
   ```
   Or connect an existing empty GitHub repository:
   ```bash
   git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO>.git
   git push -u origin main
   ```

---

## 4. Transferring Files & Installing the Mobile App

### Mobile &rarr; PC / Mac
1. Scan the **"Receive from Mobile"** QR code on the PC webpage with your iPhone or Android camera.
2. Choose photos, videos, or any files — they stream directly to `~/Downloads/QRDrop`.

### PC / Mac &rarr; Mobile
1. Drop files or folders into **"Send to Mobile"** on the PC webpage (or pass paths to `send file1 file2`).
2. Scan the generated **Download QR code** on your phone and tap **Download** (or **Download All (.zip)** for batches).

### Install as a Mobile App + Device-to-Device
1. Switch the left QR card to **App QR** (or tap **Install Mobile App** on your phone):
   - **iPhone / iPad (Safari):** Tap **Share** &rarr; **Add to Home Screen**.
   - **Android (Chrome):** Tap **Menu (&vellip;)** &rarr; **Add to home screen** / **Install app**.
2. From the mobile app, pick **PC**, **All Devices**, or another connected device — or tap **Show QR** after uploading to display a QR code right on your phone screen for another phone or PC to scan.

### If the Phone Cannot Open the Local Wi-Fi IP
VPNs (such as Cloudflare WARP), macOS Firewall / Local Network Privacy, or Wi-Fi router AP isolation can block direct `192.168.x.x` connections:
- Click **"Use HTTPS Tunnel"** right inside the PC webpage, **or** run `send --tunnel` (requires `cloudflared`).
- Tunnel mode automatically activates QR token + 4-digit PIN protection.
