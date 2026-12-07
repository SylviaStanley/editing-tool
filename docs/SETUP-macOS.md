# Setup on macOS (Apple Silicon or Intel)

1. Install [Homebrew](https://brew.sh) if you don't have it.
2. In Terminal: `brew install python@3.12 ffmpeg node`
   - Node.js is only needed to build the interface. Once it's built, Clip & Ship runs without it.
3. `cd "/Users/<you>/Next Step/SMART AI CREATIONS/Clip&Ship"` (keep the quotes, because the path has spaces and `&`)
4. `scripts/install.sh`
5. Start: `scripts/start.sh`, or double-click **scripts/start.command** in Finder. The first time, macOS may ask you to allow it: right-click › Open.

**Folder permissions:** if the Import browser says it can't open Desktop, Documents or Downloads, allow Terminal under
System Settings › Privacy & Security › Files and Folders (or Full Disk Access).
