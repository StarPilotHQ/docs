---
title: ZeroG vehicle ports
description: Install an external vehicle port, check a Panda build and get back to the previous version.
---

# ZeroG vehicle ports

If you want to see how a port works, install the [2003 Dodge Intrepid](./zerog.md#yes-the-2003-dodge-intrepid). It shows up in Vehicle Settings and loads its own interface. It only runs in Dashcam Mode.

## Can I install a port we haven't added?

Yes. You can add a developer's repo yourself even if we haven't put it in Browse.

1. Park and connect directly to Galaxy on the comma's local network. Open **ZeroG → Sources**, pick GitHub or GitLab and enter the repo and branch.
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

## What if two modules change the same file?

If one changes the top of a file and another changes the bottom, you probably want both. ZeroG starts with the copy that came with StarPilot and tries to apply both edits. Identical edits only go in once. Two modules can even change different keys in the same JSON object.

If both set the same thing to different values, neither gets to win just because you installed it last. For a file conflict, send the developer the file name, both module versions and your StarPilot commit. Check the package details for any conflicts the developer already listed.

Every enabled vehicle port and System module goes into one build. ZeroG checks each car in that build. If two packages disagree about Dashcam Mode for the same car, or expect different Panda images for the same board, the install stops. A firmware change still has to match the developer's build for your hardware.

**Switch to Auto before removing your selected car's port.** Keep the comma powered while ZeroG rebuilds the remaining modules. If you just need everything off, use **Disable all modules** under **Installed**.

## What happens when StarPilot updates?

You don't need a new version of a module every time we push to testing. For System modules and external ports that use our Panda firmware, the comma tries to carry your installed version forward. If we both edited the same file, it'll try to keep both changes.

ZeroG builds and checks the new copy before StarPilot switches over. Leave the comma powered and stay parked. The first start checks the build again. If a trial fails after a software update, StarPilot won't start an old build on a different release. It can fall back to the new release with the modules off.

Both StarPilot versions need the automatic rebuild feature. If your module includes its own Panda firmware, it still needs a build for the exact StarPilot commit.

If you see **Incompatible with StarPilot**, you can stay on your current version. To update anyway, switch back to **Auto** in Vehicle Settings, open ZeroG, choose **Disable incompatible modules…**, review the list and confirm. Retry the update in Software. **If the only thing supporting your car was that port, you just disabled support for your car.**

## What if it won't start?

If a System module worked until the first drive and then said **Port files changed or are missing**, check for a StarPilot update. Older builds could unpack a driving or driver monitoring model into the module's folder. That changed the files ZeroG checks on startup. We moved that cache out of the build.

If ZeroG turned the module off, it stays off after the update. Review the package and enable it again under **ZeroG → Installed** while parked. If the warning comes back, leave the module off and let the developer know. The same warning can mean a file really did change.

Restart while parked. If the new build didn't finish starting, StarPilot checks the last working build and restores its modules and settings together. Anything you just added stays installed and off.

If the old build is damaged, needs a package you turned off or no longer matches your release, StarPilot falls back to the original vehicle software. It won't turn a port back on after you removed it. Check your vehicle selection before driving. If you're stuck at the logo or a traceback, [use Safe Mode](./zerog.md#stuck-at-the-logo-or-looking-at-a-traceback). That disables the modules and lets StarPilot use its own firmware again. An interrupted flash can still require hardware recovery.

## Making your own port

Keep each change small. Start from the StarPilot commit you're targeting, even if you already run several modules. If you copy files out of your running build, you can accidentally ship somebody else's changes too. [Here's how to test your module alongside another one](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#will-it-work-with-other-modules).

Fork the [example ZeroG repo](https://github.com/firestar5683/ZeroG). Keep the same folders you have in StarPilot under `files/`. Only include the files you changed. The [exporter and build instructions](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-about-an-actual-port-or-a-panda-change) walk through the base commit, the platform IDs and the Panda builds. Run `python3 catalog.py` and commit the updated `zerog.json` along with your port.

Put your switches in [your module's settings](./zerog.md#give-your-module-a-settings-section).

### Can I change one function?

Yes. You don't have to send us a PR asking us to put a hook there first.

If you picked **hook** in Studio, put your changes in `files/extension/hooks.py`. Studio already put the target in `extension.bindings` in `module.json`.

Writing a standalone hook by hand? Find the Python function or method you want to change. Add `hooks` to `module.json` and pair its full name with the name of your function in `files/hooks.py`. Set `experimental` to `true` or `false`. Leave out the StarPilot commit. Run `python3 catalog.py --starpilot ../StarPilot` and commit the updated `zerog.json` with your module.

Your function gets the next function in line, your [module settings](./zerog.md#give-your-module-a-settings-section) and the original arguments. By default, the last module installed gets called first. Call `next_call(*args, **kwargs)` once to keep the other module and the original working.

Say one part of your module uses a function we just added to testing. People on stable can still use the rest of it if their build supports Hooks API 2. Mark just that target `optional`. When their version catches up, ZeroG picks it up on the next build. If the whole module needs that function, leave it required. A missing required target stops the update.

Want somebody to be able to turn off just that part? Add a toggle to your module and put its ID in `when`. You can also set `priority` to control which module runs first. Higher numbers go first. Look under **Installed → your module → Hook order on next start** to see what'll happen.

Hooks API 2 also handles Python properties and async functions. Use `@get` or `@set` after the property name, or `@async` after the function name. [Check the exact syntax and release requirements](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#hooks-api-2).

If we change what a function does, you'll still need to test yours. A hook runs inside StarPilot and can affect every car. [Read the install warning](./zerog.md#what-am-i-agreeing-to-when-i-install-a-hook).

[How to write and test a hook](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#can-i-change-one-function) · [Instructions for your agent](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md#runtime-hooks)

### Can one module run two background processes?

Yes. Say you want to record something while you drive, do the math when you park and use the result on your next drive. That can all go in one module.

Open ZeroG Studio **on your computer**. Choose **+ New module → controller**, check **workers**, choose **Yes** or **No** under **Experimental?** and click **Create files**. If you already have a module, you can [add just the workers](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#can-one-module-run-two-background-processes).

- `worker_capture.py` runs while you're driving.
- `worker_process.py` runs while you're parked. It can pick up the last batch the first worker saved.
- `hooks.py` calls the stock controller until you change it. You can hook both the lateral controller factory and the longitudinal update in the same package.

We gave each part its own toggle. The starter measures how often the recorder runs. It doesn't change how your car drives.

Use `module_snapshot` to load a finished result at startup. If you need a new controller file and changes to your car's `carcontroller.py` too, put them in the [same port](#my-changes-are-in-a-few-different-folders). Test it in replay before you try it on a car.

[Worker limits and how to read the result](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#how-does-my-controller-get-the-result) · [Instructions for your agent](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md#managed-workers-and-controller-handoff)

### Can my UI follow my head?

Yes. In Studio, pick **New module → hook**, type `road.render` and check **Read head position and rotation**. Galaxy shows that request before you install the package.

Read `next_call.head_pose` in your hook. You get the position of your face in the picture and the angle of your head. You don't get the picture itself or a measurement of how far you are from the screen.

If the comma loses track of you, the value goes back to `None`. Put your layer back where it started. You can [try this in Replay](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#how-do-i-follow-head-movement) on your computer before you touch the comma.

### Can I plug in a radar?

Yes. Use the [radar decoder guide](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#can-i-add-a-radar-without-editing-cardpy). Put your decoder in `files/radar.py`. It gets timestamped CAN frames and the car's speed. Give it back the tracks for each completed scan. You don't have to patch `card.py` or build a whole copy of StarPilot.

Use **Radar API 2** if you need the CAN IDs seen at startup or want to show what's going on with the sensor. Add `--radar-api 2` when you create the decoder. Existing Radar API 1 modules still work.

Open **Galaxy → ZeroG → Installed** and select the module. **Last radar report** shows `searching`, `active`, `blocked` or `lost` and the reason if the developer supplied one. Tap **Refresh** to check again. With StarPilot longitudinal control, the driver gets the standard radar alerts.

Unplugging the sensor and getting a scan with no targets are two different things. Only return `[]` for a completed empty scan. A decoder crash or 200 ms without a fresh report raises a fault. StarPilot doesn't automatically switch to vision.

The decoder runs separately, only on the vehicles you list and only when StarPilot has no active factory radar. It can't set up a new bus through this interface. Use one decoder per vehicle. Bad tracks can affect braking and acceleration, so check the data against a recording and try it on the bench first.

### My code is already in a branch

Use the latest `catalog.py` from the example ZeroG repo. In a separate StarPilot checkout, fetch your branch and leave the StarPilot release you're building for checked out. Then run this from your ZeroG repo with your own module ID, branch and vehicle.

```sh
python3 catalog.py --starpilot ../StarPilot --system MODULE_ID --experimental true --from FEATURE_BRANCH --platform PLATFORM_ID
```

Choose `--experimental true` to show the **Experimental** label or `--experimental false` to leave it off. The command requires one of the two.

That grabs your committed changes, checks them against the release and puts the package in your catalog. Check the name, author and description before you push. They come from your last commit.

Leave off the platform for a UI change. If you're changing Panda, use the full build instructions below. Either way, test it on a parked comma before sharing it. [See what the command does](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#my-code-is-already-in-a-branch).

### My changes are in a few different folders

That's fine. You can keep them separate while you work on them. Run `pack-port` from the exact StarPilot version you're building for. Give it each source folder, your package info and the platforms you're adding. Your metadata file must include `"experimental": true` or `"experimental": false`. It puts everything in one module, figures out which original files you replaced and builds the Panda profiles you asked for.

[Here's the command and what goes in each folder.](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#put-the-port-together)

If you need a table or model file, keep it with the car code. You can include JSON, CSV and TOML. Check what the interface actually loads on startup. Try a vehicle you didn't change too. Disable the port and make sure both are back where they started.

### I changed more than the car folder

You can include `card.py`, `controlsd.py`, `plannerd.py`, `selfdrived.py` and new or existing Python modules directly under `openpilot/selfdrive/controls/lib/`. [Here's the full list of paths](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-changed-a-file-all-the-cars-use).

Keep the original folder structure. The exporter fills in `requires` with the original file IDs. Leave those alone. Put the platform check in your code so somebody moving their comma to a different car still gets the normal StarPilot behavior. Test both cars in replay.

### What if the change goes all the way from the UI to Panda?

You can put it in one package. Add `--system` to [the packing command](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-changed-half-of-starpilot). Send the files you changed. The comma already has the rest.

That covers the UI, messages, parameters, manager, services, shared libraries and vehicle code. If you changed Panda or a header it uses, include the profiles for the boards you tested. The launcher, updater, recovery code and Panda transport stay with StarPilot.

Only changing the UI? Keep `--system` and leave off `--platform` and `--dashcam`. You can include the images, icons and sounds your changes use. Give new sounds their own filenames. [Here's what goes where](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-if-i-only-changed-the-ui).

If you're exporting a whole branch, use `export` with `--runtime-only` and your choice of `--experimental true` or `--experimental false`. Check the list of tests, docs and development files it left in your repo. Run those yourself. A system package can be up to 32 MiB including pictures.

Run `stage` first, check the merged files and make sure manager still confirms startup. Run `python3 catalog.py --starpilot ../StarPilot` in your ZeroG repo with the path to the checkout you built against. A system package makes the whole catalog format 5, or 6 if it adds a new safety mode. Older versions of ZeroG won't load it.

Test a clean install. Disable it and restart. Check that StarPilot works both ways before you ask anybody else to try it.

### Can my module have its own buttons in Galaxy?

For switches, sliders and lists, [use the settings that come with ZeroG](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#where-do-the-toggles-go). They'll show up under your module's name.

If all you need is a card, a chart or a button, [start with a dashboard](./zerog.md#how-do-i-try-it-without-sending-everybody-ten-updates). You can include it in the same package as your port. Put `extension` next to `port` in `module.json`. The service and its assets go under `files/extension/`.

Pick the events your module actually uses. If it only needs to run every few seconds while you're parked, give it a timer and set `mode` to `parked`. You don't have to add another process to manager. Use the [radar interface](#can-i-plug-in-a-radar) for a decoder. The background service only gets occasional samples.

If a button needs to run Python, a system package can [handle its own requests](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#my-galaxy-page-needs-to-talk-to-python). Leave Galaxy's server alone. Put a regular `def handle(action, data)` in `openpilot/starpilot/galaxy/module_api.py` and return a dict.

From your ZeroG repo, run `python3 zerog.py test MODULE_ID` with `STARPILOT` set to your target checkout. If you forgot the second argument, you can catch it on your computer. The comma checks the function again when it builds your package. You'll still need to try the button. Once the new build starts, park and sign in directly on the local network.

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
