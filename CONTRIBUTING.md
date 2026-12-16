# Contributing to NetSwitcher

Thank you for taking the time to help improve NetSwitcher. Contributions of all kinds are welcome, including bug fixes, new features, visual polish, documentation improvements, and work toward the upcoming Android version.

## Review and Safety Policy

To keep NetSwitcher dependable and safe for everyday users, direct pushes and force pushes to `main` are disabled. Every change must be submitted through a Pull Request from your own fork or feature branch. Each Pull Request runs our automated test and build workflow and must be reviewed and approved by `@Lionelapex` before it can be merged.

## How to Contribute

1. Fork this repository on GitHub and clone your fork to your computer:
   ```powershell
   git clone https://github.com/<your-username>/net-switcher.git
   cd net-switcher
   ```
2. Create a new branch for your changes:
   ```powershell
   git checkout -b feature/my-improvement
   ```
3. Install the Python dependencies (Python 3.10 or newer):
   ```powershell
   pip install -r requirements.txt
   ```
4. Make your changes and preview the interface safely without modifying your real Windows adapters by running Demo Mode:
   ```powershell
   python main.py --demo
   ```
5. Run the automated test suite and verify that every test passes:
   ```powershell
   python -m pytest -v
   ```
6. Commit your changes and push your branch to your fork:
   ```powershell
   git add .
   git commit -m "Describe your change clearly"
   git push -u origin feature/my-improvement
   ```
7. Open a Pull Request targeting `Lionelapex/net-switcher` (`main`) and fill out the Pull Request checklist.

## Design Guidelines

Keep all user-facing labels and descriptions in plain, everyday English so non-technical users can understand every option immediately. Avoid em dashes, en dashes, and unnecessary technical jargon in documentation and UI copy. Always make sure that closing the app or clicking **Emergency restore** cleanly restores normal Windows network and proxy settings, and include tests in `tests/test_net_switcher.py` for logic changes.
