<div align="center">

<img src="docs/images/logo.png" alt="NetSwitcher Logo" width="116" height="116" />

# NetSwitcher

Switch between your Ethernet cable, Wi-Fi or mobile hotspot, Gaming Stability, or Combined mode on Windows with a single click.

[![Download Latest Windows EXE](https://img.shields.io/badge/Download_NetSwitcher.exe-Latest_Release-4F8CFF?style=for-the-badge&logo=windows)](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)
[![All Releases](https://img.shields.io/badge/View_All_Releases-GitHub-1E293B?style=for-the-badge&logo=github)](https://github.com/Lionelapex/net-switcher/releases)

![Windows 10 / 11](https://img.shields.io/badge/Windows-10_%2F_11-5B9BFF?style=flat-square)
![Android Coming Soon](https://img.shields.io/badge/Android-Coming_Soon-4ADE80?style=flat-square&logo=android&logoColor=white)
![License: MIT](https://img.shields.io/badge/Open_Source-MIT_License-D4A054?style=flat-square)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-38BDB0?style=flat-square)](CONTRIBUTING.md)

</div>

---

## What Is NetSwitcher and How Does It Work?

Many people have two internet connections available on their Windows computer at the same time, such as a wired Ethernet cable at home along with a Wi-Fi network or a phone hotspot. Normally, Windows decides on its own which connection to use, and there is no simple button to switch between them. If your main connection starts lagging during a game, drops out during a call, or gets slowed down by large downloads, you usually have to unplug cables or dig through confusing Windows network menus.

NetSwitcher puts both of your internet connections into one clean desktop window so you can control them effortlessly. When you pick **Ethernet Only** or **Wi-Fi / LTE Only**, NetSwitcher tells Windows directly which connection should be your main one, so you get your full internet speed with no slowdown and no need to unplug anything. When you pick **Gaming Stability**, the app quietly watches both connections in the background, measures lag and dropped data, and automatically keeps you on whichever connection is steadiest. If your main internet goes down, it switches you over to your backup connection automatically.

If you want to use both connections at the same time, **Combined Links** starts a small local router on your computer that spreads different websites, downloads, or apps across both Ethernet and Wi-Fi. For example, you can send web browsing and background downloads over Wi-Fi while keeping your Ethernet cable completely free for streaming or gaming. You can also watch live download and upload speeds on built-in graphs, and if you ever want to go back to normal, clicking **Reset Windows Defaults** puts every Windows setting back the way it was.

---

## Table of Contents

1. [Quick Download (No Technical Setup Needed)](#quick-download-no-technical-setup-needed)
2. [3-Step Visual Installation Guide](#3-step-visual-installation-guide)
3. [Which Mode Should I Pick?](#which-mode-should-i-pick)
4. [App Screenshots](#app-screenshots)
5. [Coming Soon: NetSwitcher for Android](#coming-soon-netswitcher-for-android)
6. [Frequently Asked Questions](#frequently-asked-questions)
7. [Open Source and Contributing](#open-source-and-contributing)
8. [Project Tree](#project-tree)
9. [For Developers (Run or Build from Source)](#for-developers-run-or-build-from-source)

---

## Quick Download (No Technical Setup Needed)

If you just want to use the app on your Windows computer, you do not need Python, Git, or any coding tools. Click the download link below to save `NetSwitcher.exe` directly to your computer, move it to your Desktop if you like, and double-click it to open.

1. **[Download NetSwitcher.exe (Latest Release)](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)** or open the [Releases page](https://github.com/Lionelapex/net-switcher/releases) to view all versions.
2. Save `NetSwitcher.exe` to your Desktop or Downloads folder.
3. Double-click `NetSwitcher.exe` to launch the app.

---

## 3-Step Visual Installation Guide

![How to install NetSwitcher in 30 seconds](docs/images/install-steps.png)

The first time you open `NetSwitcher.exe`, Windows may show a blue protection box that says "Windows protected your PC". This is completely normal for free open-source apps that have not purchased an expensive commercial Microsoft certificate. Simply click **More info** and then click **Run anyway**.

Next, Windows will ask if you want to allow the app to make changes to your device. Click **Yes**. NetSwitcher needs this permission because Windows only allows administrator apps to switch which network connection is active. Once the app opens, right-click its icon on your Windows Taskbar and choose **Pin to taskbar** so you can launch it with a single click anytime.

---

## Which Mode Should I Pick?

![Quick guide to NetSwitcher modes](docs/images/modes-guide.png)

**Gaming Stability** is the best choice if you play online games or join video calls. It automatically picks whichever connection has the lowest lag and fewest dropped packets, sends your traffic straight through Windows with no extra delay, and keeps your second connection ready as an automatic backup.

**Ethernet Only** sends all of your internet traffic straight through your cable at full speed, including 1 Gbps connections and faster. **Wi-Fi / LTE Only** switches cleanly to your wireless network or mobile hotspot. **Combined Links** lets you share traffic across both connections at the same time, either automatically for your web browsers or by locking specific apps to Ethernet or Wi-Fi.

---

## App Screenshots

### Overview and Live Telemetry

The main screen shows a live visual diagram of where your internet traffic is flowing, real-time download and upload speeds, live graphs for both connections, plain-English explanations under every setting, and four built-in themes (**Graphite Pro**, **Obsidian Brass**, **Nordic Slate**, and **Studio Light**).

![NetSwitcher Overview and Live Telemetry](docs/images/app-overview.png)

### Combined Proxy and App Splitting

The Combined Proxy view lets you decide how websites and downloads are divided between Ethernet and Wi-Fi, adjust the percentage split with a slider, turn on automatic browser routing, and copy ready-to-use local addresses for locking specific apps to one connection.

![NetSwitcher Combined Proxy and App Splitting](docs/images/app-proxy.png)

---

## Coming Soon: NetSwitcher for Android

An Android version of NetSwitcher is currently planned and in development. It will bring the same simple experience to Android phones by watching both your Wi-Fi and your mobile data at the same time, helping your phone stay on whichever connection delivers better speed and stability.

If you would like to follow progress, test early builds, or suggest ideas for the Android app, star or watch this repository or open a [Feature Request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

---

## Frequently Asked Questions

<details>
<summary><b>Windows says "Windows protected your PC". Is this app safe?</b></summary>

Yes. All of NetSwitcher's source code is completely open for anyone to read right here on GitHub, and the downloadable `NetSwitcher.exe` in [Releases](https://github.com/Lionelapex/net-switcher/releases) is built automatically by GitHub directly from this code. Windows displays that warning for independent free apps that do not pay for a corporate signing certificate. Click **More info** and then **Run anyway** to open it.
</details>

<details>
<summary><b>Why does NetSwitcher ask for Administrator permission?</b></summary>

Windows blocks regular apps from changing which network connection has priority or turning Wi-Fi and Ethernet adapters on and off. Clicking **Yes** gives NetSwitcher permission to switch your active connection properly.
</details>

<details>
<summary><b>How do I undo everything if I stop using the app?</b></summary>

Click **Reset Windows Defaults** at the bottom-left corner of the window. It turns both network adapters back on, restores automatic Windows network priority, and restores your original Windows browser proxy settings.
</details>

<details>
<summary><b>If I pick Ethernet Only on a fast 1 Gbps line, will I get my full speed?</b></summary>

Yes. In **Ethernet Only**, **Wi-Fi / LTE Only**, and **Gaming Stability** modes, NetSwitcher turns off its local proxy and routes your traffic directly through Windows at full native hardware speed with zero slowdown.
</details>

<details>
<summary><b>Will Combined Mode double my speed test number?</b></summary>

Usually not on a single-connection speed test. Because your Ethernet and Wi-Fi connections have two separate internet addresses, any single stream (like one livestream or one game match) stays on one connection. Combined Mode helps most when you are doing several things at once, such as downloading multiple files, browsing while streaming, or locking background apps to Wi-Fi so your Ethernet cable stays completely clear.
</details>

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
│   ├── config.py                        # Saved user preferences (stored in AppData for the .exe)
│   ├── controller.py                    # Mode switching, Gaming Stability, and auto-failover logic
│   ├── gui.py                           # Desktop user interface and live visual charts
│   ├── monitor.py                       # Per-link ping, jitter, packet loss, and stability checks
│   ├── proxy.py                         # Local HTTP/HTTPS, SOCKS5, and per-app pinned proxy
│   ├── telemetry.py                     # Native Windows live Mbps speed reader
│   └── themes.py                        # Four built-in color themes
├── tests/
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

To preview the interface safely with simulated adapters without Administrator rights, run `python main.py --demo`. You can also control modes from the command line:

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
pytest -v
```
