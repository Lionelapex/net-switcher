# Contributing to NetSwitcher

Thank you for helping improve NetSwitcher. Bug fixes, new features, design polish, documentation and work on the upcoming Android version are all welcome.

## Contents

1. [Review rules](#review-rules)
2. [Before you start](#before-you-start)
3. [Step by step](#step-by-step)
4. [Writing and design rules](#writing-and-design-rules)
5. [Pull request checklist](#pull-request-checklist)

## Review rules

To keep NetSwitcher safe for everyday users:

* Direct pushes and force pushes to `main` are turned off.
* Every change arrives as a pull request from your own fork or branch.
* Each pull request runs the automated tests and build.
* `@Lionelapex` reviews and approves every pull request before it is merged.

## Before you start

You need Windows 10 or 11, Python 3.10 or newer, and Git. Check the [open issues](https://github.com/Lionelapex/net-switcher/issues) first, so two people do not work on the same thing.

## Step by step

**1. Fork and clone the repository.**

```powershell
git clone https://github.com/<your-username>/net-switcher.git
cd net-switcher
```

**2. Create a branch for your change.**

```powershell
git checkout -b feature/my-improvement
```

**3. Install the requirements.**

```powershell
pip install -r requirements.txt
```

**4. Make your change and try it in Demo Mode.** Demo Mode uses simulated adapters, so your real Windows network settings are never touched.

```powershell
python main.py --demo
```

**5. Run the tests and make sure every one passes.**

```powershell
python -m pytest -v
```

**6. Commit and push your branch.**

```powershell
git add .
git commit -m "Describe your change clearly"
git push -u origin feature/my-improvement
```

**7. Open a pull request** against `main` on `Lionelapex/net-switcher` and fill in the checklist.

## Writing and design rules

* **Plain English.** Every label and description should make sense to someone who is not technical.
* **No em dashes or en dashes** in documentation or app text. Use a full stop, a comma or a colon instead.
* **Avoid jargon** unless there is no simpler word.
* **Always restore.** Closing the app or clicking **Emergency restore** must put Windows network and proxy settings back to normal.
* **Test your logic.** Add tests in `tests/` for any change to how the app behaves.

## Pull request checklist

* [ ] The change works in Demo Mode.
* [ ] `python -m pytest -v` passes.
* [ ] New behaviour has tests.
* [ ] Emergency restore still returns Windows to normal.
* [ ] Any new text is plain English, with no em or en dashes.
