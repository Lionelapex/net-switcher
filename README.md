<div align="center">

<img src="docs/images/logo.png" alt="NetSwitcher logo" width="116" height="116" />

# NetSwitcher

**Use Ethernet and Wi-Fi together on Windows, and stay on the line that works best.**

Monitor both links, switch which one Windows prefers, share new connections across both, and pause background apps that eat your data.

[![Download NetSwitcher.exe](https://img.shields.io/badge/Download-NetSwitcher.exe-4F8CFF?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoMTF2MTFIMHpNMTMgMGgxMXYxMUgxM3pNMCAxM2gxMXYxMUgwek0xMyAxM2gxMXYxMUgxM3oiLz48L3N2Zz4%3D&logoColor=white)](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)
[![Website](https://img.shields.io/badge/Website-Guide_and_downloads-1E293B?style=for-the-badge&logo=githubpages&logoColor=white)](https://lionelapex.github.io/net-switcher/)

![Windows 10 and 11](https://img.shields.io/badge/Windows-10_and_11-5B9BFF?style=flat-square&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoMTF2MTFIMHpNMTMgMGgxMXYxMUgxM3pNMCAxM2gxMXYxMUgwek0xMyAxM2gxMXYxMUgxM3oiLz48L3N2Zz4%3D&logoColor=white)
![64-bit](https://img.shields.io/badge/Build-64--bit-334155?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![Android coming soon](https://img.shields.io/badge/Android-Coming_soon-4ADE80?style=flat-square&logo=android&logoColor=white)
[![MIT License](https://img.shields.io/badge/License-MIT-D4A054?style=flat-square)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/PRs-Welcome-38BDB0?style=flat-square)](CONTRIBUTING.md)

</div>

## Contents

1. [Features](#features)
2. [Download](#download)
3. [Getting started](#getting-started)
4. [Choosing a mode](#choosing-a-mode)
5. [Screenshots](#screenshots)
6. [Coming soon: Android](#coming-soon-android)
7. [Run or build from source](#run-or-build-from-source)
8. [Project structure](#project-structure)
9. [Contributing](#contributing)
10. [Publishing a release](#publishing-a-release)

## Features

| Feature | What it does |
| --- | --- |
| **Live monitoring** | Starts in monitoring mode and shows both links side by side, with live speed, connection times, jitter and failed checks. |
| **Preferred link** | Prefer Ethernet or Prefer Wi-Fi, with the other line kept ready as a backup under Fast Metric. |
| **Gaming Stability** | Compares recent connection times, jitter and failed checks, and moves to the steadier line automatically. |
| **Combined Links** | Shares new connections from proxy-aware apps across both lines through a local HTTP and SOCKS5 proxy. |
| **App Data Manager** | Shows which programs are using your internet and pauses any background app through Windows Firewall. |
| **Focus Mode** | Keeps only your whitelisted apps online, such as your game and voice chat, and pauses everything else. |
| **Profiles and rules** | Saved profiles, automatic return, app and website rules, per-link speed limits and data allowances. |
| **Diagnostics and history** | Connection checks you run yourself, a usage history, and tray controls. |
| **Safe recovery** | **Emergency restore** and **Restore all apps** undo everything at once. Closing the window also restores your settings. |

Read the [NetSwitcher 2 guide](docs/NetSwitcher-2.md) for limitations and full operating details.

## Download

| File | When to choose it |
| --- | --- |
| [**NetSwitcher.exe**](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe) | Run the app directly. No installer or Python needed. |
| [NetSwitcher-Windows-x64.zip](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher-Windows-x64.zip) | Get the app, the guide and the license together. |
| [SHA256SUMS.txt](https://github.com/Lionelapex/net-switcher/releases/latest/download/SHA256SUMS.txt) | Check your download against its SHA-256 checksum. |

All versions are on the [releases page](https://github.com/Lionelapex/net-switcher/releases). Under **Assets**, choose **NetSwitcher.exe**. The two **Source code** archives are for developers.

## Getting started

1. If an older version is running, restore its settings and close it.
2. Open **NetSwitcher.exe** and check the adapter names. Monitoring starts automatically.
3. Choose **Relaunch as Admin** before changing network priority.
4. Pick a mode from the table below.

> [!TIP]
> If a session was interrupted, open the app again as administrator and it will finish restoring your settings. The [setup and recovery guide](https://lionelapex.github.io/net-switcher/guide.html) covers every step.

## Choosing a mode

| If you want to... | Choose |
| --- | --- |
| Stay on whichever line is steadier for games and calls | **Gaming Stability** |
| Use one line and keep the other as a backup | **Prefer Ethernet** or **Prefer Wi-Fi** with **Fast Metric** |
| Use only one line, with no automatic backup | **Strict Disable** (turns the other adapter off) |
| Spread downloads and browsing across both lines | **Combined Links** |

> [!NOTE]
> Combined Links works with apps that use a proxy. A single download or stream still uses one line at a time.

## Screenshots

<table>
  <tr>
    <td width="50%"><b>Overview and live telemetry</b><br /><img src="docs/images/v2-overview.png" alt="Overview in demo mode" /></td>
    <td width="50%"><b>App Data Manager and Focus Mode</b><br /><img src="docs/images/app-data-manager.png" alt="App Data Manager in demo mode" /></td>
  </tr>
  <tr>
    <td width="50%"><b>Profiles and automatic return</b><br /><img src="docs/images/v2-profiles.png" alt="Profiles in demo mode" /></td>
    <td width="50%"><b>Usage and app rules</b><br /><img src="docs/images/v2-traffic.png" alt="Usage in demo mode" /></td>
  </tr>
</table>

## Coming soon: Android

An Android version is planned and in development. It will watch your Wi-Fi and mobile data at the same time and keep your phone on whichever connection is faster and steadier.

To follow progress, test early builds or suggest ideas, star or watch this repository, or open a [feature request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

## Run or build from source

You need Windows 10 or 11 and Python 3.10 or newer.

**Quickest way:** clone the repository and double-click `install_and_build.bat`. It installs the requirements, builds `dist\NetSwitcher.exe`, and adds Desktop and Start Menu shortcuts.

**Run with Python:**

```powershell
git clone https://github.com/Lionelapex/net-switcher.git
cd net-switcher
pip install -r requirements.txt
python main.py
```

**Preview safely:** `python main.py --demo` uses simulated adapters and needs no administrator rights.

**Command line:** run these from an administrator terminal. Mode commands keep monitoring until you press Ctrl+C, which restores the session. `mode default` restores any pending session straight away.

```powershell
python main.py status
python main.py mode gaming
python main.py mode ethernet
python main.py mode wifi --strategy strict
python main.py mode combined --policy sticky_host --weight 60 --system-proxy
python main.py mode default
```

**Tests:**

```powershell
python -m pytest -v
```

## Project structure

<details>
<summary><b>Show the folder tree</b></summary>

```text
net-switcher/
├── main.py                              # Starts the desktop app or the command line
├── install_and_build.bat                # Installs requirements, builds the .exe, adds shortcuts
├── build_exe.ps1                        # Builds dist/NetSwitcher.exe with PyInstaller
├── package_release.ps1                  # Packages downloads and checksums for releases
├── install_shortcuts.ps1                # Creates Desktop and Start Menu shortcuts
├── run_as_admin.bat                     # Runs main.py as administrator
├── build_icon.py                        # Generates the app icon and PNG logos
├── requirements.txt                     # Python requirements
├── CONTRIBUTING.md                      # How to contribute, and the review rules
├── LICENSE                              # MIT License
├── assets/                              # App icon and in-app logo
├── docs/
│   ├── NetSwitcher-2.md                 # Full user guide
│   ├── index.html, guide.html           # Download website and setup guide
│   └── images/                          # Logo and screenshots
├── net_switcher/
│   ├── adapters.py                      # Adapter discovery, priority switching, system proxy
│   ├── app_control.py                   # App scanner, firewall pause and resume, Focus whitelist
│   ├── config.py                        # Saved preferences (in AppData for the .exe)
│   ├── controller.py                    # Modes, Gaming Stability and automatic failover
│   ├── monitor.py                       # Connection timing, jitter, failed checks, stability
│   ├── proxy.py                         # Local HTTP, HTTPS and SOCKS5 proxy, per-app pinning
│   ├── traffic.py                       # Adaptive weights and app matching
│   ├── telemetry.py                     # Live Mbps reader using Windows counters
│   ├── state.py                         # Recovery journal and usage history
│   ├── diagnostics.py                   # Connection checks you start yourself
│   ├── gui.py                           # Desktop window and live charts
│   ├── panels.py                        # Profiles, allowances and rules screens
│   ├── desktop.py                       # Tray, sign-in and single-instance controls
│   └── themes.py                        # Four built-in colour themes
├── tests/                               # pytest suite for logic, proxy, recovery and safety
└── .github/
    ├── CODEOWNERS                       # Makes @Lionelapex the required reviewer
    ├── pull_request_template.md         # Pull request checklist
    ├── ISSUE_TEMPLATE/                  # Bug report and feature request forms
    └── workflows/release.yml            # Runs tests and builds NetSwitcher.exe
```

</details>

## Contributing

NetSwitcher is free and open source under the [MIT License](LICENSE). Bug fixes, features, design polish, documentation and Android work are all welcome.

Every change goes through a pull request, passes the automated tests, and is approved by `@Lionelapex` before merging. Start with [CONTRIBUTING.md](CONTRIBUTING.md), or open a [bug report](https://github.com/Lionelapex/net-switcher/issues/new?template=bug_report.md) or [feature request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

## Publishing a release

1. Merge the reviewed changes into `main`.
2. Tag the tested commit with a new version, such as `v2.1.2`, and push the tag.
3. The [release workflow](https://github.com/Lionelapex/net-switcher/actions/workflows/release.yml) runs the tests, builds the executable and publishes the three downloads.

Tags with a suffix, such as `v2.2.0-rc.1`, create prereleases. Branch builds and pull requests only produce workflow artifacts. If an upload is interrupted, rerun the failed job: files already published are kept. To publish a changed executable, use a new version tag.
