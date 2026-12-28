---
title: ZeroG vehicle ports
description: How to install the Dodge Intrepid Port, check compatibility and get back to your previous version.
---

# ZeroG vehicle ports

The [2003 Dodge Intrepid](./zerog.md#yes-the-2003-dodge-intrepid) is the example in ZeroG Store. It registers a vehicle and loads its own interface. It only runs in Dashcam Mode.

| What Galaxy offers | What it does today |
| --- | --- |
| **Track compatibility** | Checks the files a source package depends on. None of the fork's code runs. |
| **Install** on an approved port | Stages the vehicle files, checks them and tries the port on restart. If startup never finishes, the next start goes back to the last working copy. |
| **Rebuild Panda** | Compiles the release application and checks the port again. The board keeps its current firmware. |

**Trusted Packages** is how we pick what everybody sees in Browse. Right now, running a native port also requires a separate approval for that version. Adding a repo yourself doesn't skip it.

## Will a StarPilot update break my port?

If the updater reports **Incompatible with StarPilot**, open ZeroG Store and check the module and files it lists. You can stay on the current version. If you choose **Disable incompatible modules…**, review the list, confirm and retry the update. **If that port is the only reason StarPilot supports your car, disabling it removes that support.**

## Turning a fork into a module

Start with the [example ZeroG repo](https://github.com/firestar5683/ZeroG). Keep the same folder structure under `modules/your-port/files/` as the files you changed in StarPilot. Start from a known StarPilot commit. Include only the changes needed for that car. Use the [source exporter](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md) to record the base and file versions.

Today the [native installer](https://github.com/StarPilotHQ/StarPilot/blob/testing/openpilot/starpilot/software/zerog_native.py) handles a limited set of Python, TOML and DBC files. If your fork touches the car controller, Panda, compiled code or shared settings, check every path. A clean patch can still depend on an old version of a file.

If you need switches for your port, keep them in [its own section under Settings → ZeroG](./zerog.md#give-your-module-a-settings-section). If startup fails, [use Safe Mode](./zerog.md#stuck-at-the-logo-or-looking-at-a-traceback) to disable modules.
