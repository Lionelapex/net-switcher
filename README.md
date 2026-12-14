# NetSwitcher

A modern Windows desktop & CLI utility for managing **dual internet connections (Ethernet + Wi-Fi / LTE)**—featuring **Gaming Stability Mode**, live hardware Mbps telemetry, automatic failover, local multi-link load balancing, and per-app interface pinning.

## Features

* **Gaming Stability Mode (Auto-Best):** Continuously measures latency, jitter, and packet loss on both Ethernet and Wi-Fi, automatically locking onto the steadiest direct link (zero proxy overhead, single consistent IP) with anti-flap protection so games don't bounce mid-match.
* **Ethernet Only / Wi-Fi Only Switching:**
  * **Fast Metric (default):** Instant switching via Windows IPv4 route priority while keeping the standby link warm.
  * **Strict Disable:** Completely disables the unselected adapter so open apps reconnect on the active link.
* **Live Hardware Speedometers & Sparklines:** Real-time Download / Upload Mbps and 45-second throughput graphs read directly from Windows (`iphlpapi.dll` `GetIfEntry2`) with zero overhead.
* **Combined Mode (Local Load Balancing & Per-App Pinning):**
  * Built-in pure-Python async proxy with **Sticky by Host**, **Weighted Split**, and **Round-Robin** policies:
    * Combined HTTP/HTTPS: `127.0.0.1:10808`
    * Combined SOCKS5: `127.0.0.1:10809`
    * Lock App → Ethernet Only: `127.0.0.1:10810`
    * Lock App → Wi-Fi / LTE Only: `127.0.0.1:10811`
  * Optional automatic Windows System Proxy toggle (safely backed up and restored on switch or exit).
* **4 Built-in Themes:** Obsidian Gold, Emerald Terminal, Crimson Carbon, and Titanium Light.
* **One-Click Reset:** Restores Windows automatic network metrics and proxy defaults anytime.

## Easy Installation (Windows 10 / 11)

### Option 1: One-Click Build & Desktop Shortcut
1. Make sure **Python 3.10+** is installed.
2. Clone or download this repository, then double-click **`install_and_build.bat`**.
3. Launch **NetSwitcher** from your Desktop or Start Menu shortcut *(right-click → Pin to taskbar if desired)*.

### Option 2: Run Directly from Python
```powershell
pip install -r requirements.txt
python main.py
```
*(Run from an elevated terminal or click **Relaunch as Admin** inside the app. Use `python main.py --demo` to preview the UI with simulated adapters.)*

### CLI Usage
```powershell
python main.py status
python main.py mode gaming
python main.py mode ethernet
python main.py mode wifi --strategy strict
python main.py mode combined --policy sticky_host --weight 60 --system-proxy
python main.py mode default
```

## Running Tests
```powershell
pytest -v
```

## License
MIT — see [LICENSE](LICENSE).
