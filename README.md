<div align="center">

<img src="docs/images/logo.png" alt="NetSwitcher Logo" width="116" height="116" />

# NetSwitcher

Monitor Ethernet and Wi-Fi, switch IPv4 priority, or share new proxy connections across both links.

**Windows 10 & 11 · 64-bit**  ·  [Website and downloads](https://lionelapex.github.io/net-switcher/)  ·  [Setup and recovery guide](https://lionelapex.github.io/net-switcher/guide.html)

[![Download Latest Windows EXE](https://img.shields.io/badge/Download_NetSwitcher.exe-Latest_Release-4F8CFF?style=for-the-badge&logo=windows)](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)
[![All Releases](https://img.shields.io/badge/View_All_Releases-GitHub-1E293B?style=for-the-badge&logo=github)](https://github.com/Lionelapex/net-switcher/releases)

[Download the portable ZIP](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher-Windows-x64.zip)  ·  [SHA-256 checksums](https://github.com/Lionelapex/net-switcher/releases/latest/download/SHA256SUMS.txt)  ·  [Latest release notes](https://github.com/Lionelapex/net-switcher/releases/latest)

![Windows 10 / 11](https://img.shields.io/badge/Windows-10_%2F_11-5B9BFF?style=flat-square)
![Android Coming Soon](https://img.shields.io/badge/Android-Coming_Soon-4ADE80?style=flat-square&logo=android&logoColor=white)
![License: MIT](https://img.shields.io/badge/Open_Source-MIT_License-D4A054?style=flat-square)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-38BDB0?style=flat-square)](CONTRIBUTING.md)

</div>

---

## What Is NetSwitcher and How Does It Work?

NetSwitcher starts in monitoring mode. Prefer Ethernet or Prefer Wi-Fi keeps a backup available under Fast Metric. Gaming Stability compares recent TCP connection times, jitter and failed checks. Combined Links distributes new connections from proxy-aware apps. **App Data Manager** lets you see which Windows programs are actively using your internet, pause individual background apps via Windows Firewall, or turn on **Focus Mode** so only your whitelisted apps (such as your online game and voice chat) stay connected while everything else is paused. Profiles, automatic return, app and website rules, per-link proxy speed limits, data allowances, diagnostic checks, history and tray controls are available in the desktop window.

Use **Emergency restore** or **Restore all apps** to undo a session and unblock any paused apps right away. Closing the window also restores saved settings and resumes paused apps automatically. After an interrupted session, reopen the app as administrator to retry recovery. [See the full guide for limitations and operating details](docs/NetSwitcher-2.md).

---

## Download for Windows

| File | When to choose it |
| --- | --- |
| [**NetSwitcher.exe**](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe) | Run the app directly. No installer or Python needed. |
| [NetSwitcher-Windows-x64.zip](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher-Windows-x64.zip) | Extract the app, guide and license together. |
| [SHA256SUMS.txt](https://github.com/Lionelapex/net-switcher/releases/latest/download/SHA256SUMS.txt) | Check the downloaded file against its SHA-256 digest. |

On the [latest release](https://github.com/Lionelapex/net-switcher/releases/latest), expand **Assets** and choose **NetSwitcher.exe**. The two **Source code** archives are for developers.

1. If a previous version is running, restore its settings and close it.
2. Open **NetSwitcher.exe** and check the adapter names. Monitoring starts automatically.
3. Choose **Relaunch as Admin** before changing network priority. [Read the full guide](docs/NetSwitcher-2.md) for proxy rules, usage limits and recovery.

## Which Mode Should I Pick?

Select **Gaming Stability** for quality-based switching. For a preferred line with backup, choose a direct mode with Fast Metric. Strict Disable disconnects the other adapter and turns automatic backup off. Use **Combined Links** for compatible proxy traffic across both links. A single stream uses one link.

## App Screenshots

### Overview and Live Telemetry

![Overview in demo mode](docs/images/v2-overview.png)

### App Data Manager and Game Focus Whitelist

See which Windows programs are consuming data, pause individual background apps in one click, save a permanent whitelist of apps to keep online, and toggle **Focus Mode** to pause every non-whitelisted app while gaming or streaming.

![App Data Manager in demo mode](docs/images/app-data-manager.png)

### Profiles and Automatic Return

![Profiles in demo mode](docs/images/v2-profiles.png)

### Usage and App Rules

![Usage in demo mode](docs/images/v2-traffic.png)

---

## Coming Soon: NetSwitcher for Android

An Android version of NetSwitcher is currently planned and in development. It will bring the same simple experience to Android phones by watching both your Wi-Fi and your mobile data at the same time, helping your phone stay on whichever connection delivers better speed and stability.

If you would like to follow progress, test early builds, or suggest ideas for the Android app, star or watch this repository or open a [Feature Request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

---

## Frequently Asked Questions

For adapter switching, proxy scope, startup, data allowances and crash recovery, see the [NetSwitcher 2 guide](docs/NetSwitcher-2.md).

---

## Open Source and Contributing

NetSwitcher is free and open source under the [MIT License](LICENSE). Anyone is welcome to read the code, report problems, suggest improvements, or contribute new features for Windows and the upcoming Android version.

To keep the project clean and dependable for everyday users, direct pushes and force pushes to `main` are blocked. Every change must come through a Pull Request, pass the automated test suite, and be reviewed and approved by `@Lionelapex` before merging. Please read [CONTRIBUTING.md](CONTRIBUTING.md) to get started, or open a [Bug Report](https://github.com/Lionelapex/net-switcher/issues/new?template=bug_report.md) or [Feature Request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

---

## Project Tree

```text
net-switcher/
├── main.py                              # App launcher for both desktop GUI and CLI
├── install_and_build.bat                # One-click script to install deps, build .exe, and add shortcuts
├── package_release.ps1                  # Packages downloads and checksums for GitHub Releases
├── build_exe.ps1                        # Builds standalone dist/NetSwitcher.exe using PyInstaller
├── install_shortcuts.ps1                # Creates Desktop and Start Menu shortcuts
├── run_as_admin.bat                     # Launches main.py directly with Administrator permission
├── build_icon.py                        # Generates assets/NetSwitcher.ico and PNG logos
├── requirements.txt                     # Python package requirements
├── CONTRIBUTING.md                      # Open-source contribution guide and review rules
├── LICENSE                              # MIT License
├── assets/
│   ├── NetSwitcher.ico                  # Multi-resolution Windows app icon
│   └── logo.png                         # App logo displayed inside the window
├── docs/
│   └── images/                          # README logo, app screenshots, and install guides
│       ├── logo.png
│       ├── app-overview.png
│       ├── app-proxy.png
│       ├── install-steps.png
│       └── modes-guide.png
├── net_switcher/
│   ├── adapters.py                      # Windows adapter discovery, priority switching, and system proxy
│   ├── app_control.py                   # Active app scanner, Windows Firewall pause/resume, and Focus Whitelist
│   ├── config.py                        # Saved user preferences (stored in AppData for the .exe)
│   ├── controller.py                    # Mode switching, Gaming Stability, and auto-failover logic
│   ├── gui.py                           # Desktop user interface and live visual charts
│   ├── monitor.py                       # TCP timing, jitter, failed checks and stability
│   ├── proxy.py                         # Local HTTP/HTTPS, SOCKS5, and per-app pinned proxy
│   ├── desktop.py                       # Tray, sign-in and instance controls
│   ├── diagnostics.py                   # User-initiated connectivity checks
│   ├── panels.py                        # Profile, allowance and rules UI
│   ├── state.py                         # Recovery journal and usage history
│   ├── traffic.py                       # Adaptive weights and app matching
│   ├── telemetry.py                     # Native Windows live Mbps speed reader
│   └── themes.py                        # Four built-in color themes
├── tests/
│   ├── test_app_control.py              # App Data Manager, Focus Mode, whitelist, and safety tests
│   ├── test_features.py                 # Policy, usage, recovery and loopback checks
│   ├── test_netswitcher_reliability.py  # Regression cases
│   └── test_net_switcher.py             # Automated unit and proxy integration tests
└── .github/
    ├── CODEOWNERS                       # Assigns @Lionelapex as required reviewer on all PRs
    ├── pull_request_template.md         # Contributor pull request checklist
    ├── ISSUE_TEMPLATE/
    │   ├── bug_report.md                # Bug report form
    │   └── feature_request.md           # Feature request form
    └── workflows/
        └── release.yml                  # Runs tests and builds NetSwitcher.exe automatically
```

---

## For Developers (Run or Build from Source)

If you want to modify the code or build your own copy from source on Windows 10 or 11 with Python 3.10 or newer, clone the repository and double-click `install_and_build.bat`. It installs the Python requirements, builds `dist\NetSwitcher.exe`, and creates Desktop and Start Menu shortcuts automatically.

You can also run the app directly from Python:

```powershell
git clone https://github.com/Lionelapex/net-switcher.git
cd net-switcher
pip install -r requirements.txt
python main.py
```

To preview the interface safely with simulated adapters without Administrator rights, run `python main.py --demo`. From an elevated terminal, mode commands keep monitoring until Ctrl+C restores the session. The default command restores any pending record immediately.

```powershell
python main.py status
python main.py mode gaming
python main.py mode ethernet
python main.py mode wifi --strategy strict
python main.py mode combined --policy sticky_host --weight 60 --system-proxy
python main.py mode default
```

To run the automated test suite:

```powershell
python -m pytest -v
```

## Publishing a Windows release

Merge the reviewed changes into main and tag the tested commit with a new version such as v2.0.1. Push the tag to GitHub. The [release workflow](https://github.com/Lionelapex/net-switcher/actions/workflows/release.yml) runs tests, builds the executable, and publishes the three downloads above. Tags with a suffix such as v2.1.0-rc.1 create prereleases. Branch builds and pull requests only produce workflow artifacts.

If an upload is interrupted, rerun the failed job to finish the draft. Published files are preserved on reruns. Use a new version tag to publish a changed executable.
