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

## Does it change Panda?

On the Intrepid, no. **Rebuild Panda** builds the application that came with StarPilot and checks the port again.

If the developer included Panda changes, Galaxy tells you. The comma runs checks, builds the application from source and compares it with the hashes the developer published. If the build fails or the hashes don't match, your previous install stays put. A matching hash doesn't tell you whether the code is safe.

**Leave the vehicle off and keep the comma powered through the restart.** StarPilot checks the connected boards before writing firmware. If the port needs a build for another board or a different wake setting, the developer needs to include it.

## What happens when StarPilot updates?

An external port is built for one exact StarPilot commit. Even if the version number looks the same, a different commit needs a matching build.

If you see **Incompatible with StarPilot**, you can stay on your current version. To update anyway, switch back to **Auto** in Vehicle Settings, open ZeroG Store, choose **Disable incompatible modules…**, review the list and confirm. Retry the update in Software. **If the only thing supporting your car was that port, you just disabled support for your car.**

## What if it won't start?

Restart while parked. If the trial didn't finish, StarPilot tries the last working port or goes back to the original vehicle software. If you're stuck at the logo or a traceback, [use Safe Mode](./zerog.md#stuck-at-the-logo-or-looking-at-a-traceback). That disables the modules and lets StarPilot use its own firmware again. An interrupted flash can still require hardware recovery.

## Making your own port

Fork the [example ZeroG repo](https://github.com/firestar5683/ZeroG). Keep the same folders you have in StarPilot under `files/`. Only include the files you changed. The [exporter and build instructions](https://github.com/firestar5683/ZeroG/blob/main/HOWTO.md#what-about-an-actual-port-or-a-panda-change) walk through the base commit, the platform IDs and the Panda builds. Run `python3 catalog.py` and commit the updated `zerog.json` along with your port.

Put your switches in [Settings → ZeroG](./zerog.md#give-your-module-a-settings-section). To give an agent the module format and test checklist, [point it here](https://github.com/firestar5683/ZeroG/blob/main/ZEROG_AGENT.md).
