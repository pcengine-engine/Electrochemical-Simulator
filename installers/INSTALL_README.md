# PHYSIMESH MVP 0.3 Alpha desktop installer

1. Install Python **3.12** from python.org (on Windows enable the Python launcher).
2. Extract the complete ZIP to a folder you can write to. Do not run from inside the ZIP.
3. Windows: double-click installers/Install_PHYSIMESH_Windows.cmd.
   macOS: open installers/Install_PHYSIMESH_macOS.command; if needed run `bash installers/Install_PHYSIMESH_macOS.command` from Terminal.
   Linux: run `sh installers/install_physimesh_linux.sh`.
4. The installer creates a local .venv, downloads pinned Python packages and opens the local Streamlit app. No administrator access is needed. Keep the terminal open while using the app.

Manual alternative: `python install_physimesh.py`. Prerequisite check: `python install_physimesh.py --check`. Install without launching: `python install_physimesh.py --install-only`.

Tested on Linux with Python 3.12. Windows/macOS launchers are supplied but were not run on those operating systems. This is a Python-assisted installer, not a signed native executable or an offline dependency bundle. macOS security settings may require opening the command through Terminal. On Linux, install the Python 3.12 venv package if your distribution omits it.

**iPad:** this installer does not run on iPadOS. Use the application in Safari after running/hosting it on a computer or server. No deployment has been performed. The default local installer binds to localhost; an iPad needs a separately authorized hosting/network setup and cannot access another computer's localhost URL.

No administrator install, existing source overwrite, merge, deployment or GitHub push is performed. Re-running uses the same environment and preserves results. Copy the extracted folder before upgrading; do not overwrite a newer project with this ZIP.
