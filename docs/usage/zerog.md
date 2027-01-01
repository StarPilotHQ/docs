---
title: ZeroG
description: Install a ZeroG module in Galaxy, recover from a bad boot or publish your own module.
---

# ZeroG

If you asked us to make StarPilot play a sad trombone every time you engage, we'd probably tell you no.

So now you can add it without us.

**Making a module?** [Run ZeroG Studio on your computer](#can-i-build-it-on-my-computer). You only need the comma when you're ready to [test on the device](#test-it-on-your-comma).

## Should I make a PR or a ZeroG module?

If it makes stock StarPilot better for everyone, open a PR. If it’s an optional customization, ZeroG is another way to share it. A popular add-on can become a built-in feature, but ZeroG should never be a prerequisite for contributing.

New languages and translation fixes belong in StarPilot itself. Open a PR so everyone can use them without installing a module.

## Install a module

ZeroG is free. You can browse and install modules right from Galaxy.

1. Park and open **ZeroG** in Galaxy. Tap a package to see what it changes.
2. Check **View source**. Look at who actually owns the repo and what files you're about to install. Anybody can put someone else's name in the author field.
3. Tap **Install** and confirm you trust that owner and version. You can turn it off again under **Installed**. **Uninstall** removes your copy.

Installing a few things? Tap **Add to queue** on each one. Tap the count to see the list or take one back out. **Review changes** shows what will be installed, including anything those packages need. Check the owner and version of each one before tapping **Apply changes**. If a repo changed while you were looking, check that package again.

**We can't vouch for somebody else's code.** A module can be buggy or malicious. You're responsible for what you install on your comma. If you don't know who made it or what it does, leave it alone.

We approve one version of one package at a time. If we approve your theme, that doesn't put the rest of your repo in **Browse**. Nothing installs itself.

## How do I find something in Browse?

Tap a category in **ZeroG → Browse**. On a phone, tap **More** to see the rest. If you're looking for something for your car, try **Vehicle Specific**. That includes individual features as well as full vehicle ports.

You can still search or narrow it down to one repo. The numbers change as you filter. Tap **All** to keep your search and drop the category, or **Clear filters** to start over.

Making a module? Pick up to three categories in **Studio → Manifest → Browse categories**. Leave it blank and ZeroG will sort it for you. If you've already published a module, you don't have to update it just to show up here.

[Choose categories in module.json](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#where-should-my-package-show-up)

## How do I get my package listed in Browse?

Want everybody to see it in **Browse** without having to add your repo? [Open a ticket in Discord](https://firestar.link/discord) and ask us to review it.

**Turn on Issues in your GitHub or GitLab repo.** That’s where **Report a problem** sends people. If you forked the example repo, check that your own Issues page opens when you’re signed out. You don’t need to give us your Discord username or change your manifest.

Run `python3 catalog.py --check --featured --only ID` from your repo with your module ID. It checks the public issue tracker on `origin`. If you publish somewhere else, add `--repo` followed by the repo’s HTTPS URL.

Prefer Discord? If you keep Issues off, we need a public Discord username before we can feature your package. Enter it without the @ in **Studio → Manifest** or set `discord` in `module.json`. Run `python3 catalog.py` and commit both files. If you just turned on Issues, refresh your source in Galaxy. No new package version needed.

Tap **Share package** and drop the link in the ticket. Tell us what it does, which version you want us to look at and what you tested it on. If it's a port, include the year, make, model, trim and hardware. We’ll check that users can reach you before we list it.

We check featured packages for signs of malicious code before listing them. Developers can publish updates after that. Check the owner and the changes before you install. StarPilot isn’t responsible for what a third-party module does.

## Module settings

Open **Galaxy → ZeroG → Installed** and tap **Settings** on the module's card. You'll only see that button if the module has something you can change.

Make changes while parked. If it's a vehicle port, restart the comma to apply them. Disabling a module keeps your settings. Uninstalling it clears them. If you’re just tracking someone’s source, there's nothing running to configure.

## Can I run a module from my steering wheel?

If the author gave it a shortcut, yes. Install the module, enable it and restart if prompted. Then, while parked, open **Wheel Controls** in Galaxy.

1. Tap **Set up** under **Quick Select**.
2. Pick a slot, open **Control** and look under **ZeroG**. Choose the action and turn on **Enabled**.
3. Go back and assign that Quick Select number to a button. If you used slot 2, pick **Quick Select 2**.

Leave **Show onroad** off if you only want the button. You can put a different shortcut on a long press if your car has that option. Changing a slot changes every button assigned to it.

On a supported Tesla, pick the shortcut directly on the right scroll wheel's nudge or hold. The car's fixed controls stay assigned.

If you don't see the action, check that the module and its service are enabled. A button that only works while parked in Galaxy won't show up here.

## Can I save my setup before I try something?

Park, connect directly to Galaxy and open **ZeroG → Installed → Saved setups & recovery**. Give your setup a name and tap **Save setup**. If you decide you liked it better yesterday, tap **Restore** next to the one you want.

We keep five recent restore points. You can also keep eight named setups. **Clear history** leaves the named ones alone. To delete one of those, tap **Remove** next to its name.

Restoring brings back the modules and their regular settings. It doesn't rewind StarPilot or undo changes a module made to other files. Add any missing sources again. ZeroG checks the saved packages against your current version and rebuilds what it needs. Restore points leave private fields alone. If you cleared a password or uninstalled the module, restoring a setup won't bring that password back.

### How do I figure out which one broke it?

If you can get into Galaxy, save your setup first. Tap **Troubleshoot** to see which modules ZeroG can turn off together. It leaves the vehicle stack and the packages it needs alone. Confirm, restart if prompted and try the same thing again. If the problem went away, restore your setup and check the group you just turned off. If you still have the problem, try the next group.

Can't get past the boot logo? Use [Safe Mode](#stuck-at-the-logo-or-looking-at-a-traceback).

### Can I send somebody my setup?

Tap **Share public packages**. They can paste the list into **Add source**. They'll need the same sources and package versions before they can review it. The list leaves out disabled modules, private repos, development uploads and all of your settings.

## Where did the rest of the module go?

Open **ZeroG → Installed** and tap the module. If it has a page of its own, you'll see it there. A module can also put a card on Home, in Navigation, in StarPort, on the models page or in Software. Tap **Open** on a card to see what's behind it. Buttons that run an action only work while parked.

**Settings** on the module's card still takes you straight to its switches. If your comma starts getting slow, open **Module activity** on its detail page. You'll see whether the background job is running, how much CPU and memory it's used and how long its slowest call took. Those numbers cover the job itself. Code running inside a different StarPilot process counts toward that process.

If a worker stops, open **Module activity** while connected directly to your comma. When there's an error, you'll see the last few lines there. Read them before posting a screenshot. A module can print private information.

## Can I resize a ZeroG card?

Open **Galaxy → Colors & Layout** and pick the card under **Edit**. A round card has one size slider. For a rectangle, change the width and height or drag the corner. Save it. Big and Small keep their own sizes and positions.

Want it on the car screen too? Open the **StarPort** layout, pick the card and check **Show on StarPort**. Move it where you want it and save. It starts off, even if you already have the card on your comma. Keep it clear of other widgets. Alerts and prompts take priority.

## Which version of ZeroG do I have?

Open **Galaxy → ZeroG**. The number next to ZeroG is the version on your comma. Under **Sources** you can see both versions, for example **ZeroG v1.0.0 · StarPilot 7.1.5**. The number on a package belongs to that package.

If a module needs a newer ZeroG, update StarPilot, then tap **Check all sources**. The other packages in the repo are still available.

**Tested on** tells you which StarPilot versions the author tried. You can try another version. If a required hook is missing, ZeroG stops the install. Already up to date? Send that error to the author.

## Somebody sent me their repo

Tap **Add source** and pick GitHub or GitLab. Paste the link or type `owner/repo`. For the example repo, that's `firestar5683/ZeroG`. Galaxy uses the repo's default branch.

If they want you to try a specific branch, use `owner/repo@branch`. A username by itself opens that person's `ZeroG` repo. The old `username/branch` shortcut still works for public repos unless they also have a repo with that name. In that case use `username/ZeroG@branch`.

Tap **Find packages**, check the owner and add the source. Pick what you want from **Browse**. Search by name, author or vehicle. If you've added a bunch of repos, narrow it down by source or package type.

### Can I use a private repo?

Yes. If you're just trying something with a few people, give them read access to the repo. Everybody uses their own token. **Don't send them yours.**

1. Park and connect directly to Galaxy. Local Galaxy uses HTTP. Use your own hotspot or a secure tunnel. Stay off shared Wi-Fi.
2. In **ZeroG → Sources**, pick GitHub or GitLab and enter `owner/repo` or `owner/repo@branch`. Check **Private repository**.
3. Put a short-lived token in the token field. On GitHub, select just that repo and give it read access to **Contents**. On GitLab, use `read_api`. A project token keeps access to one project.
4. Tap **Find packages** and check the owner. Installing a private module gives it the same access to your comma as a public one.

Galaxy keeps the token in memory for that session, up to 30 minutes. Tap **Forget token** to drop it sooner. To revoke it everywhere, do that on GitHub or GitLab.

Your catalog and installed files stay on the comma. Anyone who can use Galaxy on that device can see the listing. **Check all sources** skips private repos until you **Reconnect** in Sources. You don't have to reinstall anything. **Share package** is off for private sources.

### Check for updates

When you open ZeroG while parked, Galaxy checks the list of featured packages if it's been at least an hour since the last check. If your build supports the online catalog, new packages show up without a StarPilot update. If you're offline, you can still browse the last list you saved.

Want to check right now? Tap **Updates → Check all sources**. That checks our list and any repos you've added. Pick the updates you want to install. If a repo didn't respond, you can retry it under **Sources**.

You can review the eligible updates together. If you're skipping one, open the ones you want and add them to the queue. Modules you turned off stay out of the group update.

We can feature a whole repo or just one package. A **Trusted package** badge applies to the specific version we reviewed. Seeing a package in Browse by itself doesn't mean we've reviewed that version.

If a package comes off our list, it doesn't uninstall itself. You can still turn it off or remove it under **Installed**.

### Share one package

Open the package and tap **Share package**. Send the link or copy it. Whoever gets it can paste the whole thing into **Add source** in Galaxy. They get to look at the same version you did and decide if they want it. If the branch has moved and Galaxy can't find that copy, grab a new link.

### Try another branch

Every package from the sources you’ve added shows up in **Browse**. Adding another branch won’t change what’s installed.

Want to try a developer’s testing branch? Tap **Add source** and enter `owner/repo@testing`, using the branch name they gave you. If you have both branches in Galaxy, open the package and pick the branch and version you want. Check the branch on the review screen before installing.

If you already have the regular copy installed, disable it first. To switch back, disable the test copy and enable the regular one. Each branch keeps its own settings.

Every developer has to tell us whether their package is experimental. We show **Experimental** when they choose yes. Check the release notes either way. Galaxy still tells you what the package can access before you install it.

## What does “Author tested on” mean?

If it says **Author tested on StarPilot 7.1.5**, that's the version the developer tried. It might work just fine on the version you're running.

If yours isn't on the list, you'll get a heads-up when you tap **Install**. You can still try it. If the developer didn't list any versions, there's no extra message. ZeroG still checks for conflicts, and a native port still needs the right build.

## Do I need a new package every time StarPilot updates?

Usually no. ZeroG tries the module you already have against the new release. If it needs to rebuild, stay parked and give it time. [Here's what happens if the build fails or the module changes Panda](./zerog-ports.md#what-happens-when-starpilot-updates).

## What am I agreeing to when I install a hook?

Open the package and look at the list of functions it changes. A hook runs inside StarPilot. It can read your data and change how the car behaves. The list tells you where the code runs. It doesn't limit what the code can do. Check `files/hooks.py` and make sure you trust the repo owner before installing it.

If two modules change the same function, open either one under **Installed** and look at **Hook order on next start**. The first one in line gets the call. If it handles the whole thing itself, the next one never gets called. Turn the first one off and restart to try the other one by itself.

**Off** means the module or its switch is off. **Unavailable on this release** means an optional part doesn't exist on your version of StarPilot. ZeroG checks again when you update.

If something's acting up, go to **ZeroG → Installed**, disable the module and restart while parked. If you can't get past the logo, [use Safe Mode](#stuck-at-the-logo-or-looking-at-a-traceback).

## Can I install more than one System module?

Yes. You can leave your vehicle port installed and add a System module. If you have two that change the same file, try it. Changing two different things in one file is usually fine.

Stay parked and connected to Galaxy. ZeroG builds the enabled modules together. If it can't sort out an overlap, it'll tell you which file and packages are involved. Your last build stays put. You can disable one under **ZeroG → Installed** and try again. You don't have to uninstall it.

Turning a module off can take a while too. ZeroG has to rebuild what's left without that module's changes. Restart while parked when Galaxy asks.

[What merges, what happens to Panda and how rollback works](./zerog-ports.md#what-if-two-modules-change-the-same-file)

## What if I installed a vehicle port?

If you picked the car in **Vehicle Settings**, switch back to **Auto** before you disable or uninstall the port. Restart while parked.

Some ports include Panda changes. Galaxy tells you before you install one that updates the board.

If you see [**Full system access**](./zerog-ports.md#why-does-it-say-full-system-access), the package can change what runs on the entire comma. Make sure you trust the owner before you tap **Install**. Their code can run during the build. Stay parked and keep power connected.

If a StarPilot update would break your port, the update stops. ZeroG shows you which module is in the way and why. You can stay on your current version or disable the affected modules and retry the update. If the port is your car's only support, disabling it takes that support away.

[See how ZeroG checks a vehicle port before installing it.](./zerog-ports.md)

## Who do I tell if something breaks?

If it’s a safety issue, tell us right away. Don’t go out and try to make it happen again.

For other issues, park first. Disable the module in **Galaxy → ZeroG → Installed** and restart. If that clears it up, tap **Report a problem** on the module. Check for an existing issue before you open another one. Include your StarPilot version, the module version and what happened. Keep your logs out of public issues.

If the developer uses Discord instead, you’ll see their username on the package page. Older packages may only link to the repo.

Still happening? Tell us which modules you disabled. **Galaxy → Troubleshoot → Copy report** includes the modules you have enabled now. It won’t tell us which ones were running on an earlier drive.

## What do you need if I report a problem?

Send us the route and tell us when it happened. If you changed anything after that drive, let us know. A screenshot of your settings today might be different from what you had yesterday.

On builds with ZeroG diagnostics, each qlog and rlog segment includes your installed module IDs, versions, saved settings and whether you had them enabled. We can also see which vehicle or system build started, whether you're in Safe Mode and if a restart is pending. Keep passwords, tokens and personal information out of module settings.

For an unexpected slowdown, tell us the time as closely as you can. On newer builds we can check whether a module suggested a lower speed around then. We still need the rest of the log to see what the car did.

If we're working on your steering, turn off anything that changes how the car drives, restart while parked and record a new route. Turning a port off after the drive won't change what was running on that route.

If the comma is running slow, tell us if it still happens with the module disabled. We can check CPU and memory for a separate process. When a theme runs inside the UI, the log only gives us the total for the UI. [Read the route diagnostics](https://github.com/StarPilotHQ/StarPilot/blob/testing/tools/diagnostics/README.md#check-zerog-before-tuning-a-route).

## Stuck at the logo or looking at a traceback?

**Park first.** On the error screen, tap **Safe Mode**, then **Disable & reboot**. You don't need Galaxy running to do this.

![StarPilot traceback with Safe Mode and Reboot on comma 3 and 3X](../assets/images/zerog/safe-mode.png)

![Disable and reboot confirmation on comma 4](../assets/images/zerog/confirm.png){ width="536" }

If the logo is still up after 90 seconds, StarPilot tries to open the recovery screen. If you can't tap anything, power cycle the comma while parked. When ZeroG sees the last startup never finished drawing the screen, it starts with every module disabled. This works once the StarPilot launcher has reached ZeroG. It can't fix a device that never boots that far.

Open **Galaxy → ZeroG → Exit Safe Mode**. Your downloads are still there and everything stays off. Check your vehicle selection, then turn things back on one at a time. Leave the one that broke startup off.

### What if ZeroG can't read the package list?

If one of your sources disappeared, add it again. You can still disable or uninstall the packages you already have.

If the list itself is damaged, restart while parked. Connect directly to the comma, open **Galaxy → ZeroG** and tap **Recover ZeroG…**. You'll only see that button in Safe Mode when ZeroG can't read the list.

This saves a copy of the broken list on the comma and gives you an empty one. You'll need to add your sources and install your packages again. Your other StarPilot settings stay put. If you just need to turn off a bad module, use **Exit Safe Mode** instead.

## Make your own module

Usually you can leave **Minimum ZeroG version** blank in Studio. We already check which features and hooks your module uses. If you need a change that first shipped in a particular version of ZeroG, enter the oldest version that works. In `module.json` that's `"minZeroG": "1.0.0"`. Use **Tested on** for the StarPilot versions you've tried.

For a round road card, go to **Manifest → Display cards**, choose **Round** and set the diameter. A 54 px circle uses `"shape": "round", "size": 54` in the `road` view. Leave the size blank to use the defaults. The user can change it later in Colors & Layout.

A service or worker has eight seconds to answer the first time it starts, including imports. After that it gets two seconds per reply. Keep each worker step under two seconds, including the first one.

**ZeroG Studio runs on your computer. Galaxy runs on your comma.** You can open both in the same browser. Write the code in your usual editor, try it in Studio, then use Galaxy to install it on the comma.

### Can I build it on my computer?

Yes. You can leave the comma unplugged for this part.

1. Install Git and Python 3.12 on your computer. Fork the [example ZeroG repo](https://github.com/firestar5683/ZeroG) on GitHub.
2. Open a terminal in an empty folder. On macOS or Linux, replace `YOUR-USERNAME` with your GitHub username and run the commands below. You'll have two folders side by side. Edit your files in `ZeroG`. Studio reads `StarPilot` to see what your module can use.

```sh
git clone https://github.com/YOUR-USERNAME/ZeroG.git ZeroG
git clone --depth 1 --branch testing https://github.com/StarPilotHQ/StarPilot.git StarPilot
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install Pillow
cd ZeroG
python zerog.py studio --starpilot ../StarPilot
```

Already have both repos? Skip the clones. Use a trusted StarPilot checkout that matches the release on your comma. The commands above use `testing`. If your folders are somewhere else, change `../StarPilot` to point to yours.

Leave the terminal open. On that same computer, open the full address it prints, including the port after `http://127.0.0.1:`. That's Studio. Press Ctrl+C in the terminal to stop it. Next time, start in the parent folder and run the activation, `cd ZeroG` and Studio commands again.

### Create a module in Studio

Want to see what your code can do with data from the car? Open **API explorer**. You'll see the signals and hooks available in the copy of StarPilot you started Studio with.

1. Under **carState**, click **vEgo**. Give the package an ID and a name, fill in the author and choose **Yes** or **No** under **Experimental?**. Click **Create files**. Studio writes the Python service, the Galaxy cards and `module.json` for you.
2. Open **Replay** and read the generated service. The numbers in **Sample inputs** are made up. For `vEgo` they're in meters per second. Change a few, click **Fill events** and look at what the service will receive.
3. Once you've reviewed the code, check the box and click **Run once → View output**. Drag the slider. The chart and the Galaxy card show what the service returned at that point. You can do all of this with the comma unplugged.

Want a different starting point? Click **New module** and pick the parts you want. Pick **service** for the counter walkthrough below. If you want to change one function, find it in **API explorer** and click **Create hook**.

### Do I have to write the JSON?

Studio generates it when you create the module. Open **Manifest** to edit the listing, set the versions you've tested, pick service events, change the cards and add Galaxy switches. Check the permissions on the right. A new subscription can add access. Removing a subscription leaves existing permissions in place.

**Save manifest** checks the package and writes `modules/<id>/module.json`. If you've changed the same file in your editor, reload it before trying again. You'll still write the code that uses a new event or switch. The service starts in parked mode. Pick when it should run under **Service inputs**.

Ready to share? **Checks & upload → Build catalog** checks all the packages in your repo and writes `zerog.json`. Review the changes and commit the catalog with your modules. You can skip that step for a [direct upload](#test-it-on-your-comma).

### Where do I put my code?

Start in `modules/<id>/`. The `module.json` file tells ZeroG what to load, which events you want and what switches to show in Galaxy. The code goes under `files/`.

| If you picked | Open | What to change |
| --- | --- | --- |
| **service** | `files/extension/service.py` | Write the code that runs when `handle(event, data, context)` gets an event. |
| **hook** | `files/extension/hooks.py` | Use **API explorer** to find a Python function and see its arguments. Edit `apply` to change what happens when StarPilot calls it. |
| **radar** | `files/radar.py` | [Decode the CAN messages](./zerog-ports.md#can-i-plug-in-a-radar) and return the tracks. |

Try **service** if you just want to see how this works. The starter counts timer ticks while parked. Read `service.py` first. Then open **Replay**, leave the startup and tick events in place and click **Run once** after confirming you trust the code. You'll see the count go from 0 to 1.

Want to see your change take effect? In `handle`, change `+ int(event == "tick")` to `+ 2 * int(event == "tick")`. Save the file, click **Reload files** in Studio and replay the same events. This time the count goes from 0 to 2. You don't need a widget or a comma to try it.

For a hook, give **Replay** the arguments and the result you recorded from StarPilot. It shows you what your hook returned alongside the original result. If you already have a branch with the changes, [package it from the terminal](./zerog-ports.md#my-code-is-already-in-a-branch).

Click **Check compatibility** after saving your changes. It checks your package and dependencies against the local StarPilot checkout without running your module. **Replay** runs your code with your computer's permissions. Check the actual behavior on your comma before sharing it.

### Test it on your comma

You can go back and forth without pushing to GitHub or changing the module version. Keep the comma parked throughout the test.

**On your computer**

Connect to the same trusted network as your comma. Direct uploads need working SSH access. If you haven't set it up, you can [use your repo instead](#somebody-sent-me-their-repo) after publishing your package.

Stop Studio with Ctrl+C. In the same terminal, still in `ZeroG`, replace `HOST` with your configured SSH host. Run the first command and check that it returns the right device without prompting. Then run the second command.

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes HOST hostname
python zerog.py studio --starpilot ../StarPilot --device HOST
```

Open the address Studio prints this time. Select your module and click **Check compatibility**. If it passes, click **Prepare upload**. Check the destination and confirm. Leave the SHA-256 value on screen. Each upload replaces the last file waiting for review. Your module isn't installed yet.

**In [local Galaxy](./galaxy.md#local-access)**

1. Open your comma's local Galaxy address in another tab. Go to **ZeroG → Sources → Review upload**. If Galaxy was already open, reload it first.
2. Galaxy takes you to **Browse**. Pick your package from `device/ZeroG · development`. Tap **Install** or **Update**. Compare the full SHA-256 under **Development upload** with the value in Studio. If they differ, cancel and send the build again.
3. Review the changes and permissions. If you trust the code, confirm and tap **Apply changes**. Restart while parked if prompted. Wait for startup checks to finish.
4. Open **ZeroG → Installed**. For the service starter, open its details and check **Module activity**. Look for **Running** and a rising batch count. Try the module's **Settings** switch. Disable the module, restart if prompted and check that the original behavior returns.

To try another change, edit the files on your computer, click **Reload files** in Studio and repeat the check, upload and review. Bump the version when you publish. You'll still need separate tests for anything that changes how the car drives.

### How do I try it without sending everybody ten updates?

Prefer the terminal? Studio is optional. From your `ZeroG` folder with the Python environment active, set `ID` to your module ID and `DEVICE` to your SSH host. For a dashboard, run the following. Skip `create` for an existing module. Every module needs an explicit choice. Use `--experimental true` to show the **Experimental** label or `--experimental false` to leave it off.

```sh
export STARPILOT=../StarPilot
python zerog.py create "$ID" --experimental true --kind dashboard
python zerog.py test "$ID"
python zerog.py preview "$ID" --live
```

Open the printed address to see the layout. Save a change to `module.json` and watch the preview refresh. [Feed it output from your service](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#can-i-see-it-without-pushing-it) to see your own data. Press Ctrl+C to stop the preview.

Run `python zerog.py install "$ID" --output build.zip` to inspect the package without sending it. When you're ready, run `python zerog.py install "$ID" --device "$DEVICE"` while parked. Compare the SHA-256 it prints and [finish in local Galaxy](#test-it-on-your-comma).

Give `test` or `install` one or more IDs to include just those modules and their required dependencies from your repo. Leave the IDs off to include everything. To check another StarPilot release too, add `--against ../StarPilot-stable` to `test` and point it at that checkout.

### Which kind of module do I need?

**Want something to run in the background?** [Start with a service](#where-do-i-put-my-code). You can leave the screen alone.

**Adding driving models?** [Point ZeroG at your model list](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#i-just-want-to-add-my-models) with `files/models.json`. You can update your own list without patching ours. Models run code. Make sure you trust the person who can change that list.

**Changing one Python function?** [Use a runtime hook](./zerog-ports.md#can-i-change-one-function). You can leave the original file alone.

**Adding a radar?** [Write a decoder](./zerog-ports.md#can-i-plug-in-a-radar) without replacing any StarPilot files.

Already have a branch with the changes you want? [Turn it into a System module](./zerog-ports.md#my-code-is-already-in-a-branch) without copying every file over by hand.

Keep `zerog.py`, `catalog.py`, `studio.py` and `studio.html` together. Remove the example folders you don't want in your fork. One folder per module, even if you have ten of them in the same repo.

For a sound, replace `modules/sad-trombone/files/engage.wav`, rename the folder and change the ID in `module.json` to match. Run `python3 catalog.py` from the top of the repo. Commit the files **and** the `zerog.json` it generates. Push, then add your own username in Galaxy and try it. Bump the version and rerun the script each time you change it.

[Here's the walkthrough with the file formats and examples](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md). If you're working on a car, keep the same folder structure you have in StarPilot. The exporter in the walkthrough records which versions of the original files you changed.

Want a few people to try an update? Keep the working copy on `main`, put the changes on `testing` and build `zerog.json` on both branches. Give your testers `owner/repo@testing`. Both branches show up in Browse. Every `module.json` must include `"experimental": true` or `"experimental": false`. If you have an older module, check that the field is there. Leave the quotes off the value. If you change it on a published package, bump the version and rebuild the catalog.

Older versions of StarPilot require `true` for extensions, hooks, radar, vehicle and system ports, and model lists. If you support older devices, check the catalog against those releases before you publish.

Want to share a port without waiting for us to add it? [Package it as a vehicle port](./zerog-ports.md#making-your-own-port) and give people your repo and branch. A plain source package only tracks compatibility.

If you changed the UI, manager, messages or other parts of StarPilot too, [add `--system` to your package build](./zerog-ports.md#what-if-the-change-goes-all-the-way-from-the-ui-to-panda).

If your change touches a shared controller or needs to run when Panda starts, [check which files you can include and how to test them](./zerog-ports.md#i-changed-more-than-the-car-folder).

### Can I use different sounds for steering and cruise?

Yep. Pick `aol_engage` for steering and `longitudinal_engage` for cruise. You can pick separate disengage sounds too. If you only care about one of them, just pick that one.

In Studio, create a service and open **Manifest**. Choose **driving** and select the events you want. You can also get a notification when a lead appears, disappears or pulls away, when the planner sees a stop, or when StarPilot shows the green light alert. Lead departure and green light follow their regular alert toggles.

Want a sound when StarPilot sees a speed limit? Use `slc_detected`. If you want it when you're asked to accept a limit, use `slc_confirmation_requested`. For the accepted limit, use `slc_confirmed`.

[See all the event names and where to put the WAV files](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#can-i-play-a-sound-for-something-else). These play alongside the built-in sounds. Use the latest `catalog.py` and a StarPilot checkout with `DriveEvents` listed in `python3 zerog.py api`.

### Can I check it before I push?

Yep. Activate the Python environment for the copy of StarPilot you're building for. From your ZeroG repo, run `python3 catalog.py --starpilot ../StarPilot`. Change that path to wherever you have StarPilot checked out.

That runs Galaxy's checks on your files. If you saved your sound in the wrong format or forgot to include a package yours needs, you'll find out now. Fix the error and run it again. Until it passes, `zerog.json` still has your old files listed.

For a port, start with the commit you built it from. Try the same package on the other releases you plan to support. Check that you can get back to the original version on the bench.

### Does it need another package?

If yours can't work without another module in the same repo, put its ID and the version you need in `depends`. Galaxy includes it in the review. Use `conflicts` for IDs that can't run together.

An exact version still works. Use `~1.2.3` if later fixes in 1.2 are fine or `^1.2.3` if any release from 1.2.3 up to 2.0.0 works. Both exclude beta versions with a suffix.

Can yours use a feature if it's there, but work fine without it? Put that ID and version in `optionalDepends`. ZeroG leaves it up to the user to install it.

### Can two modules talk to each other?

Yes. A background service can publish a small update and another service from the same source can listen for it. You can also subscribe to specific CAN IDs if the usual vehicle fields don't have what you need. These are sampled, receive-only updates. A radar decoder needs the [radar interface](./zerog-ports.md#can-i-plug-in-a-radar).

[How to subscribe to messages and CAN frames](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#service-inputs)

### List the StarPilot versions you tested

Add `"testedOn": ["7.1.5"]` to your module's `module.json`. Put each version you actually tried in that list and run `python3 catalog.py` again. It's optional. When you release an update, make sure the list still applies to that version of your module.

### Steering wheel buttons and Quick Select

In Studio, open **Manifest → Wheel buttons and Quick Select** on a module with a service. Choose **always** or **driving** under **Run service**. Click **+ Add shortcut**, enter an ID and a label, then save. Studio adds the event and the permission. You still write what the button does in `files/extension/service.py`.

If you're editing `module.json` yourself, merge these fields into `extension`. Keep the events and permissions you already use.

```json
{
  "version": 1,
  "access": ["python", "actions"],
  "service": {
    "mode": "driving",
    "events": ["shortcut"],
    "shortcuts": {"toggle_overlay": "Toggle overlay"}
  }
}
```

Inside your existing `handle(event, data, context)`, check `event == "shortcut"` and `data["id"] == "toggle_overlay"`. Pick an ID you'll keep. You can change the label later without making everyone reassign their buttons.

To test it on your computer, replay this line in Studio.

```json
{"event":"shortcut","data":{"id":"toggle_overlay"}}
```

On the comma, enable the module and restart if prompted. In Galaxy, go to **Wheel Controls → Set up**, pick the action under **ZeroG** and enable its Quick Select slot. Assign that number to a supported button. On a supported Tesla, select the action directly for a right wheel nudge or hold.

You can offer up to eight shortcuts per service. Leave anything that needs the car to be parked on its regular Galaxy `action`. A shortcut runs onroad and a press can be dropped if your service is busy or unavailable.

### Give your module a settings section

If your module does five things, somebody's going to want two of them. Give them a switch for each feature that can work on its own. If one needs another turned on, say so right there.

For a bigger project, keep related switches together. People get to them by tapping **Settings** on your module under **ZeroG → Installed**. Try turning one feature off and make sure the others keep working.

A theme with `sticker.png` gets a **Show sticker** switch automatically. Leave `showSticker` out of the manifest.

For other controls, add a `settings` array to `module.json` next to `id` and `version`. Each entry needs `id`, `type`, `label` and `default`. You can also include a `description`. Use `toggle` for a switch, `select` for a list of `choices` or `slider` with `min`, `max` and `step`.

Run `python3 catalog.py` again and commit the updated catalog. Galaxy draws the controls and saves the values with your module. Your code has to use those values. An installed vehicle port can import `module_settings` from `openpilot.starpilot.zerog` and call it once at startup with its module ID. It returns an empty dictionary when the port isn't active. Keep the settings in ZeroG. Don't add a page to Galaxy or register a StarPilot Param for each switch.

- Use up to 24 controls per module. Give each one a unique ID of up to 48 characters. Start with a letter and stick to English letters, numbers and underscores. Labels can be 80 characters and optional descriptions can be 240.
- A toggle needs a boolean default. A select needs 2 to 16 different choices of up to 64 characters each and a default from that list.
- Sliders use whole numbers from -1,000,000 to 1,000,000. Use a positive step that lands on both the default and the maximum when you count up from the minimum.
- Use `text` for a regular field up to 192 characters. For a webhook URL that includes a token, use `secret` with an empty default. A service can read up to 1,024 characters with `context.secret(key)`. Enter it directly in Galaxy on a trusted network. Updates from the same source keep the value as long as the package ID, setting ID and `secret` type stay the same. Save a blank value to clear it. The module and its updates can read it. Keep it out of logs and messages.
- Keep the ID and type the same between versions. If the old value still fits, the update keeps it. Otherwise it uses your new default.

### Using an agent

To instruct your agent on proper formatting for a ZeroG module, [point it here](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md).

> Use Sad Trombone as the starting point and replace the engage sound with this WAV. Follow ZEROG_AGENT.md and give me a repo I can add in Galaxy.
