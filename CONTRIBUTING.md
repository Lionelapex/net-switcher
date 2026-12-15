# Contributing to NetSwitcher

Thank you for wanting to help improve **NetSwitcher**! Contributions of all kinds—bug fixes, new features, UI improvements, documentation tweaks, and upcoming **Android** development—are very welcome.

## Review & Safety Policy
To keep NetSwitcher reliable and safe for everyday users:
* **No direct pushes or force-pushes to `main`.**
* **All changes must be submitted via a Pull Request (PR)** from a fork or feature branch.
* Every PR is automatically checked by our CI test & build workflow (`pytest` + Windows `.exe` build) and **must be reviewed and approved by `@Lionelapex`** before being merged.

## How to Contribute (Step-by-Step)

1. **Fork the repository** on GitHub and clone your fork locally:
   ```powershell
   git clone https://github.com/<your-username>/net-switcher.git
   cd net-switcher
   ```
2. **Create a new branch** for your change:
   ```powershell
   git checkout -b feature/my-improvement
   ```
3. **Install dependencies** (Python 3.10+):
   ```powershell
   pip install -r requirements.txt
   ```
4. **Make your changes** and test safely without touching your real Windows adapters using Demo Mode:
   ```powershell
   python main.py --demo
   ```
5. **Run the automated test suite** and verify everything passes:
   ```powershell
   pytest -v
   ```
6. **Commit and push** your branch to your fork:
   ```powershell
   git add .
   git commit -m "Describe what you changed clearly"
   git push -u origin feature/my-improvement
   ```
7. **Open a Pull Request** against `Lionelapex/net-switcher` (`main`) and fill out the PR checklist.

## Design Guidelines
* **Plain English first:** Any new button or setting should include a short, everyday-language explanation so non-technical users immediately understand what it does.
* **Safe by default:** Never leave a user's Windows routing or proxy settings stuck if the app closes unexpectedly—always ensure **Reset Windows Defaults** restores clean OS defaults.
* **Tests required:** Add or update tests in `tests/test_net_switcher.py` for logic changes.
