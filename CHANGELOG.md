# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/), and the project uses [Semantic Versioning](https://semver.org/): new features bump the middle number (1.1.0 → 1.2.0), fixes bump the last (1.1.0 → 1.1.1), and the first number changes for a major redesign or for changes that break existing settings or saved sequences.

## [Unreleased]

## [2.17.1] - 2026-12-24

### Fixed
- **Local mode: the older pumps (firmware 4.1.2) can sign in again after a long time offline.** They were answered in
  plain text, which they don't take: like the newer ones, they only accept the Jebao cloud's own reply. That went
  unnoticed because a pump that was cut off briefly reconnects without signing in, but one that had to sign in (the
  app closed for hours, or a while on the Jebao cloud) kept asking and never came back. The app now fetches the reply
  once over its own internet and keeps it, for every pump.

## [2.17.0] - 2026-12-20

### Added
- **Local mode: run the pumps with no internet.** The computer wired to the pumps' router can stand in for the Jebao
  cloud: tick *Local mode* under Settings → Pump connection on that computer. The pumps then sign in to it instead of
  the cloud, and the app runs every pump through it. Commands reach a pump in well under a second (through the cloud
  they took from 1 to 20 s), and each one is confirmed by the pump. The router must send `usapi.gizwits.com` and
  `usm2m.gizwits.com` to that computer (two DNS entries); while it does, the pumps can't reach the Jebao cloud, so
  other computers can't run them. Local mode is set per computer, and every other computer keeps using the cloud.
  Both kinds of pump work. The older ones (firmware 4.1.2) only run their motors while they are signed in to a
  cloud, and being signed in to this computer is enough. The newer ones (4.1.4) need their sign-in reply from the
  Jebao cloud once: the app fetches it over its own internet the first time and keeps it in the settings folder.
  A pump that checks for new firmware is always told there is none.
- The status bar says *Pumps: 10/10 online (local)* in local mode, Settings shows how many pumps are signed in, and
  Copy Diagnostics says which connection is in use.

### Fixed
- A pump known only by its ID (no name from the cloud yet) no longer makes the Rack tab fail to draw; its ID is shown.

## [2.16.0] - 2026-12-06

### Added
- **Resume a run where each channel stopped.** After a run fails or is stopped, *Resume where it stopped…* on the
  Running page (or *Resume the run picked…* under Recent runs, also after the app was closed) shows where each channel
  picks up, e.g. "CH4: picks up at step 5 · Dose 20 mL · 16.7 mL of 20 mL left", and carries on from there: finished
  steps are skipped, a pumping step that was cut short pumps only what's left, a timer that was cut short runs again,
  and a Wait for me asks again. The run history now keeps what each channel finished and how much of a step went in.
- **Clearer staccato progress.** While a staccato step runs, each channel says which burst each head is on (*burst 3
  of 10, pumping* or *burst 3 of 10 done, next in 0:42*) and shows *BETWEEN BURSTS*; the progress grid shows *▶ 3/10*;
  Manual tab tiles show *Burst 4/10 · 0:05 left* or *3/10 done · next 0:42*; and the log has a line per burst. A head
  between bursts keeps its channel for its next burst.
- A stopped channel's card says how much of its step had gone in.

## [2.15.3] - 2026-12-06

### Fixed
- **A short cloud hiccup no longer fails a run.** When the cloud timed out on one head's OFF, the next head in the
  same channel failed at once ("…is already pumping into CH2"), because that OFF wasn't confirmed yet; the app's retry
  got it through 20 s later (2026-12-06, an SPE run on Continuous Column). Now a head waits up to 90 s for such an OFF
  to be confirmed, then starts. Nothing starts while it waits, and a head that is really on still stops the step.

## [2.15.2] - 2026-12-06

### Added
- **Pump safety limits, one list of every pump.** Settings → Pump safety → *Pump safety limits…* (also in the Rack
  tab, next to the pump you clicked) shows each pump with *Default*, *No limit* or *Run, then rest* and two boxes:
  run 30 min, then rest 10 min. The default for pumps left on Default is set there the same way. Pumps with a limit
  wear a badge in the Manual tab (⏱ 30 on · 10 rest).

### Changed
- **Limits are per pump and say run and rest.** The Rack tab's four per-head limit menus are gone: a pump's limit
  covers its four heads, and its rest is its own instead of coming from the default's window. Log lines, the badge
  and Settings say "30 min on, then 10 min rest" instead of "30 min in any 35 min". Limits set before keep working:
  older versions read a pump's run time as before, with the default's window.

## [2.15.1] - 2026-12-06

### Added
- **Settings → Pump safety says what the limit means**: under the two numbers, a line such as *A head that pumps
  nonstop runs 30 min, then rests 10 min*. For 30 min on and 10 min of rest, enter **30 min in any 35 min**.

### Changed
- **A dose with 2 min or less left when it reaches its on-time limit finishes** instead of resting. A head had
  rested 35 min to pump its last few seconds. A new dose on a head whose time is used up still rests first, and
  the Sequencer's Preview counts it the same way.

## [2.15.0] - 2026-12-03

### Added
- **Staccato in the Manual tab.** Tick *Staccato* under the amount to dispense in bursts with the motor off
  between them, as a Staccato step does in a sequence: set the burst (mL, or seconds in Time mode) and the
  pause. Each head pumps its bursts at its own rate; the last burst takes what's left over. A head between
  bursts shows *Next burst in m:ss* on its tile and keeps its channel for its next burst. Pause stops its
  clock, and Cancel or Emergency Stop ends the dose there. The panel shows how many bursts and how long each
  head takes from start to finish; more than 5,000 bursts are refused.

### Changed
- **Emergency Stop is in the top bar**, next to Refresh and Settings, instead of at the bottom of the window.

## [2.14.1] - 2026-11-27

### Fixed
- **The update's signature check uses Git's own `ssh-keygen` first on Windows.** The one in Windows'
  System32 folder can hang while checking a signature when the app runs in an SSH session (seen on BMAX);
  Git's copy doesn't. Elsewhere, and on Windows computers without Git's copy, nothing changes.

## [2.14.0] - 2026-11-25

### Security
- **Updates install only signed releases.** The release's commit must be signed with one of the keys in
  `.github/allowed_signers`, checked against the copy this computer already has, so a new release can't add
  its own key. If it isn't, the update window says why (not signed, signed with a key that isn't listed, or
  it couldn't be checked) and the app stays on the version it has. The check starts with this version: the
  update *to* 2.14.0 is still installed the old way. It needs OpenSSH's `ssh-keygen`, which Windows 10/11,
  macOS and Git for Windows include.
- git and pip now run without any `GIT_*` settings from the environment (`GIT_CONFIG_*` can make git run
  commands).

## [2.13.1] - 2026-11-21

### Changed
- The data folder is now the app's own SyncThing folder, `~/SyncThing/Jebao Pump`, instead of
  `Jebao Pump` inside the shared `~/SyncThing/UAkron Playground` folder (retired in November 2026).
  A computer that has only the old folder keeps using it until SyncThing brings the new one.
  `UAKRON_DATA_DIR` (the folder that holds the app's data folder) now defaults to `~/SyncThing`.

## [2.13.0] - 2026-11-05

### Added
- **Run only the channels that have samples.** Run now and Add to queue (also Add to queue from the list of saved sequences) first ask "Which channels have samples?", with a tick box per channel grouped by stack.
  - Untick the empty channels and they're left out of every step for that run, including their Wait for me and Sync steps. A step on none of the ticked channels is skipped. The sequence itself isn't changed.
  - The picker starts from your last choice for that sequence. It shows the time and the liquid needed for the channels you picked, and the problems check only those.
  - The queue, the start of the System Log and the run history say which channels were left out. A sequence that uses one channel doesn't ask.

## [2.12.1] - 2026-11-04

### Fixed
- **Adding, duplicating or deleting a step no longer flashes small windows.** In the Sequencer, each of these briefly opened and closed several small windows (most visible on Windows), which made the change slow. The step settings on the right are now redrawn once per change instead of twice.

## [2.12.0] - 2026-11-02

### Added
- **Lab Manager, a Discord bot of your own, for fewer messages** (Settings → Discord → Notifications… → Lab Manager bot). It replaces the webhook's one message per event with:
  - **One live card per run**, updated as the run goes: each channel's step, rests and time left. It has **Pause all / Resume all** and **Stop run** buttons (Stop asks you to confirm). When the run ends, the card shows how it went and what each head delivered. It is deleted after 7 days (adjustable, or never).
  - **A short ping only when the run needs you**: a Wait for me step (with its message), a failed run, a head that can't be confirmed OFF, or a pump offline while in use. The ping is deleted once it's handled.
  - **Continue from Discord**: a Wait for me step with **Allow Continue from Discord** ticked gets a Continue button for each waiting channel. It's off by default, for steps that need you at the bench.
- Only the Discord users you list may press the buttons. Each press is checked against what the run is doing at that moment, and written in the System Log with the person's name.
- After a crash, the next start deletes leftover pings and marks the unfinished run's card as closed.
- The webhook still works as before, for anyone without a bot.

### Security
- The bot token is kept in `secrets.json`, never logged and left out of Copy Diagnostics. If two computers use the same bot, each one only answers its own buttons.

## [2.11.0] - 2026-11-02

### Added
- **Checks for each sequence** (Checks…, next to Preview timeline in the Sequencer). Each sequence keeps its own:
  - **Two heads pumping into the same channel at once**, for example JP 1 · CH1 and JP 2 · CH1, both into column 1: Stop the run (the default), Warn or Allow. Stop marks it in Before you run, asks "Run anyway?", and stops the run if it happens anyway, say because of a dose started in the Manual tab.
  - **A pump the sequence uses is offline**: Warn (as before) or Ask before running.
  - **Calibration age**: how old a calibration may be (30 days by default), and whether an old or missing calibration warns, asks before running or isn't checked.
  - The checks go with the sequence when you save, rename, duplicate, export or import it.
- **The Manual tab starts one head at a time in each channel** (Settings → Pump safety, on by default). If two selected heads pump into the same channel, or another head is already pumping into it, nothing is started and the app says which heads clash.

### Changed
- **Wait for me no longer opens a pop-up.** The orange bar at the top shows the step's message, and the app's taskbar button flashes (on a Mac, its Dock icon bounces).
- **A sequence that pumps two heads into one channel at once now asks before it runs, and stops when it gets there.** To run it that way on purpose, set its Checks… → Two heads pumping into the same channel to Allow.

## [2.10.0] - 2026-11-02

### Added
- **Discord notifications** (Settings → Discord → Notifications…). The app can post to a channel on your Discord server, so you know what's happening when you're away from the computer. It posts when:
  - a channel reaches a Wait for me step, with the step's message;
  - a run fails, is stopped or finishes (with the mL each head delivered and what's next in the queue);
  - a head still can't be confirmed OFF after a minute, and again when all are clear;
  - a pump goes offline while one of its heads is on or a run is using it, and when it's back;
  - a head rests for its on-time limit.
- **Pings:** each event can ping you (or a role) on your phone. By default, Wait for me, failures, heads not confirmed OFF and pumps going offline ping you; the rest are posted quietly. Only the person or role you set can be pinged, whatever a step's message says.
- **Send a test message** checks the webhook before you rely on it.
- Discord only receives messages. It can't control the pumps.

### Security
- The webhook URL is kept in `secrets.json` with your Jebao login. It never appears in the System Log or in Copy Diagnostics. Pump IDs and MAC addresses are never sent to Discord.

## [2.9.0] - 2026-11-02

### Added
- **Each stack has its own CH numbers.** Stack A's heads are CH1–4, Stack B's CH5–8, Stack C's CH9–12 and so on. The numbers show on the Manual and Calibration tiles, in the Rack tab's Names panel, in the System Log and in the Sequencer. Pumps not in the rack stay CH1–4. Each pump is still sent its own channel, 1–4.
- **The Sequencer runs each CH number as its own lane**, so two stacks give eight lanes.
  - Stack B's heads run side by side with Stack A's, instead of waiting for them in the same lane.
  - Wait for me, Sync columns, Wait (timer), Pause and Skip pick from CH1–CH8.
  - The Running view shows a card and a progress column for each lane.

### Changed
- **Saved sequences do what they did before.** A Wait for me, timer, sync or Run sequence step made before this version applies to the same channel on every stack that the sequence pumps on. For example, a step on CH1 in a sequence that uses both stacks covers CH1 and CH5, as when they were one lane. To limit it to one stack, pick its channels again in the step's settings.

## [2.8.0] - 2026-11-02

### Fixed
- **Renaming pumps in the Rack tab could crash the app.** Typing a pump or head name and then clicking a stack name or a pump's × button closed the app at once. This had been possible since 2.0.
- **A name typed for one pump was lost** if you clicked the next pump before leaving the name box. It's now saved to the pump you typed it for.

### Added
- **Each pump's name in the Jebao app** (its own name on the Jebao cloud, set in the Jebao Aqua phone app) shows next to the name you gave it:
  - under each pump in the Rack tab and on the Manual tab's pump cards;
  - in the Rack tab's Names panel, with the pump model and MAC address;
  - in the connection report and in the Sequencer's head picker.

### Changed
- **The on-time limit choices in the Rack tab say what Default means**: "Default (30 min)" or "Default (off)". A note under them gives the window, and says that a head's own limit applies even when the default is turned off in Settings → Pump safety.

## [2.7.0] - 2026-10-30

A new Sequencer tab. Your saved sequences carry over and run as before.

### Added
- **Build view.**
  - **Steps as cards.** Each card shows the step's type, a plain description ("Dose 6 mL · Condition", "EtOH → Col 1–4 (JP 1 · CH1–4)") and how long it will take. Flags show steps that run in the background, rest for the on-time limit or have a problem.
  - **Easier editing.** Drag cards to reorder them, and select several to copy, paste, duplicate or delete. Undo and Redo, plus keyboard shortcuts (Ctrl+Z, Ctrl+Shift+Z, Ctrl+S, Ctrl+D, Ctrl+C, Ctrl+V, Alt+↑/↓, Delete).
  - **Step settings on the right.** Pick the step type and give it a label. Pick heads by name from the rack, from any pumps in one step; dashed means not calibrated and grey means offline. Set an amount by volume or by time (min : s), the bursts and waits for Staccato, and the channels for timers, waits and syncs. Every step shows an estimate.
  - **"Before you run" checks.** Heads not picked, missing or old calibrations (over 30 days), offline pumps, rests for the on-time limit, missing sub-sequences, and the liquid needed.
  - **Saved sequences.** Search them, and see each one's steps, time and last run. New, Duplicate, Rename (sequences that run it keep working), Delete, Export and Import.
  - **Your work is kept.** The sequence you're editing is saved as you go, with an "Unsaved changes" marker until you press Save.
- **Preview.**
  - The total time with and without the on-time limit, and the finish time for any start time.
  - When you'll be needed (the first Wait for me step), and the liquid to prepare.
  - A timeline per channel showing pumping, bursts, rests, waits for you, timers and sync waits.
  - A table per head: rate, volume, pumping time, resting time and checks.
  - Nothing is sent to the pumps.
- **Running view.**
  - The run's state, elapsed time, time left, finish time and progress, with Pause all / Resume all, Skip step and Stop run.
  - A card per channel: its current step, burst count, mL delivered so far, resting countdown and next step, with its own Pause, Skip and Continue.
  - A step × channel progress grid, what's queued next, and recent runs.
- **Skip a step** on one channel or all: its heads turn off and the channel goes on with the next step.
- **Pause one channel** (or all): its heads turn off and its timers stop until you resume. Waits for you and syncs aren't affected.
- **Run history.** Every run is saved with its times, how it ended, where a stopped run had got to and what it delivered, in `runs-<computer>.jsonl` in the log folder.
- **Queue controls.** Move queued runs up and down or remove them, and tick "Pause the queue after this run" to hold the next one. Stop run pauses the queue. A run that fails or is stopped pauses it too, so the next run doesn't start on its own. **Run now** starts a sequence next, even when the queue is paused; the rest stay paused.
- **Messages on Wait for me steps.** Write what to do at that step, such as a manual setup change ("Move the sample lines to the collection tubes"). When a channel gets there:
  - The message pops up in a window that stays on top, with **Continue** for every channel waiting at that step, and **Not yet** to close it while the run keeps waiting.
  - It's also shown in the orange bar, on the channel's card in the Running view, on the step's card, in the Preview and in the System Log.
- **Wait for me** can play a sound, and the orange bar now names the step ("Waiting for you: CH2 … (step 4: Check no column ran dry)"), with **Continue** buttons.

### Changed
- **Step types renamed.**
  - Pause → **Wait (timer)**.
  - Pause (User Review) → **Wait for me**.
  - Wait for All → **Sync columns**.
  - Run Sub-Sequence → **Run sequence**.
  - Dose (Async) and Staccato (Async) → **Dose** or **Staccato** with **Run in the background** ticked.
- A step can use heads on several pumps. Each channel runs its own heads, side by side, as before.
- A step with a problem (no heads, 0 mL, a 0 mL burst, more than 5,000 bursts, or no flow rate for a volume) now stops the run with an error instead of pumping something else. You're asked before a sequence with problems starts.
- A step whose head is still busy (a background step or a manual dose on it) waits for it to be free.
- A sync inside a sub-sequence works now. Before, it could wait for ever.
- Steps that version 2.6 and older can't run exactly (more than one pump, or a dose by time) are saved so that an older copy of the app sharing the same settings stops at them and waits for you, instead of pumping the wrong head. Update every computer that shares settings.

### Fixed
- **Skip, Stop or Emergency Stop just as a head was turned on could leave it running.** The ON could reach the pump after the OFF. A cancelled command now waits for its request to finish before the OFF is sent, and a cancelled ON always ends with the head turned off.
- **An OFF cancelled before it was sent** (for example by pressing Stop twice) is now still sent.
- **The pump guard could turn a head back on just after its dose ended.** The guard re-sends ON when a pump reports a head OFF mid-dose, and that ON could land after the dose's final OFF. It now checks, just before sending, that the dose still wants the head on.
- **"Sequence completed successfully" was logged after an Emergency Stop.** The log now says how each run ended.

## [2.6.0] - 2026-10-28

### Added
- **One copy at a time.** Opening the app while it's already running brings the open window to the front instead of starting a second copy, so two copies can never send the same pumps different commands. Restart App and Update and Restart work as before.
- **Open Log Folder** and **Copy Diagnostics** in **Settings → App**. Copy Diagnostics copies the version, this computer's setup, the number of pumps, whether a balance is connected and the end of the error log, ready to paste into a GitHub issue or an email. Your Jebao login, pump IDs and MAC addresses are left out.
- **Check for updates when the app starts**: a checkbox in **Settings → App**, on by default. Untick it to skip the check at start-up; **Check for Updates** still works.
- **The window remembers its size and position** on each computer, and where you left the dividers above the System Log and beside the Sequencer's list. The first time, it opens full screen as before.

### Changed
- **One file to double-click.** The first time, `Launch_Windows.bat` / `Launch_Mac.command` set the app up themselves (they create the `.venv` folder and install what the app needs, which takes a minute or two), then start it. `Setup_Windows.bat` / `Setup_Mac.command` are now only for repairing or reinstalling.

## [2.5.0] - 2026-10-27

A pump head was left running overnight and burnt out its resistor. This release makes sure no head is left running, and that none runs too long.

### Fixed
- **Sequence steps ignored a failed OFF.** A Dose or Staccato step that couldn't turn its head off (Wi-Fi drop, cloud error) didn't retry or say anything, so the head kept running.
- **A sequence stopped by an error left other channels running.** The other channels' doses were cut off without an OFF.
- **A manual dose whose ON reply timed out was never turned off.** The app reported "couldn't start", but the pump had started.
- **An OFF sent while a pump was off Wi-Fi was lost**, so the pump kept running after it reconnected.
- **Emergency Stop didn't stop Async Dose/Staccato steps.** A staccato waiting between bursts started its next burst.
- **Calibration gave up on a head that wouldn't stop** after three quick tries.
- **The app stopped checking the cloud after a failed login** until Refresh was pressed. It now keeps trying in the background.

### Added
- **Pump guard.**
  - **OFF until it works.** Every OFF is retried, with growing gaps, until it gets through.
  - **Pump reports.** Every 30 s the app reads each pump's own report of its heads. An OFF only counts once the pump confirms it, and any head running that the app didn't start is turned off and logged (a lost OFF, a pump that reconnected, the phone app, or left over from before the app started, which is also checked at start-up).
  - **Forgotten heads.** A head left on with nothing in the app running it is turned off.
  - **Red bar.** While a head isn't confirmed off, a red bar names it, with an "I've switched it off" button. Closing or updating then asks first.
- **On-time limit.**
  - By default a head may run at most **30 min in any 60 min**. Change it in **Settings → Pump safety**, or give a head its own limit or none in the **Rack** tab.
  - A dose or sequence step that reaches the limit turns the head off to rest, then carries on, so the full volume still goes in, just later. The tile shows "Resting · back in m:ss".
  - Calibration skips a head without enough on-time left, and says when to redo it.
- **ON that won't go through.** If a dose can't turn its head on after three tries, the step stops with an error instead of counting down as if it were pumping.
- **Emergency Stop** also refuses any ON for 15 s, and cancels Async steps and manual doses.

## [2.4.0] - 2026-10-26

### Added
- **Pump Wi-Fi watch.** Every 30 s the app asks the Jebao cloud which pumps are online.
  - The tiles update without pressing Refresh, and a **Pumps: 9/10 online** count sits in the bottom-right corner (orange when any are offline).
  - Each drop and reconnection goes in the System Log, with how long the pump was gone.
- **Connection report.** Click the count, or go to **Settings → Pump Connections**.
  - For each pump: whether it's online and since when, drops in the last 24 h and 7 days, time offline, the longest outage, when it was last seen online, and its MAC address (for router address reservations).
  - How quickly the cloud has been answering, and **Copy report** to paste the table elsewhere.
  - Tips for travel-router settings.
  - The history is kept on each computer in the log folder (`connection-<computer>.jsonl`), for as long as the System Log.
- If this computer itself can't reach the cloud, the app says so once, and again when it's back, so a PC or internet problem isn't mistaken for the pumps dropping.

### Changed
- When the cloud session runs out (the app left open for days), the app logs in again by itself instead of failing the pump checks.

## [2.3.1] - 2026-10-21

### Changed
- **Calibration results table:**
  - Columns now get sensible widths, with units in the headers (Rate mL/min, Change vs old, R², Steady, Delays start / stop, Old mL/min).
  - The Result column takes the spare room and shows why a head failed, or how late the pump started or stopped.
  - Accept and Redo are small buttons instead of one stretched across the row.
  - The new **Change vs old** column shows how far the new rate is from the one saved before.
- On narrower windows the live chart sits above the results instead of beside them, so the table gets the full width.
- The head being calibrated says what it is doing in the results table: settling, waiting for a still reading, turning the pump on, or running.

### Fixed
- While the cloud was still confirming ON, the live view said "Running · 0.00 mL" with an empty chart. It now says "Turning the pump on…".

## [2.3.0] - 2026-10-21

### Changed
- **Automatic calibration now saves the flow rate from the fitted line (the slope).** It used to save the Δmass rate (mass delivered ÷ commanded on-time).
  - Real runs showed the pumps starting up to 11 s late and stopping up to 19 s late after the app sent ON and OFF. These delays changed from one command to the next, so the Δmass rate of one head moved 16 % between tries while its slope moved 0.7 %.
  - The slope is the pump's own rate; the delays come from the cloud, not the pump.
- **A head passes when the line fits well (R² ≥ 0.99) and the flow was steady.** Steady means lines through the first and second half of the run agree within the tolerance (2 % by default).
  - Before, a head had to have its slope and Δmass rate agree, which mostly measured cloud delays.
  - The tolerance setting is now called **Steady within**. A saved value carries over.
- **The ignore margins are counted from when the flow really started and stopped**, not from when ON and OFF were sent, so a late start or stop can't put still readings into the fit.
- **Before and after each head, the routine waits until the balance reading is still**, not just for the settle time. A pump that stops late, or a drip, can no longer spill into the next head or the end mass.
- **The results table shows** Rate, R², Steady and **Delays**, the start/stop delay of each head; long delays are shown in amber, with a tooltip.
- **The CSV adds** the delays, the steadiness and the stretch used for the fit. The Δmass rate stays in it, for the record.

### Fixed
- The calibration chart's time axis started at "0 s" although it begins with the settle before ON. It now shows the real times, with dotted lines where ON and OFF were sent.

## [2.2.0] - 2026-10-20

### Added
- **Hide** button on the System Log: shrinks it to one line showing the latest message, to give the tabs more room. **Show** opens it again, and the app remembers your choice.

### Changed
- Calibration tab: the rack, the live chart and the results scroll together in one area, so each gets its full height, instead of being squeezed into a split. The rack's name, the quick-select buttons and the tile size stay at the top.

## [2.1.0] - 2026-10-20

A new Calibration tab that works like the Manual tab, with automatic calibration using a balance.

### Added
- **Automatic calibration with a balance.**
  - Select heads on the rack (or press **Uncalibrated** or **All**), put their outlets in one beaker on the balance, and press **Calibrate**.
  - Each head runs on its own until about the chosen volume has arrived, with a settle before and after.
  - The app compares the **slope rate** (a straight line through the readings, leaving out the start and end) with the **Δmass rate** (mass delivered ÷ density ÷ on-time). A head passes when they agree within 2 % and R² ≥ 0.99, and its Δmass rate is saved. Every limit is adjustable.
  - Heads that miss are redone (twice by default), then left for you to **Accept** or **Redo**.
- **Live view.** A chart of mass against time with the fitted line, the current rates, time left, and a results table. You can pause after the current head or stop.
- **Balances.** Mettler Toledo (MT-SICS, asked for each reading with `SI`) and Bonvoisin (continuous output), at 9600 baud, 8N1. The port list refreshes when you plug the balance in. Needs the new `pyserial` dependency, which an update installs.
- **A record of every run.** Saved in the data folder under `calibrations/`: one row per try, plus the raw balance readings.
- **Safety stops.** A head with no flow is marked and skipped. A pump that won't start or stop, or a balance that goes quiet, stops the run. Emergency Stop, or Cancel on that head in the Manual tab, stops it too. Queued sequences wait until the calibration has finished.
- **Asks before closing.** Closing the app while a sequence, dose or calibration is running now asks first, and stops every pump if you go ahead.

### Changed
- **Manual (timed run) calibration** now uses the same head selection.
  - Run any heads, on any pumps, for a set time, then enter what each delivered (mL, or grams of water, ethanol, methanol or isopropanol) and save.
  - Tubing sizes are no longer asked for; saved values are kept.
  - Water's density is 0.997 g/mL (it was 1.000).
- **Tile size** is shared by the Manual and Calibration tabs.
- A head being calibrated shows as running on the Manual tab. **Cancel** there stops the calibration; **Pause** doesn't apply to it.

## [2.0.1] - 2026-10-20

### Fixed
- Updating could sit on "Updating…" for up to 15 minutes with no sign of progress, mostly on Windows, where the app runs without a console. The dependency install now runs under the normal `python.exe` and never waits for input. It also shows what it's doing as it goes, along with how long it has been running, and gives up after 10 minutes (downloading after 2). Anything that stops it puts the app back on the old version.

### Added
- A **Cancel** button while updating. It stops the update and leaves the app exactly as it was.

## [2.0.0] - 2026-10-17

A new layout built around the rack of pumps. Your login, calibrations, pump order and saved sequences carry over; the pumps start in one stack in your old order until you arrange them in the Rack tab.

### Added
- **Manual** tab: every pump as it sits on the bench, each head as a tile with its name, flow rate, status and time left. Select heads (or **All 4** of a pump) and dispense a volume or run them for a time, all at once; each head runs for its own calibrated time. Pause, resume or cancel the selected heads. Tile size S / M / L.
- **Rack** tab: set the number of stacks and pumps per stack, drag pumps into place (or click a pump, then a slot), **Auto-arrange A→Z**, and name each pump and head (e.g. "Water → Col 3"). Names show on the tiles, in the Sequencer and in the log.
- Heads still on the 1.0 mL/min default are marked "not calibrated"; saving a calibration records its date.
- If a pump won't start, nothing is dispensed there and the log says so; a failed STOP is reported too.

### Changed
- Tabs are now Manual | Sequencer | Calibration | Rack. Saved sequences and the queue moved into the Sequencer tab.
- Refresh, Settings and the connection status moved to a bar along the top. The system log sits under every tab; drag the divider to give it more or less room.
- Emergency Stop also cancels manual doses.

### Removed
- The one-pump Manual Control tab and the pump list in the sidebar (replaced by the Manual and Rack tabs). Sort A→Z is now **Auto-arrange A→Z** in the Rack tab.

## [1.4.0] - 2026-10-17

### Added
- The system log is saved on each computer (one file per day in the data folder's `logs/`) and kept for 30 days; the number of days is a setting. When the app opens, recent history is shown again above the new session. **Open Log Folder** opens it.
- **Error log**: errors, with tracebacks (also from background threads), go to `logs/jebao_pump_sequencer.log`
  in the data folder (replaces `crash_log.txt`, which only kept the last crash). An unexpected error is
  shown in a dialog and the app keeps running instead of closing.
- `Setup_Windows.bat` / `Setup_Mac.command`: one double-click creates the `.venv` and installs everything.
- **Sort A→Z** for the pump list, with numbers in order (JP 2 before JP 10). Dragging still sets your own order.

### Changed
- A step waiting for review shows an orange bar across the top, with an Approve button for each waiting channel, instead of the Pending Approvals block in the sidebar.
- The clock moved to the status bar, next to the version.
- The Restart button moved from the main window to Settings → App. Updates and the Settings Folder option still restart the app by themselves.

### Fixed
- When the update check at startup couldn't reach GitHub (offline, or GitHub limiting requests), writing that to the log raised an error, so the version label never showed the result. Logging from background work is now safe.

## [1.3.0] - 2026-10-15

### Added
- The version is shown in the bottom-right corner. Each time the app starts it checks GitHub, and if a newer release is out the version turns orange ("Update available"); click it to update.
- The desktop shortcut is made automatically the first time the app starts and refreshed (icon and target) after each update. A checkbox in Settings turns this off.

### Changed
- The launchers (`Launch_Windows.bat`, `Launch_Mac.command`) close their console or Terminal window once the app has started. If the app can't start, the window stays open and says why.

## [1.2.0] - 2026-10-15

### Added
- **Check for Updates** in Settings: looks for a newer release on GitHub and can update and restart the app. It only moves to published releases, never over your own changes, reinstalls dependencies only when they changed (and goes back if that fails), and won't update while a sequence, dose or calibration is running.
- **Create Desktop Shortcut** in Settings: a desktop icon that starts the app (a shortcut without a console window on Windows, a small app you can put in the Dock on a Mac, a launcher on Linux).
- An app icon, shown in the window, the Dock and the Windows taskbar.

### Fixed
- The Settings dialog opens tall enough that its explanations aren't cut off.

## [1.1.0] - 2026-10-15

First tracked release. Version 1.0.0 is the app as it was already being used in the lab; this release fixes three bugs and tidies up the project around it. Earlier versions were co-developed with Google Gemini in Antigravity; development continues with Claude (Anthropic).

### Fixed
- Cloud requests now give up after 10 seconds, so a stalled connection can no longer hold up a dose, a login or the emergency stop.
- The emergency stop now names any pump that didn't confirm the stop (or says that no pumps are listed) instead of always reporting success.
- A sequence step whose channel can't be read is now logged instead of silently running on channel 1.

### Added
- Example settings files in `examples/`.
- A `jebao-pump` command, added when you install the app.

### Changed
- Installs from `pyproject.toml` (`pip install -e .`) and needs Python 3.11 or newer. `requirements.txt` is gone.
- New README with screenshots, setup steps for Windows and macOS, and known limitations.

## [1.0.0] - 2026-10-11

The working app before tracked releases.

### Added
- Control through the Jebao (Gizwits) cloud. The pumps stop answering local commands once they are on Wi-Fi.
- Manual dosing by volume or time, with per-channel pause and cancel.
- Calibration by collected volume or mass (water, ethanol, methanol or custom density), saved with tubing size.
- Sequence editor with Dose, Staccato, Pause, Pause for user review, Wait for all and Run sub-sequence steps, running each channel side by side.
- Saved sequences and a queue that runs them one after another.
- Global emergency stop for every channel on every pump.
- Dark and light themes and three text sizes.
- Settings Folder option, so your login and pump settings can live in a synced folder and stay the same on every computer.
- Double-click launchers for Windows and macOS.

[Unreleased]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.17.1...HEAD
[2.17.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.17.0...v2.17.1
[2.17.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.16.0...v2.17.0
[2.16.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.15.3...v2.16.0
[2.15.3]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.15.2...v2.15.3
[2.15.2]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.15.1...v2.15.2
[2.15.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.15.0...v2.15.1
[2.15.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.14.1...v2.15.0
[2.14.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.14.0...v2.14.1
[2.14.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.13.1...v2.14.0
[2.13.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.13.0...v2.13.1
[2.13.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.12.1...v2.13.0
[2.12.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.12.0...v2.12.1
[2.12.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.10.0...v2.11.0
[2.10.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.9.0...v2.10.0
[2.9.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.7.0...v2.8.0
[2.7.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.3.1...v2.4.0
[2.3.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v1.4.0...v2.0.0
[1.4.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/brandonbtm29/Jebao-Pump-Sequencer/releases/tag/v1.0.0
