<div align="center">

<img src="docs/images/logo.png" alt="NetSwitcher Logo" width="116" height="116" />

# NetSwitcher

**Effortless control over two internet connections on Windows — switch between Ethernet, Wi-Fi / Mobile Hotspot, Gaming Stability, or Combined Mode in one click.**

[![Download Latest Windows EXE](https://img.shields.io/badge/⬇_Download_NetSwitcher.exe-Latest_Release-F59E0B?style=for-the-badge&logo=windows)](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)
[![All Releases](https://img.shields.io/badge/View_All_Releases-GitHub-1E293B?style=for-the-badge&logo=github)](https://github.com/Lionelapex/net-switcher/releases)

![Windows 10 / 11](https://img.shields.io/badge/Windows-10_%2F_11-38BDF8?style=flat-square)
![Android Coming Soon](https://img.shields.io/badge/Android-Coming_Soon-22C55E?style=flat-square&logo=android&logoColor=white)
![License: MIT](https://img.shields.io/badge/Open_Source-MIT_License-F59E0B?style=flat-square)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-FB7185?style=flat-square)](CONTRIBUTING.md)

</div>

---

## What Is NetSwitcher & How Does It Work? (Plain English)

Most people who have **two internet connections** on their computer—for example, a home **Ethernet cable** *plus* a **Wi-Fi network or phone LTE hotspot**—have no easy way to control which one Windows actually uses. If your main internet lags during a game, drops out during a call, or gets clogged by big downloads, you normally have to unplug cables or dig deep into Windows settings.

**NetSwitcher fixes that with one simple dashboard:**
* **One-Click Switching:** Choose **Ethernet Only** or **Wi-Fi / LTE Only** anytime—no unplugging cables and zero slowdown (you get 100% of your real internet speed).
* **Gaming Stability (Auto-Best):** Continuously checks ping, lag spikes (jitter), and packet loss on both connections in the background. It locks onto the steadiest connection automatically and switches to your backup if your main internet cuts out or starts dropping packets.
* **Share Both Connections (Combined Mode):** Lets you spread separate websites, downloads, or specific apps across both connections at the same time—for example, locking your browser/downloads onto Wi-Fi so your Ethernet cable stays 100% dedicated to streaming or gaming.
* **Live Speed Display:** Shows your real-time Download & Upload Mbps speeds and graphs for both connections right inside the app.
* **100% Reversible:** One click on **Reset Windows Defaults** restores everything back to normal Windows settings anytime.

---

## Table of Contents

1. [Quick Download (No Coding Needed)](#quick-download-no-coding-needed)
2. [3-Step Visual Installation Guide](#3-step-visual-installation-guide)
3. [Which Mode Should I Pick?](#which-mode-should-i-pick)
4. [App Screenshots](#app-screenshots)
5. [Coming Soon: NetSwitcher for Android](#coming-soon-netswitcher-for-android)
6. [Frequently Asked Questions (Plain English)](#frequently-asked-questions-plain-english)
7. [Open Source & Contributing](#open-source--contributing)
8. [Project Tree](#project-tree)
9. [For Developers (Run or Build from Source)](#for-developers-run-or-build-from-source)

---

## Quick Download (No Coding Needed)

> **Just want to use the app? You do NOT need Python, Git, or any technical tools.**

1. **[Click here to download `NetSwitcher.exe`](https://github.com/Lionelapex/net-switcher/releases/latest/download/NetSwitcher.exe)** *(or open the [**Releases**](https://github.com/Lionelapex/net-switcher/releases) page on the right side of GitHub and download `NetSwitcher.exe`)*.
2. Save `NetSwitcher.exe` anywhere convenient (like your **Desktop**).
3. Double-click **`NetSwitcher.exe`** to launch it!

---

## 3-Step Visual Installation Guide

![How to install NetSwitcher in 30 seconds](docs/images/install-steps.png)

### What to click on first launch
1. **If Windows SmartScreen appears** (*"Windows protected your PC"*):
   * Click **More info** → then click **Run anyway**. *(This appears on newly published free open-source `.exe` files that don't have a paid corporate signing certificate.)*
2. **When Windows asks for Administrator permission:**
   * Click **Yes**. NetSwitcher needs this permission so Windows allows it to switch your Ethernet and Wi-Fi priority.
3. **Pin to your Taskbar for easy access:**
   * While NetSwitcher is open, right-click its icon on your Windows Taskbar and select **Pin to taskbar**. Next time, just click it once to open!

---

## Which Mode Should I Pick?

![Quick guide to NetSwitcher's 4 routing modes](docs/images/modes-guide.png)

| Mode | Best For | Adds Latency? | Keeps Full Speed? |
| :--- | :--- | :---: | :---: |
| **Gaming Stability (Auto)** | Online gaming & calls — auto-picks lowest-lag, lowest-loss link with warm backup | No (`0 ms`) | Yes (full native speed) |
| **Ethernet Only** | Downloads, streaming & daily use over cable | No (`0 ms`) | Yes (full 1 Gbps+ NIC speed) |
| **Wi-Fi / LTE Only** | Switching cleanly onto Wi-Fi or mobile hotspot | No (`0 ms`) | Yes (full wireless speed) |
| **Combined Links** | Sharing separate websites, multi-part downloads, or locking specific apps to Wi-Fi vs. Ethernet | Local proxy | Splits across both links |

---

## App Screenshots

### Overview & Live Telemetry
Live animated signal flow, real-time Download/Upload Mbps speedometers, 45-second sparklines, ping/jitter/loss badges, plain-English setting descriptions, and 4 switchable color themes (**Obsidian Gold**, **Emerald Terminal**, **Crimson Carbon**, and **Titanium Light**):

![NetSwitcher Overview and Live Telemetry](docs/images/app-overview.png)

### Combined Proxy & App Splitting
Control how traffic splits between Ethernet and Wi-Fi, enable automatic browser routing, or copy dedicated local addresses to lock individual apps to a specific connection:

![NetSwitcher Combined Proxy and App Splitting](docs/images/app-proxy.png)

---

## Coming Soon: NetSwitcher for Android

> **Status: Planned / In Development**

An **Android version of NetSwitcher** is coming soon! It is being designed to bring the same clean, effortless dual-link control to your phone:
* **Smart Mobile Data + Wi-Fi Switching:** Keeps an eye on both your Wi-Fi and 4G/5G mobile data simultaneously so your phone stays on whichever connection has optimal speeds and lowest lag.
* **Automatic Backup Failover:** Instantly hands off to mobile data if your Wi-Fi signal weakens or stalls.
* **Per-App Routing & Live Telemetry:** Live ping, stability, and speed readouts with the same modern Obsidian-Gold console design.

Interested in helping build or beta-test the Android app? Star/Watch this repo or open a [Feature Request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md)!

---

## Frequently Asked Questions (Plain English)

<details>
<summary><b>Windows says "Windows protected your PC" — is this safe?</b></summary>

Yes! All of NetSwitcher's source code is 100% open and visible in this repository, and the official `NetSwitcher.exe` in [Releases](https://github.com/Lionelapex/net-switcher/releases) is built automatically by GitHub Actions directly from this code. Windows shows SmartScreen for independent open-source apps that don't have a paid corporate certificate—just click **More info → Run anyway**.
</details>

<details>
<summary><b>Why does NetSwitcher ask for Administrator permission?</b></summary>

Windows restricts regular apps from changing network adapter priority (interface metrics) or enabling/disabling Wi-Fi and Ethernet cards. Clicking **Yes** gives NetSwitcher permission to switch your active connection cleanly.
</details>

<details>
<summary><b>How do I undo everything if I stop using NetSwitcher?</b></summary>

Click **Reset Windows Defaults** in the bottom-left corner of the app. It re-enables both adapters, restores Windows automatic network priority, and restores your original Windows proxy settings.
</details>

<details>
<summary><b>If I pick Ethernet Only on a 1 Gbps connection, will I get my full speed?</b></summary>

Yes—100%. In **Ethernet Only**, **Wi-Fi Only**, and **Gaming Stability** modes, NetSwitcher stops its local proxy and routes traffic directly through Windows at full native hardware speed with zero slowdown.
</details>

<details>
<summary><b>Will Combined Mode double my Speedtest.net result?</b></summary>

Usually not on a single-connection speed test—Ethernet and Wi-Fi have two different public IP addresses, so any single stream (like one livestream or one game connection) stays on one link. **Combined Mode** shines when doing multiple things at once (multi-connection downloads, browsing while streaming, or locking background apps to Wi-Fi via `127.0.0.1:10811` so Ethernet stays 100% dedicated to your stream or game).
</details>

---

## Open Source & Contributing

NetSwitcher is **100% open source** under the [MIT License](LICENSE)—everyone is welcome to inspect the code, suggest features, report bugs, or contribute improvements (for Windows or the upcoming Android app)!

* Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for the full step-by-step guide.
* **Protected `main` branch:** All changes go through **Pull Requests**, must pass automated CI tests, and are reviewed by `@Lionelapex` before merging. No direct pushes or force-pushes are allowed.
* Found an issue or have an idea? Open a [Bug Report](https://github.com/Lionelapex/net-switcher/issues/new?template=bug_report.md) or [Feature Request](https://github.com/Lionelapex/net-switcher/issues/new?template=feature_request.md).

---

## Project Tree

```text
net-switcher/
├── main.py                              # App launcher (GUI + CLI)
├── install_and_build.bat                # 1-click source setup: installs deps, builds .exe & shortcuts
├── build_exe.ps1                        # Builds standalone dist/NetSwitcher.exe via PyInstaller
├── install_shortcuts.ps1                # Creates Desktop & Start Menu shortcuts
├── run_as_admin.bat                     # Launches main.py directly with Admin elevation
├── build_icon.py                        # Generates assets/NetSwitcher.ico & docs/images/logo.png
├── requirements.txt                     # Python dependencies
├── CONTRIBUTING.md                      # Open-source contribution guide & review rules
├── LICENSE                              # MIT License
├── assets/
│   └── NetSwitcher.ico                  # Multi-resolution Windows app icon
├── docs/
│   └── images/                          # README logo, screenshots & visual install guides
│       ├── logo.png
│       ├── app-overview.png
│       ├── app-proxy.png
│       ├── install-steps.png
│       └── modes-guide.png
├── net_switcher/
│   ├── adapters.py                      # Windows adapter discovery, metrics & system proxy helpers
│   ├── config.py                        # Persistent settings (AppData when packaged as .exe)
│   ├── controller.py                    # Mode switching, Gaming Stability & auto-failover logic
│   ├── gui.py                           # Bespoke multi-theme CustomTkinter desktop console
│   ├── monitor.py                       # Per-link ping, jitter, packet loss & stability scoring
│   ├── proxy.py                         # Local async HTTP/HTTPS, SOCKS5 & per-app pinned proxy
│   ├── telemetry.py                     # Native Windows iphlpapi.dll live Mbps reader
│   └── themes.py                        # 4 curated color palettes
├── tests/
│   └── test_net_switcher.py             # Unit & live proxy integration test suite
└── .github/
    ├── CODEOWNERS                       # Requires @Lionelapex review on all Pull Requests
    ├── pull_request_template.md         # Standard contributor PR checklist
    ├── ISSUE_TEMPLATE/
    │   ├── bug_report.md                # Bug report template
    │   └── feature_request.md           # Feature request template
    └── workflows/
        └── release.yml                  # Auto-tests & builds NetSwitcher.exe on PRs & Releases
```

---

## For Developers (Run or Build from Source)

### One-Click Build from Source (Windows 10 / 11, Python 3.10+)
Clone this repository and double-click **`install_and_build.bat`**—it installs dependencies, compiles `dist\NetSwitcher.exe`, and creates Desktop & Start Menu shortcuts automatically.

### Run Directly with Python
```powershell
git clone https://github.com/Lionelapex/net-switcher.git
cd net-switcher
pip install -r requirements.txt
python main.py
```
*(Tip: run `python main.py --demo` to preview the UI safely with simulated Ethernet/Wi-Fi adapters without Administrator rights.)*

### Command-Line Usage
```powershell
python main.py status
python main.py mode gaming
python main.py mode ethernet
python main.py mode wifi --strategy strict
python main.py mode combined --policy sticky_host --weight 60 --system-proxy
python main.py mode default
```

### Run Automated Tests
```powershell
pytest -v
```
