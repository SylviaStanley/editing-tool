# Troubleshooting

| Problem | Fix |
|---|---|
| **"FFmpeg was not found"** | Mac: `brew install ffmpeg`. Windows: `winget install Gyan.FFmpeg`, then open a new terminal. Run `backend/.venv/bin/python scripts/check.py` to confirm. |
| **System check shows a missing filter** (e.g. drawtext, subtitles) | Your FFmpeg build is minimal. Homebrew's `ffmpeg` includes everything needed; reinstall it with `brew reinstall ffmpeg`. |
| **Port 8765 is already in use** | Another copy is running, so close it. Or start on another port: `CLIPSHIP_PORT=8800 scripts/start.sh` |
| **"Missing or invalid session token"** | The app was restarted. Reload the browser tab. |
| **Import browser can't open a folder (macOS)** | System Settings › Privacy & Security › Files and Folders, then allow Terminal. |
| **A clip shows "File missing"** | The original was moved, renamed or deleted outside Clip & Ship. Put it back at its old location, or remove it from the project and import it again. |
| **"could not be read. It may be damaged"** | The file is corrupted or not really a video. Try playing it in QuickTime/VLC; re-download it from Gemini if needed. |
| **Preview says "Preparing a smooth preview copy"** for a while | MKV, HEVC, ProRes and 4K files get a lightweight preview copy the first time. The progress bar on the clip shows how far along it is. The original is not changed and exports will use the original. |
| **Disk space** | `~/Clip&Ship Library/cache` holds thumbnails and preview copies and is safe to delete while the app is closed. |
| **Interface says it hasn't been built** | Install Node.js and run `scripts/install.sh` again. |
| **Export failed** | Check that every clip is still in place (no "File missing") and that the disk has space. A failed or cancelled export leaves no partial file. Try Medium quality if your Mac is low on memory. |
| **"No secure credential store is available"** (Linux) | Install and unlock GNOME Keyring (`sudo apt install gnome-keyring`) or KWallet, then restart Clip & Ship. Mac and Windows always have one. |
| **Keychain prompt on Mac** | macOS asks once whether Python may read Clip & Ship's saved sign-ins. Choose **Always Allow**. |
| **Google: `redirect_uri_mismatch`** | Use a **Desktop app** OAuth client, or add the exact redirect URI shown under Publish › Accounts to a Web client. |
| **Google: "Sign-in expired" about once a week** | Normal while your Google app is in **Testing** mode. Click Connect again, or publish the app in Google Cloud Console. |
| **Meta: "URL blocked" / redirect error** | Add `http://localhost:8765/api/oauth/meta/callback` to **Valid OAuth Redirect URIs** in Facebook Login for Business. |
| **Instagram account doesn't appear** | It must be a Professional account linked to a Facebook Page you manage. Link it, then Connect again. |
| **Facebook says the video is too long** | Facebook Reels are limited to 90 seconds. Trim the video or publish it to YouTube/Instagram only. |
| **Upload failed halfway** | Press **Retry** on that platform. It continues where it stopped and never posts a second copy. |
