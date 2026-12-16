# NetSwitcher 2 for Windows

## First use

1. If the original app is open, choose **Reset Windows Defaults** in it, wait for the reset and then close it. This lets that copy restore the browser proxy it saved in memory.
2. Open **NetSwitcher.exe**. It opens in monitoring mode. Review the Ethernet and Wi-Fi adapter names on Overview.
3. Choose **Relaunch as Admin** to switch modes. Windows asks for approval. Choose a mode after the elevated window opens.
4. Use **To tray** to keep monitoring. Right-click the tray icon to switch modes or restore and quit. Closing the window restores the settings saved for this session.

If the old copy is still open, the new window permits monitoring and blocks switching. Click Refresh after closing the old version. Keep the executable in a stable location if you enable sign-in startup.

## Controls

| View | What to do |
| --- | --- |
| Overview & Telemetry | Watch measured upload and download rates. Choose different adapters while in monitoring mode. Use Fast Metric to keep a backup connected. Strict Disable turns the standby adapter off and disables automatic backup. |
| Combined Proxy & Apps | Choose Adaptive, Sticky by Host, Weighted Split or Round-Robin. Enable the Windows proxy for compatible browser traffic, or copy a loopback address to a proxy-aware app. |
| Profiles & Startup | Select Everyday, Gaming, Downloading or Streaming. Edit and save the preset or use Save and apply. Applying a preset selects Fast Metric and automatic backup. Sign-in starts monitoring without switching. |
| Usage & App Rules | Set a monthly wireless allowance, reset day from 1 to 28, and optional shared proxy speed limits. Select a program or domain, choose its route and save. |
| Diagnostics | Run router, TCP internet and Windows DNS checks. Review the system proxy and recent latency, jitter, and failed checks. A router can ignore pings while internet access works. |
| Connection History | Review the latest 1,000 timestamped events, including detected outages, recoveries, switches and minute-by-minute performance. Clear removes the local history of events. |

## How switching works

Direct modes change IPv4 priorities. A switch first tests the chosen path. Automatic backup switches after the configured number of consecutive failures and returns after the chosen primary has stayed healthy. Gaming responds to two consecutive failures, waits for repeated evidence before changing for quality, and uses the selected preference when the connections are close. Existing calls, downloads or games may need to reconnect after an address change.

The app compares TCP connection times to 1.1.1.1 and, if necessary, 8.8.8.8 on port 443. Jitter measures variation in those times. The failed check percentage describes up to ten recent connection attempts. It does not directly measure game server packet loss. Running Diagnostics also asks the system resolver for www.microsoft.com.

Combined mode distributes separate connections. One stream stays on one path. Adaptive uses observed throughput, remaining capacity estimates, open streams and recent quality. The percentage is a target for new connections, not a guaranteed share of bandwidth.

## Traffic rules and budgets

The local proxy supports IPv4 HTTP, HTTPS CONNECT and SOCKS5 TCP traffic. It does not intercept arbitrary programs, UDP games or VPN traffic. Direct Windows traffic and IPv6 can take other routes. An app must use a NetSwitcher proxy for routing and speed rules to apply.

Dedicated proxy ports take priority. For shared ports, the most specific domain suffix wins, then the local client executable name, then the shared policy. Apps that resolve a domain to an IP before connecting may require an app rule. Name detection is best effort. Use a dedicated port if the app must use one adapter. The proxy does not launch a program selected in the file picker.

Example rules, one per line

~~~text
app:browser.exe = wifi
host:example.com = ethernet
host:video.example.com = auto
~~~

The Wi-Fi allowance counts bytes uploaded and downloaded on the selected wireless adapter while monitoring runs, including other applications. It uses decimal GB. Resetting the counter or changing the cycle affects the current allowance. A warning appears at 80%. At 100% the app pauses wireless proxy traffic and prefers a working Ethernet connection when it controls routing. Counters are sampled and can overshoot. Direct apps can still use Wi-Fi. For a hard billing cap, use your provider's controls. Proxy speed limits are approximate, shared per link across both directions in Mbps. Zero removes a limit.

## Recovery and local files

**Emergency restore** restores the original adapter states, automatic or manual IPv4 priorities, and Windows browser proxy saved by this version. If a device is missing, reconnect it and retry. If an unexpected exit leaves a recovery record, reopen the app and approve elevation for recovery. The previous build had no recovery record, so this version cannot reconstruct settings lost in an earlier crash.

The packaged app keeps preferences in %APPDATA%\NetSwitcher\config-v2.json. It reads the previous config.json when no new preferences exist. History and counters use history.json. The temporary recovery.json is removed after successful restoration. Tray startup is off by default. Enabling it creates a per-user Windows sign-in entry that can be removed with the same toggle. No account or remote logging is involved.
