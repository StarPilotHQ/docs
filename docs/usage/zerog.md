---
title: ZeroG
description: Install a ZeroG module in Galaxy, try the Dodge Intrepid example, recover from a bad boot or publish your own module.
---

# ZeroG

If you asked me to make StarPilot play a sad trombone every time you engage, I'd probably tell you no.

So now you can add it without me.

## Should I make a PR or a ZeroG module?

If it makes stock StarPilot better for everyone, open a PR. If it’s an optional customization, ZeroG is another way to share it. A popular add-on can become a built-in feature, but ZeroG should never be a prerequisite for contributing.

New languages and translation fixes belong in StarPilot itself. Open a PR so everyone can use them without installing a module.

## Install a module

1. Park and open **ZeroG** in Galaxy. Tap a package to see what it changes.
2. Check **View source**. Look at who actually owns the repo and what files you're about to install. Anybody can put my name in the author field.
3. Tap **Install** and confirm you trust that owner and version. You can turn it off again under **Installed**. **Uninstall** removes your copy.

**I can't vouch for somebody else's code.** A module can be buggy or malicious. You're responsible for what you install on your comma. If you don't know who made it or what it does, leave it alone.

The packages on my [Trusted Packages list](https://github.com/StarPilotHQ/StarPilot/blob/testing/openpilot/starpilot/galaxy/trusted_packages.json) show up automatically alongside [mine](https://github.com/firestar5683/ZeroG). I pick individual versions. If I add somebody's theme, that doesn't give them permission to put everything else they make on your screen. Nothing installs itself.

## Somebody sent me their repo

Tap **Add source**, pick GitHub or GitLab and enter their username and branch. For example, `firestar5683/main` looks for a repo called `ZeroG` on my `main` branch. Mine's already there. If they named theirs something else, use `username/repo-name@branch`.

Tap **Find packages**, check the owner and add the source. Pick what you want from **Browse**. You can check a source you added for new versions under **Sources**, then open **Updates** to see what changed.

### Share one package

Open the package and tap **Share package**. Send the link or copy it. Whoever gets it can paste the whole thing into **Add source** in Galaxy. They get to look at the same version you did and decide if they want it. If the branch has moved and Galaxy can't find that copy, grab a new link.

### Try a beta

If a developer gives you `username/beta`, add it like any other source. Go back to **Browse** and turn on **Show betas**. If you already have the regular version installed, disable it before trying the beta from another branch. You can switch back the same way.

**Experimental** is a separate warning. Check the release notes before you try it. You'll have to confirm you're okay with the risk even if you've installed something else from that same developer.

## Yes, the 2003 Dodge Intrepid

I wanted an example you could actually install and find in the vehicle list. It registers a vehicle and loads its own interface. **It's Dashcam Mode only.** It won't detect an Intrepid, steer it or run cruise control.

1. Install **Dodge Intrepid Port** and restart the comma while parked. Give it a chance to finish checking the port.
2. Open **Vehicle Settings** and look for **Dodge Intrepid**. You can select it to try the example.
3. When you're done, switch back to **Auto** before you disable or uninstall the port. Restart again to go back to the vehicle software that came with StarPilot.

You can have one native port installed at a time. **Rebuild Panda** compiles the Panda application from your installed StarPilot release and checks the port again. It leaves the firmware on the board alone. A failed build keeps the previous install.

If a StarPilot update would break your port, the update stops. ZeroG shows you which module is in the way and why. You can stay on your current version or disable the affected modules and retry the update. If the port is your car's only support, disabling it takes that support away.

## Stuck at the logo or looking at a traceback?

**Park first.** On the error screen, tap **Safe Mode**, then **Disable & reboot**. You don't need Galaxy running to do this.

![StarPilot traceback with Safe Mode and Reboot on comma 3 and 3X](../assets/images/zerog/safe-mode.png)

![Disable and reboot confirmation on comma 4](../assets/images/zerog/confirm.png){ width="536" }

If the logo is still up after 90 seconds, StarPilot tries to open the recovery screen. If you can't tap anything, power cycle the comma while parked. When ZeroG sees the last startup never finished drawing the screen, it starts with every module disabled. This works once the StarPilot launcher has reached ZeroG. It can't fix a device that never boots that far.

Open **Galaxy → ZeroG → Exit Safe Mode**. Your downloads are still there and everything stays off. Check your vehicle selection, then turn things back on one at a time. Leave the one that broke startup off.

## Make your own module

Fork [my ZeroG repo](https://github.com/firestar5683/ZeroG). Pick the example closest to what you want and delete the other example folders from your fork. One folder per module, even if you have ten of them in the same repo.

For a sound, replace `modules/sad-trombone/files/engage.wav`, rename the folder and change the ID in `module.json` to match. Run `python3 catalog.py` from the top of the repo. Commit the files **and** the `zerog.json` it generates. Push, then add your own username in Galaxy and try it. Bump the version and rerun the script each time you change it.

[Here's the walkthrough with the file formats and examples](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md). If you're working on a car, look at [the four files in the Intrepid port](https://github.com/firestar5683/ZeroG/tree/main/modules/dodge-intrepid/files/opendbc_repo/opendbc/car). Keep the same folder structure you have in StarPilot. The exporter in the walkthrough records which versions of the original files you changed.

Want to let people try an update without replacing the one everybody else uses? Leave the working copy on `main` and put the test copy on `beta`. You can also mark an individual module with `"channel": "beta"`. Use `"experimental": true` if you need the extra warning on either channel. Put what might break in `notes`.

A source package can track compatibility. Running a native port takes a separate review. If you want yours to show up for everybody, send me the repo, branch, module name, version and what you tested. For a car, include the platform IDs and which years and trims you tried.

To instruct your agent on proper formatting for a ZeroG module, [point it here](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md).

> Build me a ZeroG module that replaces the engage sound with this WAV. Follow ZEROG_AGENT.md and give me a repo I can add in Galaxy.
