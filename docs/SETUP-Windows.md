# Setup on Windows 10/11

1. Install Python 3.12 from python.org and tick **Add python.exe to PATH**.
2. In PowerShell: `winget install Gyan.FFmpeg` and `winget install OpenJS.NodeJS.LTS`, then open a new PowerShell window.
3. `cd` into the Clip&Ship folder, then run `powershell -ExecutionPolicy Bypass -File scripts\install.ps1`
4. Start: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`

*Phase 1 was built and tested on macOS/Linux tooling. A full Windows check happens in Phase 7.*
