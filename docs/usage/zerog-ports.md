---
title: ZeroG vehicle ports
description: Install an external vehicle port, check a Panda build and get back to the previous version.
---

# ZeroG vehicle ports

If you want to see how a port works, install the [2003 Dodge Intrepid](./zerog.md#yes-the-2003-dodge-intrepid). It shows up in Vehicle Settings and loads its own interface. It only runs in Dashcam Mode.

## Can I install a port we haven't added?

Yes. **Trusted Packages** is how we pick what shows up in Browse for everybody. You can add a developer's repo yourself.

1. Park and connect directly to Galaxy on the comma's local network. Open **ZeroG Store → Sources**, pick GitHub or GitLab and enter the repo and branch.
2. Open the package. Check who owns the repo, the exact version, the files they changed and which cars they actually tested. Anybody can put somebody else's name in the author field.
3. If you see **Track compatibility**, that's all the developer packaged. You can check for conflicts with an update. Nothing runs on your comma.
4. If you see **Install**, read the warnings before you confirm. An external port can run the developer's Python during installation and at startup. It can change how your car behaves. We can't vouch for it and you're responsible for what you install.

If a package requires **Konik**, select it in **Data & Connections** and reboot first. Switching back to comma connect disables that package on restart.

## Does it change anything on my other car?

It can. If Galaxy says **Replaces shared driving code for all vehicles**, those files load on every car you use with that comma. The list of supported vehicles doesn't keep the code from running on a different car. If you're moving the comma to another car and you're unsure, switch to **Auto**, disable the port and restart first.

## Does it change Panda?

On the Intrepid, no. **Rebuild Panda** builds the application that came with StarPilot and checks the port again.

If the developer added code that runs when Panda starts, Galaxy says **Changes Panda board startup**. It runs every time that firmware starts. The comma runs checks, builds the application from source and compares it with the hashes the developer published. If the build fails or the hashes don't match, your previous install stays put. A matching hash doesn't tell you whether the code is safe.

**Leave the vehicle off and keep the comma powered through the restart.** StarPilot checks the connected boards before writing firmware. If the port needs a build for another board or a different wake setting, the developer needs to include it.

## Why does it say full system access?

A port can change a lot more than your car. If you see **Full system access**, that package can change what runs when your comma starts, what gets uploaded and how it drives on every car you put it in.

**Only install it if you trust the repo owner.** Their code can run while it's building, before you ever restart. Rolling back won't undo an upload or bring back files it deleted.

Connect directly to Galaxy. Leave over 6 GiB free, stay parked and keep the comma powered. It builds a separate copy of StarPilot and checks it before you restart. If the build fails, your current install stays put.

## What happens when StarPilot updates?

An external port is built for one exact StarPilot commit. Even if the version number looks the same, a different commit needs a matching build.

If you see **Incompatible with StarPilot**, you can stay on your current version. To update anyway, switch back to **Auto** in Vehicle Settings, open ZeroG Store, choose **Disable incompatible modules…**, review the list and confirm. Retry the update in Software. **If the only thing supporting your car was that port, you just disabled support for your car.**

## What if it won't start?

Restart while parked. If the trial didn't finish, StarPilot tries the last working port or goes back to the original vehicle software. If you're stuck at the logo or a traceback, [use Safe Mode](./zerog.md#stuck-at-the-logo-or-looking-at-a-traceback). That disables the modules and lets StarPilot use its own firmware again. An interrupted flash can still require hardware recovery.

## Making your own port

Fork the [example ZeroG repo](https://github.com/firestar5683/ZeroG). Keep the same folders you have in StarPilot under `files/`. Only include the files you changed. The [exporter and build instructions](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-about-an-actual-port-or-a-panda-change) walk through the base commit, the platform IDs and the Panda builds. Run `python3 catalog.py` and commit the updated `zerog.json` along with your port.

Put your switches in [Settings → ZeroG](./zerog.md#give-your-module-a-settings-section).

### My changes are in a few different folders

That's fine. You can keep them separate while you work on them. Run `pack-port` from the exact StarPilot version you're building for. Give it each source folder, your package info and the platforms you're adding. It puts everything in one module, figures out which original files you replaced and builds the Panda profiles you asked for.

[Here's the command and what goes in each folder.](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#put-the-port-together)

If you need a table or model file, keep it with the car code. You can include JSON, CSV and TOML. Check what the interface actually loads on startup. Try a vehicle you didn't change too. Disable the port and make sure both are back where they started.

### I changed more than the car folder

You can include `card.py`, `controlsd.py`, `plannerd.py`, `selfdrived.py` and existing Python modules directly under `openpilot/selfdrive/controls/lib/`. [Here's the full list of paths](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-changed-a-file-all-the-cars-use).

Keep the original folder structure. The exporter fills in `requires` with the original file IDs. Leave those alone. Put the platform check in your code so somebody moving their comma to a different car still gets the normal StarPilot behavior. Test both cars in replay.

### What if the change goes all the way from the UI to Panda?

You can put it in one package. Add `--system` to [the packing command](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-changed-half-of-starpilot). Send the files you changed. The comma already has the rest.

That covers the UI, messages, parameters, manager, services, shared libraries and vehicle code. If you changed Panda or a header it uses, include the profiles for the boards you tested. The launcher, updater, recovery code and Panda transport stay with StarPilot.

Only changing the UI? Keep `--system` and leave off `--platform` and `--dashcam`. You can include the images, icons and sounds your changes use. Give new sounds their own filenames. [Here's what goes where](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-only-changed-the-ui). If you're just changing colors, use [StarBoard](./zerog.md#starboard) and skip the build.

If you're exporting a whole branch, add `--runtime-only` to `export`. Check the list of tests, docs and development files it left in your repo. Run those yourself. A system package can be up to 32 MiB including pictures.

Run `stage` first, check the merged files and make sure manager still confirms startup. Run `python3 catalog.py --starpilot ../StarPilot` in your ZeroG repo with the path to the checkout you built against. A system package makes the whole catalog format 5, or 6 if it adds a new safety mode. Older versions of ZeroG won't load it.

Test a clean install. Disable it and restart. Check that StarPilot works both ways before you ask anybody else to try it.

### Can my module have its own buttons in Galaxy?

For switches, sliders and lists, [use the settings that come with ZeroG](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#where-do-the-toggles-go). They'll show up under your module's name.

If a button needs to run Python, a system package can [handle its own requests](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#my-galaxy-page-needs-to-talk-to-python). Leave Galaxy's server alone. Once your package finishes starting, park and sign in directly on the local network to try it.

### My car needs a new safety mode

If you can use one StarPilot already has, use it. If you need a new one, check the number on the version you're building for. A number that was free six months ago might belong to another car now.

[Follow the new mode instructions](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-my-car-needs-a-new-panda-safety-mode). Include the new header, its tests and the updated car schema. Leave the shared Panda files alone. ZeroG registers the mode when it builds. It checks that the car selects the right ID, the mode starts disarmed and the tests pass. You'll still need to test the car.

A new mode uses catalog format 6. Older versions of ZeroG won't load anything in that catalog.

### Does every version of the car have to use the same bus?

No. If it depends on the hardware, [use the car's flags to select the bus](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-the-same-car-uses-two-different-buses). Check what happens when the flag is on, when it's off and when another flag rules that hardware out.

### I need something to run when Panda starts

You can add lines to the board initialization section of `panda/board/main.c`. Keep the existing lines in order. Leave the rest of the file alone. [Check where the additions go](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-can-i-change-at-panda-startup) before you build.

Run the firmware command in the guide and copy the results into `port.firmware`. Rebuild your catalog. A Python-only change can use `{}` for firmware if it works with the release image. Changes to board startup always need a matching build.

Before sharing a firmware change, test it on a bench you can recover. Check the board's signature before installation, after the new application starts and again after rollback. You should end up with the signature you started with.

### My files used to be in a different folder

Use the commit you started on. When ZeroG sees an older tree, it checks which folders moved under `openpilot/` and lists the new paths under `relocated`. If the file's been removed or we both changed the same lines, it'll stop and tell you where. Make your changes in the current version and try again.

### Why did my Panda build change when you only changed the UI?

The StarPilot commit is in the firmware. A new commit changes that file too. Rebuild against the version you want to support and check the new build. Don't copy the hash from your last release.

### Why did it merge but fail to build?

Two people can use the same message field number in different parts of a file. Git may be perfectly happy with that. The compiler won't be.

Run [the staging command](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#we-changed-more-than-one-thing-now-what) first. It puts your changes in a separate checkout and checks the Python and message changes. Use `build` on a disposable builder for a full compile. Read everything before you let it run.

`pack-port` checks what the device can actually install. If it stops, read the file list. Don't ship half a port just to get past it. If there's something ZeroG needs to support, [open a ticket in Discord](https://firestar.link/discord). Tell us what you're trying to do, which StarPilot version and commit you used, what went wrong and how we can reproduce it. Leave out private code and device info.

### Using an agent

To give your agent the module format, supported paths and test checklist, [point it here](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md).
