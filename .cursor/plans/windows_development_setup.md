# Windows development setup

This is the development setup verified during the 2026-10-24 evaluation. Packaging has a separate environment in `tools/build_executable.py`; this procedure does not change it.

## Prerequisites

- 64-bit CPython 3.13 (the evaluated interpreter was 3.13.15).
- Visual Studio 2022 Build Tools with **Desktop development with C++**, MSVC x64/x86 build tools, and a Windows SDK. The evaluated installation was Build Tools 17.14.42 with Windows 11 SDK 26100.
- Internet access for the first package installation. Provider credentials are unnecessary for setup, offline QA, and mock/no-LLM play.

`noise==1.2.2` needed compilation on the evaluated Python 3.13 Windows environment. If pip reports that Microsoft Visual C++ is required, install the workload through Visual Studio Installer, reopen PowerShell, and retry. An optional command for a new Build Tools installation is:

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools --exact --override '--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'
```

Keep the checkout available offline in OneDrive, or use an ordinary local checkout. The bootstrap never reads, creates, or replaces `.env`; configure live providers separately when needed.

## Install or check

Run from the repository root:

```powershell
py -3.13 tools/bootstrap_windows.py
```

The bootstrap creates `.venv` only when it is missing, refuses to reuse a nonempty directory without a venv Python, and uses `pip install -r requirements.txt` without `--upgrade`. Existing satisfied versions remain installed. It checks all declared requirement versions, runs `pip check`, exercises the NumPy/pygame surface path and native noise extension, and writes package-only provenance to `local/setup/installed_packages.txt` and `local/setup/environment.json`. It does not initialize an LLM provider or launch the game.

For an existing environment, the following check does not download or install anything. It only writes bytecode caches and the provenance files:

```powershell
.\.venv\Scripts\python.exe tools/bootstrap_windows.py --check-only
```

The evaluated package snapshot is retained in `tools/requirements-windows-evaluation-20261024.txt`. It is optional provenance, not the default dependency policy. To reproduce those versions in a separately chosen environment:

```powershell
py -3.13 tools/bootstrap_windows.py --venv .venv-evaluation --constraints tools/requirements-windows-evaluation-20261024.txt
```

The snapshot was checked against the installed 64-bit Python 3.13.15 Windows environment. It is not a portable lock file or a certification of every live provider API. Do not apply it to an unrelated environment. `requirements.txt` remains the dependency declaration; its NumPy entry covers the optimized HUD dirty-row upload path that previously required a separate manual install.

## Offline QA and game launch

The bootstrap isolates its child processes from `.env` and repository bytecode. For the same non-destructive workaround in a PowerShell QA/play session, use process-local variables:

```powershell
$env:PYTHONPYCACHEPREFIX = Join-Path $env:LOCALAPPDATA 'Kingdom\pycache'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTHONUNBUFFERED = '1'
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/capture_screenshots.py --scenario ui_panels --seed 3 --out docs/screenshots/setup_verify --size 1920x1080 --ticks 120
.\.venv\Scripts\python.exe main.py --provider mock
```

The capture command is the deterministic 2D HUD fixture; the game command launches actual Ursina 3D. F12 in the game captures the 3D composite. Use `--no-llm` in place of `--provider mock` for basic AI. Fake-client QA fixtures should provide their own test-only credentials; do not install a dummy provider key in the user environment.

If a caller has redirected `TEMP` into the repo, tests checking external paths can use an external pytest base directory:

```powershell
.\.venv\Scripts\python.exe -m pytest tests --basetemp "$env:LOCALAPPDATA\Kingdom\pytest-temp" -q
```

Pytest manages and clears that base directory, so reserve it for these tests. To resume normal `.env` loading in this PowerShell session, remove the temporary override:

```powershell
Remove-Item Env:PYTHON_DOTENV_DISABLED
```

No environment variable is persisted to Windows user or machine settings, and no existing `.env`, cache, or OneDrive file is removed.
