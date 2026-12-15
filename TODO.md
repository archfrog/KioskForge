# KioskForge Task List
Please notice that the task list of KioskForge is *currently* found in two places:

1. This document, which is updated most frequently.
2. The source code itself, these `TODO:` comments are typically intended to be read and acted upon by actual developers.
   Ideally, there shouldn't be any `TODO:` markers in the source code, but they are very easy to create and they document things.


## Task Priorities
1. `U` = Urgent Priority, must be fixed as soon as possible.
2. `H` = High Priority, something that should be worked on after the urgent priority tasks have been closed.
3. `M` = Medium Priority, something that should be worked on after the high priority tasks have been closed.
4. `L` = Low Priority, something that should be worked on after the medium priority tasks have been closed.
5. `D` = Dropped, a task that has been dropped for some reason.
6. `[x]` = Completed, a task that has been closed for some reason.


## Tasks in the Source Code
**NOTE:** Use `grep -FR TODO: *.py kiosklib` to see the current list of task items embedded in the source code.  These are
also reported by `pylint`, which is automatically invoked by the `check.py` script (so simply run `check.py` to see them).

## Open Tasks
- [ ] 2026.12.15.17.18 H Kiosks built on Ubuntu Server 26.04.1 reports an error about an invalid argument in the kernel cmdline.
- [ ] 2026.12.15.17.08 H Claude Fable trashed the nice forge log a bit by outputting various status messages without STEP, etc.
                         More specifically, this happens in `KioskConfig.py` when disabling unused network cards and when assigning
                         Wi-Fi power state when `wifi_boost` is enabled.
- [ ] 2026.12.15.14.50 H `check.py`: Make `pylint` run with `-j 0` again once a new version of the `dill` package is released.
                         It was changed to `-j 1` because `dill` 0.4.1 crashes in multi-threaded mode on Python 3.15.3.
- [ ] 2026.12.15.16.25 H Consider to desnapify the target kiosk if and only if it does not use Chromium or Wayland (both snaps).
- [ ] 2026.09.03.19.24 H Why does `KioskForge.py` only wait for one minute for the target medium to be detected?  Wait forever!
- [ ] 2026.05.22.03.57 H Make the ssh key mandatory and disable all forms of password login (if not done already).
                         This can only be done if KioskForge is able to generate an SSH key for the user.  Preferably, the GUI.
- [ ] 2026.05.12.05.28 H Move the `KioskForge.kiosk` file to `/home/kiosk` so as to simplify manual upgrades a bit and also to
                         ensure that the `user_folder` and `user_fonts` settings work relative to the `KioskForge.kiosk` file.
                         This may be problematic in terms of upgrading the `.kiosk` file - it prevents rolling back to an earlier version.
- [ ] 2026.05.14.01.24 H Ensure the current working directory is `~` when the kiosk is launched.
- [ ] 2026.04.21.19.19 H Reorganize the settings, there are quite a few of them now, so all things related to, say, network starts
                         with `network_` and likewise with all things related to Python.  Make the KioskForge `upgrade` command so
                         that it *automatically* renames old-style settings to the new names.  The old names cannot be used anymore.
- [ ] 2025.09.01.05.37 H GUI: Make feature to generate a new public and private SSH keypair.  Most users don't know how to do this.
- [ ] 2025.07.19.02.53 H Implement a third level of syslog messages (DEBUG) to trace things like upgrade steps, etc.
- [ ] 2025.07.14.17.30 H The `kiosklib` project must be split out, into its own Git repo, to allow it to be used in the GUI app.
- [ ] 2025.07.14.17.05 H The host name should be generated on the kiosk itself, during the first post-forge boot, so as to allow
                         cloning a forged kiosk.  This requires that the `KioskConfig.py` script is updated to do this.
- [ ] 2025.07.12.22.37 H `KioskSetup.py` should **not** change the ownership of all the files in the user's home folder.  Instead,
                         make sure that all files are created with the correct ownership right from the beginning, if possible.
- [ ] 2025.07.12.22.02 H Can `KioskStart.py` execX the child so it replaces `KioskStart.py` in memory?  Would save 20+ MB RAM.
                         `os.execve(path, args, env)` is the function to experiment with.
- [ ] 2025.07.11.11.16 H Specify `DontZap`, `DontZoom`, and `DontVTSwitch` in `xorg.conf` file to prevent keyboard tampering.
                         `find` cannot find `xorg.conf` anywhere in the kiosk.  Check out where I store X11 config...
- [ ] 2025.07.11.08.46 H Add default value to option header in help text so that the users can easily see the default value.
- [ ] 2025.07.11.02.22 H Check out https://github.com/debloper/piosk and consider to join his project.
- [ ] 2025.07.09.05.55 H Before going public: Consider the name and purpose of each `Kiosk*.py` script and rename it accordingly.
- [ ] 2025.03.19.23.14 H Make the `pinch` feature optional, currently it is hard-coded so that pinch always is enabled.
                         2025.07.09.05.50: Chromium now *requires* the option `--touch-events=enabled` to use a touch screen
                         properly.  Perhaps these two options could be merged, somehow, and used to enable/disable touch support?
- [ ] 2025.07.07.07.21 H Change the application model so that `KioskConfig.py` does the majority of the work on every boot
                         (thus allowing dynamic reconfiguration simply by editing or uploading a new `KioskForge.kiosk` file).
                         This would mean that `KioskConfig.py` should redact the kiosk if not yet redacted.
                         This would make it possible to automatically update KioskForge itself without reforging each kiosk.
- [ ] 2025.04.09.11.02 H Make KioskForge much more flexible by configuring most system-specific things at boot, not while forging.
- [ ] 2025.07.07.00.55 H Move *touch panel rotation* code from `KioskSetup.py` to `KioskConfig.py` so that it reflects changes
                         made to the users `.kiosk` file in the already forged kiosk.  This avoids a new forge process (lengthy).
                         This requires that the `kioskforge-configure` service to run `Before=multi-user.target` (?) so that it is
                         done when X starts.
- [ ] 2025.07.06.23.28 H Rename *all* services (in `KioskForge.py` and `KioskSetup.py`) to `kiosk-...` to be comply with `systemd`
                         (and `pylint`, which prefers Python scripts to be named using all lowercase).
- [ ] 2025.07.05.15.10 H Fix the problem that `KioskStart.py` is started in too many cases; on keyboard login, it should not start.
                         It appears to work with SSH logins only because `KioskStart.py` specifically ignores those.
                         Perhaps this can be solved using the output from the `tty` command?  I have found no solution to this yet.
                         Perhaps the `$PPID` shell variable can be used to determine the parent and see if it is launched by SSH,
                         console or autologin?  Not very likely, just a tiny idea.  Probably need to use `pstree` or something.
- [ ] 2025.07.03.07.15 H Determine if NTP needs to be enabled at all for PI4/PI5 - it doesn't on PI4.  If not, don't do it.
- [ ] 2025.07.03.06.54 H Eliminate the `kiosklog` Bash function and introduce `kiosk-status.py` to check and display system status:
                             1. Is X11 running?
                             2. Is Chromium running?
                             3. Is there sufficient free disk space?
                             4. ...
- [ ] 2025.07.03.06.44 H Find a way to exit the open autologin session that is left behind by `killall Xorg` in `KioskUpdate.py`.
                         This is not a very serious issue as `KioskUpdate.py` either powers off or reboots the system.
                         Beware: If I manually type `exit`, `systemd` relaunches the autologin process and X11 and Chromium start.
- [ ] 2025.07.01.09.13 H Switch from .ini-style kiosk files to toml-style kiosk files.  The latter is more flexible.  Useful?
                         At the very least, begin using sections: `[Chromium]` for Chromium-related options and so forth.
- [ ] 2025.06.26.18.18 H Make feature to automatically copy project files from an USB key.  This for large videos and so on.
                         This could happen on every boot using `rsync` to synchronize the changes.
                         This is rather complex as it probably requires automounting the USB key, syncing, and then dismounting it.
- [ ] 2025.06.26.13.26 H Add error to KioskForge if there is too little space left on the device after `prepare`.
- [ ] 2025.05.03.13.17 H Finish documentation of `web-wayland` value for `type` option in `kiosklib.setup.HELP_TEXT`.
- [ ] 2025.05.03.05.05 H Add a `network=[none|lan|internet]`, which tells KioskForge if the kiosk has internet access or not.
                         This so that `KioskStart.py` can actually wait for an internet connection before it continues.
- [ ] 2025.05.03.04.38 H Add support for Wayland, it appears that Pi5 uses a framebuffer (= very slow) under X11.  My early tests
                         indicate that Pi5 is not very fast on Wayland either: Can't display a 2K YouTube video without many frame
                         drops.
- [ ] 2025.04.26.06.16 H There is no option to install additional snaps.  Perhaps a more general approach is needed for this?
- [ ] 2025.04.13.17.47 H Fix the crappy "restart Chromium" code by replacing it with an ad-hoc Chromium extension:
                         https://chromewebstore.google.com/detail/kiosk-extension/hbpkaaahpgfafhefiacnndahmanhjagi?hl=en
                         https://greasyfork.org/en/scripts/487498-useless-things-series-blur-screen-after-idle/code
- [ ] 2025.04.09.11.03 H Eliminate the use of `pactl`, use `wpctl` instead (by parsing the output of `wpctl status --name`).
- [ ] 2025.04.09.11.00 H Test the absense of a network connection by using a cable while forging the box and an invalid Wi-Fi.
- [ ] 2025.04.07.09.39 H The setup program suggests `C:\Program Files\KioskForge` even on a Danish Windows...  Inno setup is to
                         blame.  Apparently, it doesn't support a localized `Program Files` name.  Perhaps a `.msi` installer is
                         needed to handle the intricacies of Windows path names.  For now, the Inno solution is acceptable, though.
- [ ] 2025.04.07.03.50 H Would be nifty if the `command` option worked relative to `~`.  I think it does, but am not sure.
- [ ] 2025.04.07.03.42 H `KioskSetup.py`, and other target-side scripts, are likely to *explode* if there are spaces in path names.
- [ ] 2025.04.07.00.42 H Explore avoiding the PyInstaller `--onefile` option as some actively suggest to not use it.
- [ ] 2025.04.04.15.42 H Should `pip` be allowed to update in `KioskUpdate.py`?  This will probably break things after a while.
- [ ] 2025.04.04.15.42 H Add option `user_modules` to install Python modules with `pip`.
- [ ] 2025.03.29.21.11 H Go through all options and create a two-level "hierarchy" of options: `target.*`, `system.*`, `user`, etc.
- [ ] 2025.03.29.22.14 H Update `README.md`, `FAQ.md`, and `GUIDE.md` with the new names of the options in the new "hierarchy".
- [ ] 2025.03.29.21.17 H Consider to pass in the `Setup` instance to each option: `sound_card` depends on `device`, etc.
- [ ] 2025.03.29.21.00 H Rewrite `Setup.save()` to use a new `???` method, which returns the *external* representation for `.cfg`.
- [ ] 2025.03.27.14.09 H Modules: Every module should be an instance of the class `Module` and should provide the following:
                            1. A textual description, which may be made up of multiple lines of text.
                            2. A default configuration, which is provided as a Python `Dict[str, str]`.
                            3. The default configuration makes it possible to read and display the *default module settings*.
                            4. A way of asking the module if it can be rolled back or not (not all changes can be undone).
                            5. A means of changing its configuration, both single-value and dictionary of multiple values.
                            6. A method of committing a configuration (perform the necessary changes to the kiosk system).
                            7. A method of rolling back a configuration.
                            8. A method of diffing any multi-module configuration to determine what needs to be undone.
                         Furthermore, it would be *awesome* if modules could be tested easily from scripts or the prompt.
- [ ] 2025.01.29.xx.xx H Make most steps in the setup process optional as not all users need every step.
- [ ] 2025.02.27.16.48 H Make the configuration include information on what operating system image is being used.  This to allow
                         full reproducibility of already deployed kiosks.  Upgrading cfgs can be done with `sed` or an editor.
- [ ] 2025.03.16.03.31 H GUI: Make the Kiosk configuration reader and writer handle multi-line text lines for the `comment` field.
- [ ] 2025.03.16.03.31 H GUI: Consider adding purely administrative fields such as `IP address` and possibly others like that.
- [ ] 2025.03.09.10.15 H GUI: Consider using tabs for the different configuration sections (General, Network, ...).
- [ ] 2025.03.09.00.53 H GUI: Make a guide/wizard for the `Edit (guided)` menu item so that any user can configure a kiosk easily.
- [ ] 2025.03.07.07.43 H GUI: Make a checkbox next to each optional field that disables or enables the input value.
                         This to provide a visual clue on which fields are optional and which are not.
- [ ] 2024.11.12.12.47 H Wrap all I/O operations in suitable `try`/`except` statements to avoid crashes on I/O errors.
- [ ] 2025.04.07.03.01 H Add full support for IPv6.  Some users will likely need this, eventually.
- [ ] 2025.07.07.01.25 M Stop using `cron`, `systemd` supports *timers*, which can solve the issue just as well or even better.
- [ ] 2025.07.07.01.08 M Consider making a `kiosk.py` script which allows various forms of administration: `reboot`, `shutdown`,
                         `status`, `report`, etc.
- [ ] 2025.07.05.09.06 M See if we can't reduce the output from cloud-init and X11 further (the screen gets half full of text).
- [ ] 2025.07.05.16.20 M Consider making a https API for controlling and examining a running kiosk.
- [ ] 2025.07.05.16.20 M Consider making a locally deployable website for using the https API suggested above.
- [ ] 2025.04.26.06.03 M v2.x: Provide a simple scripting language that allows the user to precisely control maintenance, etc.
- [ ] 2025.05.03.13.22 M Contemplate making an internal scripting engine that makes it a breeze to handle different target
                         Linux distributions as well as different configurations:
                         `system.upgrade()`                          (`apt-get upgrade`)
                         `system.install_atom("foobar")`             (`apt-get install -y foobar`)
                         `system.install_list("foobar baroof")`      (`apt-get install -y foobar baroof`)
                         Each script command is mapped internally to a driver, such as UbuntuServerScript or UbuntuCoreScript.
                         This scripting language should be completely hidden to the end-user and just simplify KioskForge.
- [ ] 2025.04.26.11.16 M Add support for keyboards (and locales?) that are only part of an Ubuntu language pack.  In other words,
                         the list of supported keyboards in `kiosklib.convert` is *incomplete*.  See `Yiddish` for instance.
                         To see all languages partially or completely supported by Ubuntu, click `View all languages` on
                         [Translation Status by Language](https://translations.launchpad.net/ubuntu/noble).  The Ubuntu package
                         to install, to get all locales, is `locales-all`.  It is a 10 MB download that expands to 238 MB on disk.
                         After `locales-all` has been installed, you need to run `locale-gen` (which probably takes forever).
                         One solution is to always install `locales-all` and only do a `locale-gen` on `en_US.UTF8` and the user
                         language specified in the `.kiosk` file.
- [ ] 2025.04.27.23.37 M What if the user needs both web and cli apps at the same time?  Need to think this through.
- [ ] 2025.03.15.18.43 M TUI: Add tab for the target device (Raspberry Pi 4B/5), where overclocking (wifi, cpu) can be configured.
- [ ] 2025.03.16.06.07 M TUI: Add option to control overclocking of PI4 and PI5 (overclocking the latter is not yet supported).
- [ ] 2025.03.09.09.55 M TUI (on Linux): Check that tkinter is available and perhaps also that X11/Wayland is installed.
                         The purpose of this task is to finally eliminate MyPy's constant whining over Linux-specific logging code.
- [ ] 2025.03.19.09.47 M Consider to move SHA512 sums for Ubuntu versions into an .INI file so that it is easy to adjust and expand.
- [ ] 2024.09.xx.xx.xx M Add support for virtual keyboard to the kiosk (larger task, ref. `onboard` and `Florence`).
- [ ] 2024.12.17.xx.xx M Add support for a local NGINX/Apache web server so that the kiosk can serve a PHP web site locally, it
                         should also be possible to specify a .sql file to import into MariaDB, etc., after installation.
- [ ] 2024.12.17.xx.xx M Write documentation on how to update the files served by the local web server, if any, using `WinSCP`.
- [ ] 2025.02.27.16.46 M Make the script scriptable by allowing the user to provide a configuration file, a destination, etc.
- [ ] 2025.03.19.23.08 M Open up the GitHub repository for the public once most of the high priority tasks are completed and a
                         kiosk has proven itself for a while.  Wait until the GUI is complete and works as intended.
- [ ] 2025.03.19.23.18 M Test out and document how to use a `syslog` client to view the status of the kiosk setup scripts.
                         https://github.com/MaxBelkov/visualsyslog
- [ ] 2025.07.05.14.40 L Create generalized `WaitForEvent` class that can be used when waiting for network and for microSD.  It
                         should follow the pattern of the current "wait for network" code (60 seconds, one second interval).
- [ ] 2025.07.03.06.52 L Start `KioskStart.py` using a suitable `systemd` service, not by using autologin, if possible, that is.
                         Like many, I hate `systemd`s cumbersome method of adding services.  I never got the service to work so I
                         integrated this functionality into the `KioskStart.py` script, which launches X11, etc.
- [ ] 2025.05.09.05.36 L The version number shown in Windows Explorer's Details tab is `0.0.0.0`?
                         The problem is in Inno Setup (which I'd love to replace), the info given to Inno is correct.
- [ ] 2025.05.01.05.17 L Some users will want the screen to go to sleep between guests to the kiosk.
- [ ] 2025.03.28.13.14 L The Linux version of KioskForge (when, if) must be built on Linux and packaged using `tar` to ensure that
                         the main executable is executable on such systems.  So we need `KioskForge-m.nn.tar.gz` and
                         `KioskForge-m.nn.zip`, the latter for Windows users.  Ideally, there'd only be one executable for each
                         platform.
                         There is now only a single installer image for Windows.  This needs to be made for Linux as well.
- [ ] 2025.03.27.14.05 L Dynamic Reconfiguration: That `KioskSetup.py` is run every configuration change and automatically
                         installs, removes, and configures packages and the system according to the configuration on every boot.
- [ ] 2025.03.19.10.07 L Consider to add color support to the TUI version of the script, most noticable red colors for errors.
- [ ] 2024.11.12.13.00 L Make the script completely resumable so that it can be rerun over and over again without issues.
                         This could, perhaps, be done by saving a list of already performed steps or by adding a feature to undo a
                         step that has already been done, although this is a more complicated than just skipping successful steps.
- [ ] 2025.03.05.18.25 L Make the script download the current [Ubuntu Server image](https://cdimage.ubuntu.com/releases/noble/release/ubuntu-24.04.2-preinstalled-server-arm64+raspi.img.xz).
- [ ] 2024.10.10.xx.xx L Support Wayland instead of X11.  Use [wlr-randr](https://github.com/emersion/wlr-randr) instead of `xrandr`.


## Completed Tasks
- [x] 2026.12.15.18.36 H Kiosks using Ubuntu Server 26.04.1 still have issues with touchscreens - you need to double-click for it
                         to register.  This is probably an issue in KioskForge's configuration of X11 or Tkinter somewhere.  It
                         could also be an issue with MPV, which plays back videos and handles it when the user clicks the touch
                         screen.  Ubuntu Server 26.04.1 provides MPV v0.41.0 instead of MPV v0.37.0 in Ubuntu 24.04.5.  This could
                         possibly also be a bug in MPV itself.  I'd like to support Ubuntu 26.04 so fix this!
                         I asked Claude Opus 5.5 to rewrite `MediaPlayer.py` to use `mpv` from PyPi (`libmpv` with a Python
                         binding) and that solved the problem.  It was MPV's dragging feature that interfered.
- [x] 2026.12.15.18.13 H Fable fixed the long-standing issue to print the proper extension (`.py` or `.exe`) after the product name
                         but this looks silly.  Not Fable's fault.  It should display the product name without an extension.
- [x] 2026.12.15.17.26 H Kiosks built on Ubuntu Server 26.04.1 cannot forge when `wear_reduction` is enabled because 26.04.1 seems
                         to enable ZRAM swap unlike 24.04.x.  The solution requires passing the target platform to each forge step
                         (in `ForgeContext`) so that the step can see that it should **not** attempt to edit the
                         `/etc/default/zramswap` file.  Actually, the problem is that Fable has "fixed" my code - it worked before.
                         My code did not fail if the replacement string was not present, an error on my part, which Fable's does.
- [x] 2026.05.10.09.55 M Rewrite this badly engineered [censored] to use plugins for each operation.  Also, `KioskSetup.py` should
                         not directly include logic for setting up the kiosk as it should use the defined plugins instead.
- [x] 2025.05.11.01.43 H Re-enable `too-many-branches` in `pylintrc.toml` and fix the source code so that pylint doesn't reject it.
- [x] 2025.07.07.03.45 M Fix the `too-many-statements` error issued by `pylint` and remove the `disable=too-many-statements` in
                         `pylintrc.toml` afterwards.
- [x] 2026.05.31.06.51 H Make `KioskDiscovery*.py` as robust as at all possible.  All exceptions must be handled gracefully.
- [x] 2025.11.18.22.41 H Fix `version.py` and `driver.py` so that the printed app extension is correct (currently always `.py`).
- [x] 2025.07.12.23.13 H Make `KioskForge.py upgrade X.kiosk` add new options with their default values and warn about doing so.
- [x] 2025.09.04.07.01 H Make sure that Python doesn't litter the kiosk with bytecode files (they are virtually superflous).
- [x] 2026.06.08.09.00 H Disable Bluetooth so guests don't get smart ideas about connecting headphones and stuff.
- [x] 2026.06.06.05.10 H It seems that the Ubuntu ports server fails if two NICs (Ethernet and Wi-Fi) are present, so it would be
                         nice to disable the Ethernet if Wi-Fi is present and active.  I get this error a lot and it is tiresome!
- [x] 2026.05.14.01.01 H Zip the KioskForge files too as their file dates are ruined by the installation medium.
- [x] 2025.07.09.05.56 H Make a good, lasting, well designed feature to allow local and remote updates of the KioskForge folder in a kiosk.
- [x] 2026.05.27.13.41 H Make it possible to upgrade the user files (the application) by simply copying the files to the SD-card
                         and then boot up the device.  The user should create a ZIP archive (`Application.zip`) with the new files.
- [x] 2025.10.02.03.28 H `KioskUpgrade.py`: What if the user updates the user folder?  This needs to be supported as well.
- [x] 2025.09.01.02.26 H Remove the kiosk name generator feature as the kiosk name should document its purpose and location. DROPPED.
- [x] 2026.05.14.02.59 H Add `mouse=auto` option so that mouse is enabled only if there is no touchscreen (work in progress).
- [x] 2026.05.10.13.14 H While at it, clean up `user_folder` and `user_fonts` so that they work relative to the `.kiosk` file.
- [x] 2026.05.14.12.46 H Add SSH access via the `root` user.  This is not really a security issue as it always uses a private key.
                         This to allow systems operations from the KioskForge management GUI, if it is ever completed.  Added in v1.05.
- [x] 2026.05.19.01.37 H Would it make sense to use a predefined name, say `Application`, to the user folder?  It would simplify
                         many things, such as understanding a KioskForge project, and it makes a lot of sense.  The `user_folder`
                         option would become redundant just like the `user_fonts` option.  Would this introduce problems?  None
                         that I can see, but it would simplify many things.  If `Application` is present in the folder that
                         contains the `KioskForge.kiosk` file, then `user_folder` is automatically enabled.
	Added in v1.06 and the `user_folder` and `user_fonts` have been removed.
- [x] 2026.05.21.00.08 H Eliminiate the `redact_prepare` and `redact_report` methods in `kiosk.py`.
- [x] 2025.06.02.15.44 H Somehow make the forge process capable of powering off or rebooting according to the user's needs.
                         The end-user *should* **always** test the kiosk before deploying it.  After that, simply pull the power or
	ssh to the kiosk and execute `sudo poweroff`.
- [x] 2026.05.28.22.31 H Make the `regulatory domain` (Wi-Fi country code) work on Ubuntu 26.04 and verify that it works on 24.04.
                         It doesn't appear to work on either 24.04 or 26.04.  Both are set to DE instead of DK.  I've spent hours
	on this issue and have no solution as none of the suggestions I tried worked.  For the time being, I pass
	in the regulatory domain as a kernel command line argument (in `cmdline.txt`).  It *may* be that the
	problems I am experiencing are caused by my Asus router, which possibly replies with a wrong reg. domain.
	Even setting it on the kernel command line has no lasting effect.  I give up for now.
- [x] 2026.05.31.02.53 U The `sound_card` option is completely broken - KioskForge **never** selects any output device!  Instead,
                         `KioskStart.py` simply sets the volume on **all** sinks detected by PipeWire.  THIS IS A BUG!
	The bug was introduced when I switched from using `pactl` to using `wpctl`.  The latter is useless for us.
	KioskForge now, once again, sets the default sound card using PulseAudio's `pactl` tool.
- [x] 2026.05.27.09.15 H Make the `device` option redundant by auto-detecting the host Pi type in `KioskSetup.py`.  Also, if the
                         host is a Pi 5, the `sound_card` should be mapped from `jack` to `hdmi1` if possible.  This to allow
	developers to use a Pi 5 and easily later deploy the project to a Pi 4B, which does have a jack.
- [x] 2026.05.27.16.15 H Research the feasibility of making the GUI using PySide6.  PySide6 looks and works great, chosen!
- [x] 2026.05.28.22.32 H Make a Wi-Fi PSK for the user's wifi password so that it is not stored in clear text anymore.
- [x] 2026.05.14.07.07 H Use the existing, mandatory SSH connection to the kiosk to upgrade and operate it.  Drop the idea of
                         writing a custom server.  `KioskUpgrade.py` is now implemented and takes a .zip archive using `scp`.
- [x] 2026.05.14.03.54 H Add a `check()` method to the `Kiosk` class and make it check all the border cases such as `sound`
                         cannot be `jack` when the target is a Pi 5.  And so on.  Disallow slashes and dots in `user_folder`.
- [x] 2026.05.14.01.02 H Make a KioskForge bootloader that deletes, unzips, and launches KioskForge at boot.  This way, the user
                         can quickly upgrade a kiosk simply by uploading a Zip archive such as `KioskForge-1.03.zip` and reboot.
                         The source archive **must** be deleted so that the bootloader doesn't load up an old version.  Alternatively,
                         the bootloader should unpack into `KioskForge-1.03` and then force-make a soft link from it to `KioskForge`.
                         The idea being that it should be easy to roll back to an earlier version if a new release is buggy.
- [x] 2026.05.15.20.06 H Remove the automatic generation of hostnames: People cannot find a kiosk whose name they don't know (?).
                         This is not a big issue as `KioskDiscoveryClient.py` exists and can find the kiosk.  Besides, the host
                         name is *not* used to locate a kiosk until explicitly registered in the router, where it may be different.
- [x] 2026.05.14.00.57 L Fix the problem that physical logins are not currently possible because of the `.bash_login` script.
                         These are not possible, anyway, because the kiosk is running X11 or Wayland.  No way to log in.  The user
	should be instructed, in the documentation, to always use SSH and nothing but SSH.  Perhaps find a GUI SSH
	client to recommend.
- [x] 2026.05.14.04.07 H Rewrite `KioskDesktop.py` to handle both `web` and `x11` kiosks so that the app is restarted on crashes.
- [x] 2026.05.14.03.14 H Rename `KioskOpenbox.py` to `KioskDesktop.py` as it handles both `web` and `x11` kiosks.
- [x] 2026.05.14.01.28 H Rune wants KF to support kiosks that are never automatically upgraded.  This to ensure stability.  This
                         requires that `journalctl --vacuum...` is invoked from a cron job instead of from `KioskUpdate.py`,
	otherwise the system medium will eventually become full of logs.
- [x] 2026.05.14.00.24 H Fix the problem that `ssh` login launches `KioskStart.py` and does not read `.bashrc`.  Apparently, `ssh`
                         sessions can be detected by looking at the presence of the `SSH_CLIENT` environment variable.
- [x] 2026.05.10.13.14 H CloudInit does not copy Danish characters correctly even when using `cp -pR`.  Report or fix this.
                         Why is CloudInit handling this at all?  Let `KioskSetup.py` do this.
- [x] 2026.05.10.12.27 H Drop the *idiotic* `shell` user as is complicates SSH sessions a lot and doesn't buy us anything at all.
- [x] 2026.05.10.08.28 H Add support for user-supplied fonts (`user_fonts=[glob]`).
- [x] 2025.11.27.22.34 H Add temporary Linux support by allowing the Linux user to specify a path for `prepare`.
- [x] 2025.10.02.08.12 H Update documentation (`docs/*`) to reflect changes in v0.25.
- [x] 2025.08.11.05.00 H The discovery server should be optional as not everybody may want to use it (security implications).
                         This has been fixed with the introduction of the `visible` option in v0.25.
- [x] 2025.11.18.15.32 H Move the `CHROMIUM_AUTOPLAY_HELP` help text to its proper location just before `COMMAND_HELP` in `kiosk.py`.
- [x] 2025.07.12.23.13 H Make `KioskForge.py upgrader folder` upgrade all `*.kiosk` files in the folder tree (i.e. recursively).
- [x] 2025.10.02.03.36 D Eliminate the `user_folder` kiosk setting as it should be a predefined name to simply the documentation (`KioskFiles`?)
                         How to determine the source location of the kiosk files, if this option is removed?  Dropped.
- [x] 2025.10.02.08.13 H Document that the user *should* place all kiosks on a new and separate subnet for security reasons.
- [x] 2025.09.01.05.20 H Eliminate the user-defined user name and start using the hardcoded `kiosk` user instead: Simplification.
- [x] 2025.11.09.21.29 H Ensure all users (`root`, `kiosk`, and `shell`) have the same password and that `su` is possible.
                         The password of `root` cannot be assigned programatically so the FAQ now describes how to do this.
- [x] 2025.09.01.09.20 H The discovery server must also provide the version of KioskForge installed on the each kiosk.
- [x] 2025.09.01.02.21 H The discovery server must send the `comment` as the user may have used automatic hostname generation.
- [x] 2025.08.12.21.59 H Limit the `comment` setting to, say, 128 non-control and non-| characters so that it can be sent over UDP.
- [x] 2025.07.12.23.21 M KioskForge should copy the markdown docs to the kiosk, just for posterity (kiosks can live a long time).
- [x] 2025.07.14.17.30 H Rename the `toolkit` project to `kiosklib` to prepare for putting it in its own Git repository.
- [x] 2025.07.19.04.29 H `KioskDiscoveryServer.py` must wait **indefinitely** for the network to become available!
                         And what if there is no internet, but LAN only?  The discovery scripts **must** run on LAN only!
- [x] 2025.07.16.05.45 U Both Pipewire and PulseAudio fail to initialize on Pi4B and Pi5.  Why?  It has worked beautifully.
                         This *may* be caused by my new Samsung G70D monitor, perhaps it rejects HDMI audio when not displaying the
                         particular device that is trying to initialize.  Tests suggest that it is *not* the new monitor.
                         2025-07-17T01:01:09+02:00 kiosk32948 KioskStart.py[1207]: Setting the Pipewire default sink.
                         2025-07-17T01:01:09+02:00 kiosk32948 KioskStart.py[1207]: ... Failed, waiting one second before trying again.
                         It is now only the Pipewire subsystem that fails to initialize.  I have no clue why as of yet.
                         2025.07.19.00.00: This turns out to be because the PulseAudio device IDs have changed on the Pi5.  Why???
                         They appear to be hex adresses or something, so perhaps they change whenever the kernel changes?  If so,
                         I **definitely** need to find another, better way of selecting the default sink.  Alternatively, it may be
                         that the Pi5 automatically selects the correct audio sink, I don't know about either (device ID/default)
                         on the Pi4b as of now.
                         2025.07.19.02.58: I have now written an ad-hoc parser for `wpctl status` output so that the device names
                         are no longer needed.  Currently, the code only supports one monitor as I only have one monitor.
- [x] 2025.07.11.12.31 H Create class to manipulate `/etc/fstab`.  To change `ext4` `default` into `default,noatime,commit=1000`.
- [x] 2025.07.11.08.51 H Invoke `KioskUpdate.py` from `KioskSetup.py` instead of duplicating all the update/clean/etc. code.
- [x] 2025.03.24.03.24 H Test forging a PC target.  It is probably broken by now.  Also, it needs to be automatic, not manual.
                         The AUTOSTART code is not implemented in the Subiquity (AutoInstall) writer, so this is broken by now.
- [x] 2024.11.26.xx.xx H Fix the broken PC install.  The script is copied to `/`, not `/home/user` (the code runs as root...).
- [x] 2025.06.11.10.32 H Finish and test PC support (is the user folder copied correctly to the kiosk?):: PCs are not supported.
- [x] 2025.07.09.09.52 H Rip out everything related to PC support as PCs are generally too non-standard to easily support.
- [x] 2025.07.03.03.57 H Change `user_options` into `chrome_autoplay` (`boolean`) as the current approach is close to stupid:
                         It is very difficult to explain to the end-user what to do and why this is so as it is presently.
- [x] 2025.07.07.10.58 H Fix the problem that `CUPS` appears to be reinstalled when doing `snap refresh`. (v0.23 on 2025.07.09)
- [x] 2025.07.07.12.06 H Make `KioskStart.py` move `~/.xsession-errors` to `~/.xsession-errors.old` as the former grows without limit.
- [x] 2025.07.07.11.43 H Remove the display of "LAN IP" in `KioskStart.py` - the end-user does not need to accidentally know this.
- [x] 2025.02.28.02.05 H The `TESTING` variable should use an environment variable rather than a hard-coded value (ELIMINATED).
- [x] 2025.07.06.23.16 H `KioskConfig.py` has no effect when launched from `/etc/rc.local`, probably because the devices aren't
                         ready yet.  Solution: Make **censored** `systemd` accept and run my service that runs `KioskConfig.py`.
- [x] 2025.07.07.01.27 H Verify that `journalctl -b -u init.scope -o short-monotonic --no-pager` does not complain about access
                         rights for the `KioskConfig` service.
- [x] 2025.07.07.01.58 U Security issue: The user's and Wi-Fi password is stored in plaintext in `KioskForge/KioskForge.kiosk`...
- [x] 2025.07.05.04.07 H Figure out why `wifi_boost` only works while forging the kiosk.  This is now part of `KioskStart.py`.
- [x] 2025.07.03.07.06 H Figure out why the kiosk power-save-disable script isn't applied when rebooting (more than once?).
                         It has run and it works when run manually, so move this code to `KioskStart.py` to ensure it works.
                         Systemd simply reports it as "loaded" and "dead", which is natural as it terminates after execution.
- [x] 2025.07.03.10.22 U Make Pi bunker kiosk and create ad-hoc stress test to be run for one month or until issues arise.
- [x] 2025.06.11.10.50 L Should we add a graceful shutdown feature to 'KioskOpenbox.py' (this appears to strictly mandatory).
- [x] 2025.07.03.02.03 U Fix `snap` issues: Apparently, `snap` updates in the *background* long after it has exited.  This can
                         occasionally lead to `snap` corruption as KioskUpdate.py reboots the kiosk while `snap` is updating.
                         Hmm, this *may* not be the cause of the `snap` VFS trashing that I have seen on the Bunker kiosk as the
                         documentation *claims* that `snap` does not update in the background.  It may be a race condition in
                         `KioskUpdate.py`.
                         This issue is most likely caused by the `KioskOpenbox.py` script trying to restart Chromium even after
                         `KioskUpdate.py` has SIGTERM'ed Chromium and X11.  `KioskUpdate.py` must watch for a shut-down file!
                         This has (hopefully) been fixed in v0.23 by introducing inter-process communication between
                         `KioskUpdate.py`, which created a signal file that `KioskOpenbox.py` watches for, and then
                         `KioskOpenbox.py` gracefully shuts down Chromium and terminates (after having removed the signal file).
- [x] 2025.07.03.02.15 U Stop Chromium *before* X11 is stopped.  The current code reverses this order, which is meaningless as
                         killing X11 will automatically cause Chromium to be killed, as far as I know.
- [x] 2025.07.03.04.02 H Create `cron` tasks as the very last time before syncing and rebooting so the kiosk doesn't start these
                         `cron` jobs while actively forging the kiosk.
- [x] 2025.05.03.13.17 H Rename `type` option to `mode` as it is (now) more a matter of an operating mode than a type of kiosk.
                         Dropped because it is meaningless busywork that doesn't add anything.
- [x] 2025.05.28.11.07 H Add feature to override one or more fields from the command-line (`device=pi5`, for instance).
                         Dropped because it will break the documentation that the `.kiosk` file itself is.
- [x] 2025.06.11.10.38 H Remove leftovers of IPv6 disabling code, this conflicts with task to support IPv6 fully.
- [x] 2025.05.28.11.14 H Document that PC kiosks need to be written with [Rufus](https://rufus.ie), not Raspberry Pi Imager.
                         Raspberry Pi Imager seems to generate a bogus boot device.
- [x] 2025.05.28.12.47 H Subiquity, minimal disk/swap configuration:
```json
    storage:
      layout:
        name: direct
        match:
          ssd: true
        swap:
          size: 0
```
- [x] 2025.05.15.04.34 H Fix snap cleanup in `KioskUpdate.py`: It does not remove old, useless revisions of upgraded snaps.
                         See https://www.debugpoint.com/clean-up-snap/ for more information.
- [x] 2025.04.26.09.45 H Re-enable `too-many-branches` in `pylintrc.toml` and fix `build.py` so that it doesn't fail anymore.
- [x] 2025.04.26.09.21 H Rename `setup.Settings` to `setup.Fields` AFTER `setup.Setup` has been renamed to `setup.Kiosk`.
- [x] 2025.04.26.08.20 D Rename `Setup.XxxField` to `Setup.XxxOption`; I decided to stay with "field" rather than "option".
- [x] 2025.05.09.05.38 H `KioskDriver.__init__()` should take the app name as a parameter to eliminate `self.version = ...`.
- [x] 2025.03.19.22.04 L Rewrite detector logic so that the known platforms are defined by a list of detector instances.
- [x] 2025.03.24.05.49 D Redo the `Logger` class so that it **only** uses Python's `logging` module as outlined in this article:
                         https://stackoverflow.com/questions/3968669/how-to-configure-logging-to-syslog-in-python
                         2025.04.11: I spent two hours trying to get this to work, but either got too much or too little output.
                         Syslog entries didn't appear at all and console output didn't work unless I used a simple `print`.
- [x] 2025.03.15.19.15 H Loading a configuration with missing values should auto-assign defaults and report suitable error(s).
- [x] 2025.04.04.16.13 H Make the box easier to deploy - allow the use of `poweroff` instead of `reboot` at the last stage.
                         Add `upgrade_post` option with one of two values: `shutdown` or `restart` to control the above.
- [x] 2025.04.27.20.32 H Finish up audio support for Pi5 (Pi5 has no jack and thus only supports `hdmi1` and `hdmi2`).
- [x] 2025.04.26.11.41 H A full list of supported locales can be found at
                         [Ubuntu Locales](https://manpages.ubuntu.com/manpages/noble/man3/DateTime::Locale::Catalog.3pm.html).
                         Please notice that you can select the Ubuntu version at the very top of the page.
- [x] 2025.05.03.08.08 H Stop the user session (Chromium, etc.) prior to running `snap refresh` and restart afterwards:
                         `sudo snap stop chromium; sudo snap refresh; sudo reboot`
- [x] 2025.03.21.20.26 H Add WIFI country code and configure it properly with both Cloud-Init and AutoInstall (it works?!).
                         It apparently only worked because I was only creating a 2.4G Wi-Fi network in my router.  There is a
                         bug report about this, but the cloud-init people refuse to add an option to set the wifi country code.
                         See https://github.com/canonical/cloud-init/issues/3926  Netplan supports this (`regulatory-domain: xx`).
- [x] 2025.04.27.20.37 H Add Python script, `KioskError.py`, which makes an archive of `kiosklog`, `.xsession-errors`, and
                         `.local/share/xorg/Xorg.0.log`.  Renamed to `KioskZipper.py` because `cmd.exe` Tab expansion got tedious.
- [x] 2025.04.07.03.38 H `KioskForge.py` crashes if you make the install medium twice with read-only files in the user folder.
- [x] 2025.03.27.20.15 H Would it be beneficial to create scripts on the host and simply copy them onto the target?  Almost there.
- [x] 2025.04.26.05.53 H Make the system maintenance mandatory.  Do journal cleanup as the first part of the daily maintenace.
                         The system maintenance cannot be mandatory for those PI4Bs that do not have NTP (time) access.
- [x] 2025.04.26.05.54 D Rename the `upgrade_time` option to `upkeep_time` so as to emphasize what it then will do.  DROPPED.
- [x] 2025.05.01.05.48 H Please explain how to use cron jobs reliably on a kiosk without internet access (no correct time)...
                         If no internet access, the kiosk always starts on the fictitious time of January 1st, 1970 00:00...
- [x] 2025.05.01.05.16 H Some users will want the kiosk to shut down, not reboot, after maintenance has completed.
- [x] 2025.04.26.07.19 H The system can only be rebooted through `upgrade_time`.  This is how it is for now.  No reason to reboot
                         if nothing has been upgraded.  No reason *not* to upgrade if there is internet access.  In short: Pi4Bs
                         that run without internet should probably never be rebooted, unless through `poweroff_time`.
- [x] 2025.05.01.06.43 H Should `vacuum_time` be re-introduced?  I'd prefer not to, but it does solve some problems.
                         No, it doesn't solve the problem that the clock is incorrect on PI4B without internet access.
- [x] 2025.03.09.05.18 D Try out [PyPy](https://github.com/pypy/pypy), it should support Tkinter.
                         Recommended by Alexandre ("pypy is just a python with jit").  Probably not relevant then due to lack of
                         intensive computing tasks.  The most important thing for KioskForge is that Python is easy to install.
                         PyPy cannot easily generate stand-alone executables so `PyInstaller` is better for now.
- [x] 2025.03.19.01.39 H Check if the kiosk supports audio playback at all (when `sound_card` is not `none`).  Yes, works great.
- [x] 2025.03.09.06.39 D Make KioskForge check that it is running on a supported Windows such as Windows 10+.  (WHY???)
- [x] 2025.03.27.15.15 H Add option to allow the installation of user-specified packages.
- [x] 2024.11.07.20.33 H Validate setup **much** better so that it can actually be relied on (blank or not is not good enough).
- [x] 2025.04.07.00.08 H Check out if any more options need to be optional.
- [x] 2024.04.23.14.45 H Remove everything related to the editor from the TUI version of KioskForge.  Let people use `Notepad` as
                         the TUI editor is broken anyway, the user can't input blank entries at all.
- [x] 2024.04.23.14.44 H Add "Kioskforge Kiosk file (.kiosk)" to the `New` menu of explorer so that users can create new kiosks.
- [x] 2025.04.26.02.06 H Use multi-line comments to explain each option, the current single-line style is inadequate.
- [x] 2025.04.26.06.27 H If the `hostname` option is blank, `KioskSetup.py` should generate a random host name.
- [x] 2025.04.26.07.25 H Ensure boolean settings are written as `false` or `true`, nothing else.
- [x] 2025.04.26.08.06 H Report all errors from loading a configuration file at once and with line numbers.
- [x] 2025.04.27.20.34 H Implement thorough, complete check of a `Setup` instance when loading it from disk.
- [x] 2025.04.27.05.56 H Rip out the editor from `KioskForge.py` and let the user use his/her favorite text editor instead.
- [x] 2025.04.28.04.18 H Implement and document constraints of `wifi_name`, `wifi_code`, `user_name`, and `user_pass`.
- [x] 2025.04.28.05.38 H Figure out why the `wifi_code` regex accepts more than 63 characters.  It doesn't, buggy test case...
- [x] 2025.04.28.07.57 H Do *not* bypass the `parse` method when assigning default values to `Field` instances! This can hide bugs!
- [x] 2025.04.28.01.47 H `Setup` must generate a host name and/or password if either of these is blank.  Nope, then they're invalid.
- [x] 2025.04.28.03.43 H Create `ChoiceField`, which accepts a list of choices that the option can take.
- [x] 2025.04.26.09.22 H Make pages on KioskForge.org that lists all valid locales, keyboards, and time zones and link to these
                         page from within each `.kiosk` file as the list of locales is hundreds of lines long, which makes the
                         `.kiosk` files insanely big (35KB+).  The link in `*.kiosk` has been made, the website needs work yet.
- [x] 2025.04.27.20.33 H Ensure `KioskSetup.py` properly handles the addition of Pi5, especially with respect to audio.  For
                         instance, we do not (yet) support overclocking the Pi5, so `KioskForge.py` needs to be fixed.
                         This has been fixed, which caused me to discover that KioskForge always used `cpu_boost=0` (a bug).
- [x] 2025.04.26.08.21 H Rename `Field.hint` to `Field.help` as the help text is now multi-line and an attempt of helping properly.
                         I did this, but `pylint` whined over the redefinition of a predefined Python symbol.  Reverted the change.
- [x] 2025.04.06.23.58 H Move `build.py` into its own, closed-source project (?), at least figure out what to do with it.
                         I went the other way around and moved the Inno Setup configuration file (`KioskForge.iss`) into Git.
- [x] 2024.04.23.22.25 H Enhance KioskForge to detect Ubuntu 25.04 installation medias so that a suitable error is reported.
- [x] 2025.04.15.05.03 H The `DEBIAN_FRONTEND` environment variable is *not* passed to the invocations of `apt`, etc.!
                         This is a left-over from the original Bash version, `AptAction` should set `DEBIAN_FRONTEND` instead.
                         I just tested and `DEBIAN_FRONTEND` *is* passed through `subprocess.run()` in *all* cases.
- [x] 2025.04.13.23.03 H `KioskStart.py` often starts without network.  Should it wait for this to come up if `network=always`?
- [x] 2025.04.09.05.43 H Solve the problem that some kiosks only have Wi-Fi during the forge process.  Recommend cabled network.
                         Also consider to add an option, `network=always|install` to make the kiosk forget Wi-Fi network after use.
                         Not a good idea, if the kiosk is taken back for maintenance.  Better as it is now, it works as it should.
- [x] 2025.03.16.06.03 H Rewrite all Bash scripts generated by KioskForge into Python3 scripts so as to allow access to the
                         configuration file (`KioskForge.cfg`) on the target kiosk so that the user *can* change a setting
                         simply by logging in, preferably using SSH, editing `KioskForge.cfg`, and then rebooting the kiosk.
- [x] 2025.03.27.16.55 H Investigate how to make minijack work even though is not recommended by most (requires an amplifier).
                         Works fine, just plug in a couple of amplifying loud speakers and it works just as expected.
- [x] 2025.03.27.17.38 H Make the kiosk configuration more flexible: Prepare for doing motion detector + custom script, etc.
                         This was solved by adding the `type=web|x11|cli` option and is in actual production use.
- [x] 2025.04.09.09.52 H Consider to add "stages": Stage 1 is host, stage 2 is first run, stage 3 is second run, stage 4 = poweroff.
                         No longer necessary, all kernels are now installed by using `apt-get dist-upgrade -y` in `KioskSetup.py`.
- [x] 2025.04.12.06.14 H `../bld/KioskForge.iss` - the RAMDISK path should be configured by `build.py`, not hard-coded.
- [x] 2025.04.13.06.45 H Make visual guide (with pictures) of how to make an installation medium using Raspberry Pi Imager.
                         Found one in the documentation for Raspberry Pi Imager, I've linked to it in the `README.md` file.
- [x] 2025.04.13.08.04 H Why does `journalctl --vacuum-time=30d` vacuum everything?  Probably NTP not synced time yet.
                         Change KioskForge to use `vacuum_size` instead of `vacuum_days`, the former does not need an RTC.
- [x] 2025.04.09.05.45 H Fix the annoying problem that the kernel is not always updated completely, because there may be more than
                         one in the package repository.  Either repeat upgrading until there are no upgrades left or use CloudInit
                         to perform the system upgrade.  Unfortunately, I have seen this time out at least once.
                         Fixed by using `apt-get dist-upgrade -y` instead of `apt-get upgrade -y` in `KioskSetup.py`.
- [x] 2025.04.13.09.07 U The `KioskUpdate.py` script does *not* wait for `apt` to release its lock files, if locked!
- [x] 2025.04.11.03.40 H Make MyPy check everything without any warnings or errors.  Finally, this worked with MyPy v1.15.
- [x] 2025.04.03.06.09 H Rewrite build batch scripts (`test.bat`, `test.sh`) into Python for portability and consistency.
- [x] 2025.03.28.12.23 H The auto-installation of `bcrypt` should specify a version to ensure continued operation for a while.
                         `bcrypt` is now bundled as part of the PyInstaller `.exe` file so this is no longer an issue.
- [x] 2025.03.29.21.11 H Rename `orientation` to `display_rotation`.
- [x] 2025.03.09.00.04 H As KioskForge grows, the need for it to run in a virtual environment probably does too.
                         Only if extra, non-standard packages are used such as `bcrypt`, which KioskForge uses.
                         As of 2025.04.09, `KioskForge` is bundled a single executable using `PyInstaller`.  No need for venvs.
- [x] 2025.03.19.07.35 H Protect against "injection attacks": Quote all user-supplied data passed to cloud-init, etc.  Bah.
- [x] 2025.03.27.18.37 H Make `KioskStart.py` responsible for configuring Pipewire (to give access to the `Setup` instance).
                         This should be done by the login shell, if possible, as people may want audio for non-browser-kiosks.
                         Create a new script, `KioskSound.py`, which handles the configuration of Pipewire.
                         This is done by the `KioskStart.py` script which doesn't have root priveleges (it works...).
- [x] 2025.04.07.02.31 H Consider to rename `upgrade_time` to `maintenance` or something like that.  Nope, it only does upgrades.
- [x] 2025.04.09.12.56 H Move `journalctl vacuum` to `KioskStart.py` so that is invoked on every boot, not on a preset time.
                         This is a good way to solve the problem that some kiosks never have network and thus no upgrades are done.
                         Nope, this is not a usable way as `KioskStart.py` runs as the created user, not as root.  Moved to its
                         own `@reboot` cron job.  This should ensure it is run whether or not there is any internet or not.
- [x] 2025.04.09.10.34 H Display the LAN IP on every boot, not just when forging the kiosk.  In some places, DHCP is volatile.
- [x] 2025.04.09.11.15 H Merge `KioskStartX11.py` and `KioskRunner.py` into one script called - ... - `KioskStart.py`.
                         Remember to update code that copies KioskForge around: `KioskForge.py` and `KioskSetup.py`.
- [x] 2025.03.27.18.25 H Check if the PI4B audio device names (`wpctl status --name`) are board dependent.
                         They are currently hardcoded in the `KioskStartX11.py` script generated by `KioskSetup.py`.
                         KioskForge works with audio on several different PI4B boards, so they are not board dependent.
- [x] 2025.04.07.09.24 H Make `build.py` export the correct version number to the Inno Setup compiler.
- [x] 2025.04.07.10.19 H Fix bogus hint about `vacuum_time` being set: that option no longer exists.
- [x] 2025.04.07.01.30 H How does `user_folder` work with the new installer?  I guess will be completely broken...
                         The solution is to work relative to the '.kiosk' file in `KioskForge.py`, allowing `user_folder=.`.
- [x] 2025.04.07.02.17 H Add support for the user double-clicking a `.kiosk` file in Windows Explorer (i.e. an argument).
- [x] 2025.04.07.02.03 H Use `.kiosk` as the extension of KioskForge configuration files instead of `.cfg`.
- [x] 2025.04.07.01.53 H Eliminate the `vacuum_time` option, this should be done as part `KioskUpdate.py` to keep things simple.
- [x] 2025.03.15.18.58 H Make the `wifi_boost` setting optional.
- [x] 2025.03.28.12.17 H Check out https://thisdavej.com/share-python-scripts-like-a-pro-uv-and-pep-723-for-easy-deployment/ to
                         see if this is something of value for the KioskForge project.  Not relevant when we use `PyInstaller`.
- [x] 2025.03.28.13.27 H Finish up the `GUIDE.md` document and make sure to document the more peculiar options such as `snap_time`.
                         Also, expand the `README.md` guide (perhaps an appendix) to explain each option in detail.
                         `snap_time` has been removed and is now integrated into the `KioskUpdate.py` script.
- [x] 2025.03.31.22.00 H It may be useful to start the kiosk using a systemd job instead of through `.bashrc`.  This would fix the
                         problem that the kiosk is started twice if you SSH into the kiosk machine.
                         I have spent hours on this - with no success whatsoever - so I dropped doing this for now.
- [x] 2025.04.03.06.51 H Figure out what to do about the `ship.bat` script; it really shouldn't be part of the public GitHub repo.
                         The `ship.bat` script is now part of the `build.py` script, which shouldn't be part of the repository.
- [x] 2025.04.04.16.13 H Add option `network` to allow disabling network completely, after forging is complete.  This should imply
                         `snap_time=`, `update_time=`, `wifi_name=`, etc.
                         This has been fixed with two changes: 1) snap is now updated in `KioskUpdate.py` and 2) `KioskUpdate.py`
                         now ignores the request to upgrade everything if there is no internet available.
- [x] 2025.03.29.21.12 H Introduce symbolic names for the four screen rotations: `none`, `left`, `right`, and `flip` (upside-down).
- [x] 2025.03.27.19.04 H Change `audio` option to be one of `none`, `auto`, `jack`, `hdmi1`, `hdmi2`.  Configure accordingly.
                         `auto` will only work on PCs, which I cannot develop nor test at this point in time.
                         This was done with the update that introduced `sound_card` and renamed `audio` to `sound_level`.
- [x] 2025.03.27.20.28 M Would it make sense to merge all target scripts into a single script to simplify exception handling? No.
- [x] 2025.04.04.16.10 H Support disabling snap updates using the `snap refresh --hold` command (let `KioskUpdate.py` do it).
- [x] 2025.04.04.17.23 H Snaps ought to be updated in the `KioskUpgrade.py` script, to make things simpler for the end-user.
- [x] 2025.03.31.16.20 H Rename `KioskStart.py` to something better, `KioskOpenBox.py` for instance.
- [x] 2025.03.31.20.31 H Handle the case that the kiosk has no internet graciously!  Internet is required for the forge process.
                         Check if the cron update jobs fail or what happens.  The update cron job now check if there is internet.
- [x] 2025.04.03.02.43 H Add option to enable/disable ARM CPU overclocking (enabled by default by Raspberry Pi Imager).
- [x] 2025.04.03.00.44 H Stop writing `KioskStartX11.py` dynamically, make it a driver like the other Python scripts.
- [x] 2025.03.27.10.19 H Power-saving should **not** be disabled in the `KioskOpenbox.py` script but in a systemd service!
- [x] 2025.03.31.22.28 H Add option (`offline`?) to let the user specify whether the system is expected to be online or not.
                         I think it is better to make KioskForge so that a forged kiosk can work in both states.
- [x] 2025.03.29.21.31 H Rename `data_folder` to `user_folder`?
- [x] 2025.03.29.22.38 H Rename `platform` to `device`.
- [x] 2025.03.29.20.53 H It still isn't possible to exit `KioskForge.py` if there are errors in the configuration.
- [x] 2025.03.29.20.58 H Errors during editing are first caught by the main menu, so the user drops out to it on errors...
- [x] 2025.03.29.21.02 H Add proper checks of all settings, especially `sound_card` and stuff that depends on other options.
- [x] 2025.03.27.18.57 H The output device should be user-selectable: HDMI1, HDMI2 or Jack. (on my Raspberry Pi 4B):
                         1. Jack: `alsa_output.platform-bcm2835_audio.stereo-fallback`.
                         2. HDMI1: `alsa_output.platform-fef00700.hdmi.hdmi-stereo`.
                         3. HDMI2: `alsa_output.platform-fef05700.hdmi.hdmi-stereo`
                         THE VALUES GIVEN ABOVE ARE PROBABLY DEVICE-SPECIFIC AND MUST BE FETCHED FROM `wpctl`.
                         The values are very unlikely to be valid for Raspberry Pi 5 (even if they work on 4B).
- [x] 2025.03.29.20.51 H Rename `audio` option to `sound_level`.  Introduce `sound_card`.
- [x] 2025.03.27.16.53 H Create `kiosklog` function early on so that the user can SSH in and follow the progress easily.  Document!
- [x] 2025.03.27.20.47 H Rewrite 'KioskLaunchX11.sh' Bash script into Python.
- [x] 2025.03.27.14.22 H New option: `ip_address`, could be used to let KioskForge "deregister" a known host in `known_hosts`.
                         This should be part of a `build` script or something, KF shouldn't mess around with the hosts' SSH files.
- [x] 2025.03.27.17.48 H Create `cron` job to clear the apt cache regularly: `apt clean`.  (This is done by the upgrade cron job.)
- [x] 2025.03.27.11.19 H Audio *is* broken in Chromium and KioskForge.  Works beautifully in Ubuntu Desktop 24.04.2/ARM64.
                         The problem was that the --no-installs-recommends option was given to `apt`.
- [x] 2025.03.20.03.51 U X11 does not always start up, if `audio=1`: it fails with the error from pipewire) shown below:
                         `Translate ID error: [-1] is not a valid ID (returned by default-nodes-api)`
                         This is partially solved by installing the `rtkit` package and enabling its `systemd` service.
                         [Translate console error](https://forums.gentoo.org/viewtopic-t-1168313-start-0.html)
                         [jackdbus syslog error](https://forums.linuxmint.com/viewtopic.php?t=408389)
- [x] 2025.03.20.04.07 H Pipewire audio does not appear to work (I don't have any suitable headphones at hand).
- [x] 2025.03.19.05.33 H Not sure if the `audio` kiosk settings work (`mouse` appears to work just fine).
- [x] 2025.03.19.04.59 H Investigate if `xrandr` is better at providing useful output than `xinput` (requires a touch screen).
- [x] 2025.03.26.05.41 H What about the case that there's both a mouse and a touch screen/panel?  `xrandr` only supports mice, but
                         the coordinate transformation given to `xinput` probably blows both to kingdom come.
                         The touch panel is now rotated using an X11 configuration file which does not apply to the screen.
- [x] 2025.03.26.12.19 H Set host name as the very first operation to avoid two different host names in syslog.
- [x] 2025.03.26.04.58 H Rename `invoke` to `invoke_text` globally.
- [x] 2025.03.24.03.18 H Why is `idle_timeout` written to the configuration file as a string, not as an integer?  Typo, fixed.
- [x] 2025.03.24.04.17 H Only modify `/etc/ssh/sshd.conf` to **require** a private key if a public key has been specified.
- [x] 2025.03.19.23.26 H Explore `cx_freeze` to generate a stand-alone `.exe` file that the end-user can run without having to
                         install Python and so on.  [cx-freeze](https://cx-freeze.readthedocs.io/en/stable/)
                         Decided to go with [PyInstaller](https://pyinstaller.org/en/stable/) instead as `cx_freeze` was way too
                         difficult to configure and make work as intended.
- [x] 2025.03.05.16.28 H Change `logger` local into a global variable so it is accessible everywhere (crude hack due to laziness).
                         (Dropped, no particular need for the above change.)
- [x] 2025.03.19.22.17 H Always use the name `KioskForge.cfg` for the configuration file so as to not confuse end users.
- [x] 2025.02.27.13.59 H Split the three Kiosk* classes into separate modules so as to be able to run `PyPi` without errors and
                         make KioskForge run as a [PyInstaller(https://pyinstaller.org/en/stable/) stand-alone executable.
- [x] 2025.03.22.00.24 H Python v3.x (until v3.15) uses Windows' code page, not UTF-8, as the default stream character set...
                         All streams **must** be opened with `, encoding='utf-8'`.
- [x] 2025.03.20.04.04 H Check `syslog` for errors from the installed packages, etc. so as to detect other possible problems.
- [x] 2025.03.19.09.11 H Separate `rotate_screen` `xinput` logic from `xrandr` logic as not everybody needs the former.
                         This makes the configuration of a kiosk rather error-prone as the user probably forgets to enable `xinput`
                         when enabling `xrandr` and vice versa.  For now, they work in unison.
- [x] 2025.03.15.19.00 H Uninstall the Ubuntu package `needrestart` as the kiosk always reboots after upgrading.
- [x] 2025.02.28.01.12 H Consider making a server in Python that the kiosks can report their IP and status to.  Use broadcasts.
                         Not necessary, the user can simply check his or her router UI for this information and even lock the IP.
- [x] 2025.03.19.04.35 H Investigate if this entry can be used for anything (not very likely):
                         [Get list of touch screens using `xinput`](https://gist.github.com/rubo77/daa262e0229f6e398766?permalink_comment_id=1763721#gistcomment-1763721)
                         I have already implemented similar code, which handles multiple touch screens as well as a single one.
- [x] 2025.03.19.04.53 H KioskForge fails to report an error if completely unable to identify the install image.
- [x] 2025.03.19.01.35 H Parse output of `xinput list` and keep all `Virtual core pointer` values but `Virtual core XTEST pointer`:
                         One person on the 'net reported that he or she had to use `Virtual core XTEST pointer` as the choice.
                         Filter out the two Raspberry Pi 4 devices (RPI5?) `vc4-hdmi-0` and `vc4-hdmi-1`.
                         This is the list of devices that need a transformation matrix to operate with a rotated display.
                         Consider or experiment with only keeping values that match `touch` (case-insensitive).
- [x] 2025.03.19.04.28 H Mark errors **much** more visible, possibly by writing three stars in front of them.
- [x] 2025.03.09.16.28 H Begin using [type_enforced](https://github.com/connor-makowski/type_enforced) globally in the project.
                         This *may* require installing the module via `pip`, but in that case the script should detect that the
                         module is missing and automatically install it (perhaps with a confirmation).
- [x] 2025.03.09.16.44 H I spent like fifteen minutes on trying out `type_enforced` and didn't manage to get it to work.  Most
                         noticably, it doesn't yet really support global enforcement, only per-class and per-function.  Looks good,
                         but probably needs a bit more work before I can use it as I plan to (on all of my code).
- [x] 2025.02.28.05.15 H Add support for Ubuntu Server (and Desktop) v24.04.2 to the operating system detector.
- [x] 2025.03.19.04.45 H TUI version: Suggest to save to same folder as was loaded from.  Don't generate a path.
                         The TUI version already does this, a path is only generated if a configuration wasn't loaded beforehand.
- [x] 2025.03.19.08.08 H Make the `xinput` configuration code in `KioskStart` use device ids rather than device names to avoid
                         the problem that device names either are not found or are listed twice by `xinput`.
- [x] 2025.03.19.01.03 H If using `bcrypt`, passwords can only be 72 chars in length.  Check this in the `Setup()` class.
- [x] 2025.03.15.19.53 H Add `rotate_screen` option: `0`=`normal`, `1`=`left`, `2`=`inverse`, and `3` = `right` (`xrandr` values).
- [x] 2025.03.16.05.34 H Change boolean configuration options into using `0` and `1` as their values instead of `n` and `y`.
- [x] 2025.03.05.16.29 H Figure out why `ExternalAptAction.execute()` does not work when the `lsof` code is enabled then enable it.
                         An `InternalError` exception was thrown in `Result.__init__()` when `status` was zero and `output` empty.
- [x] 2025.03.05.16.35 H Investigate if background `apt` services can be temporarily stopped while running `KioskSetup.py`.
                         Not necessary, I finally found and removed the incorrect parameter check in `Result.__init__()`.
- [x] 2024.11.14.14.00 H Make the script fail graciously if it can see a Linux media but not recognize the version.
- [x] 2025.02.27.16.49 H Remove explanatory comments from configuration files (people use the TUI/GUI to edit these values).
- [x] 2025.02.28.00.56 H I believe I left the Pi on yet it was off after five hours.  I'll try again over the night.
                         This issue has not been recreated, but it *may* be caused by the idle timeout code.  Perhaps a process
                         that is not closed down correctly or Chromium that crashes when restarted.
                         X11 left this error in its log file (`.xsession-errors`):
                         `XIO: fatal IO error 4 (Interrupted system call) on X server ":0" after 4801 requests (4798 known processed) with 0 events remaining.`
                         After which X11 seems to have crashed, pulling down the entire kiosk (into a dead state).
                         I reread the code in `KioskStart.py` and an assignment statement was missing, possibly causing the issue.
                         I am going to make a new kiosk and leave it running through the night.
                         04:25 So far, the box has run without issues, I am confident that the missing assignment statement was the
                         cause of the X11 crash because it meant that a dead process was occasionally attempted killed.
- [x] 2025.02.28.01.44 H I observed cloud-init report "ERROR: Timeout was reached" (?), which could indicate that I am giving
                         cloud-init too much work during the initial boot.  I am going to disable cloud-init upgrades for now.
                         Remember to disable upgrades when using autoinstall.yaml (Subiquity).
- [x] 2025.03.03.15.10 H Make the script report no active internet connection loudly and clearly.
- [x] 2024.11.21.13.58 H Make the script use Linux' 'syslog' facility for logging instead of a local log file.
- [x] 2024.11.08.11.09 H Ask the user if he/she wants to save the changes after having modified the setup (it already does this).
- [x] 2024.11.07.20.27 H Extract all client-dependent options and make them part of the `Setup` class' information:
	1. Cron job, vacuum logs, daily run time (`vacuum_time`).
	2. Cron job, vacuum logs, days (`vacuum_days`).  Default: 7 days.
	3. Cron job, update, upgrade, clean, and reboot the system (`upgrade_time`).
	4. Cron job, shut down the machine (`poweroff_time`).  If blank, no poweroff.
- [x] 2024.11.03.14.28 H Figure out how to autostart `KioskSetup.py` (KS) while having a tty (systemd unit or boot stage)?
                         Works, but KS messages are interleaved with the console login prompt, and so on.  Not very pretty.
                         A preferable solution is to run KioskSetup.py as a quiet script that logs everything reliably.
                         This has been implemented, in March, 2025, as a permanent feature by setting `AUTOSTART` to `True` as this
                         simplifies life enormously for the end-user who no longer needs to log into the kiosk machine to start the
                         configuration process.
- [x] 2024.10.30.13.29 M Figure out a safe way to erase a PC disk quickly prior to installing Ubuntu Server (TOO DANGEROUS).
- [x] 2024.10.30.13.25 H Clean up Logger and console output so that no empty lines appear.
- [x] 2024.10.30.13.25 H Write Lines class, which handles the task of merging lines correctly.
- [x] 2024.10.30.13.26 H Determine the cause of odd error with last few lines of `.bash_startx` missing.
- [x] 2024.10.30.13.34 H Delete line 1372 (`open("lines.txt", ...).write(...)`).
- [x] 2024.11.08.17.38 D Introduce `IntervalField` class to handle the `snap` time interval (`snap` is more advanced than that).
- [x] 2025.02.22.13.58 H Rename the `KioskMaker` project to something else - the name is already taken by an Italian entity.
                         Names such as `KioskBuilder`, `KioskSetup`, `OpenKiosk`, `Kiosk Master` were all taken but `KioskForge`
                         turned out to be free, according to Google, so I chose that and have registered the .org domain already.
- [x] 2025.02.26.11.54 M Investigate [Open Kiosk](https://openkiosk.mozdevgroup.com/).  It might be worth a try!  Too complex!
- [x] 2025.02.27.17.21 L Make the script invoke `Raspberry Pi Imager` directly so that the burning step is eliminated:
                         "c:\Program Files (x86)\Raspberry Pi Imager\rpi-imager-cli.cmd" --cli --disable-verify --disable-eject --enable-writing-system-drives "c:\Users\Mikael\Downloads\ubuntu-24.04.2-preinstalled-server-arm64+raspi.img.xz" \\.\PhysicalDrive2
                         This requires finding the physical path of the USB key, which can be done with `wmi` for Python, but I am
                         not happy about the prospect of the user accidentally deleting a drive with valuable data, so this is dropped.
                         Furthermore, it will require the installation of two additional packages for Python, something I doubt the
                         average KioskForge user will be capable of.
