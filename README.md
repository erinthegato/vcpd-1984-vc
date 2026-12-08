# VCPD 1984 for GTA Vice City (Vita) — v0.10.1

A realistic police patrol mod for the Vice City PC game data, played on the Vita.
You clock in, get a cruiser and a partner, take dispatched calls, run traffic
stops and felony stops, write tickets, make arrests that go to court, and use
an in-car MDT and a radio.

Everything here edits **your own** Vice City data files on the PC. Nothing from
the game is included. UMDGen isn't needed: the game data is a plain folder
(`ux0:data/rt/gtavc`).

## Install (one click)

You need, once: **Python 3** (python.org — tick "Add Python to PATH") and
**Sanny Builder 4** (unzipped anywhere; open it once and set the mode to
GTA Vice City).

1. **Double-click `INSTALL.bat`.**
2. The first time only, drag your PC's `gtavc` folder into the window and
   press Enter. Optional: connect the Vita in VitaShell (USB) and drag the
   Vita's `gtavc` folder in too (e.g. `E:\data\rt\gtavc`), so the files are
   copied over for you. Otherwise press Enter.
3. Start a **new game** on the Vita, walk to a **police station** (light blue blip on the radar),
   stand in the marker at the door and press **L + Up**.

The installer finds Sanny Builder itself, backs up everything first, adds the
text, installs the dispatch voice, decompiles your **original** `main.scm`,
adds the mod, compiles it, and copies everything to the Vita. Updating to a
new version = unzip over the old folder and double-click `INSTALL.bat` again.
**`UNINSTALL.bat`** puts all your original files back.

If Sanny Builder reports an error, the window shows it. Send a screenshot.

### Dispatch voice
18 recorded dispatch lines play over the radio (beep, voice, squelch). The
game can only play audio from its built-in list of names, so the installer
uses names that have no file in your game. A line whose file is missing from
the `voice` folder is just skipped (that message shows as text only). If there aren't enough, it asks
before replacing any game audio (the "bust" set) and you can say no. Turn the
voice off in the SETTINGS block: `$VP_VOICEON = 0`.

## What's in the zip

| File | What it is |
| --- | --- |
| `INSTALL.bat` / `UNINSTALL.bat` | One-click install and removal |
| `install.py` | The installer itself |
| `vcpd1984_vc.txt` | Settings and the off-duty loop (goes in MAIN; Sanny Builder 4) |
| `vcpd_shift.txt` | The whole shift: calls, stops, MDT, radio, court (added as a new mission) |
| `vcpd_text.txt` | All on-screen text (153 keys) |
| `voice/` | The 18 dispatch voice lines (WAV and MP3) |
| `vcpd_voice.txt` | Stand-in voice section for manual builds (text only) |
| `sfx_mission_names.txt` | The game's mission-audio names (from Sanny Builder's library) |
| `vc_modkit.py` | Tool: check, backup, install, text, IMG files, audio-list, scm-sizes |
| `script_lint.py`, `test_*.py` | Checks and tests |

## Manual install (if you'd rather do it by hand)

1. **Copy the game folder to your PC.** In VitaShell, copy `ux0:data/rt/gtavc` to the PC.
   Work on that copy.
2. **Check it:**
   `python vc_modkit.py check C:\vita\gtavc`
3. **Add the text:**
   `python vc_modkit.py gxt-add C:\vita\gtavc vcpd_text.txt`
   (makes a backup zip first, then checks the new file reads back correctly)
4. **Add the script in Sanny Builder 4** (edit mode: GTA Vice City). The mod
   has two parts: a small one in MAIN and the shift as a **new mission** (the
   game only loads the first 225,512 bytes of MAIN, so the big part can't go
   there). The example numbers are for the normal game with 97 missions
   (0–96); use your own if they differ.
   1. Open `gtavc\data\main.scm` (Sanny decompiles it) and save it as text
      in the folder with `vcpd1984_vc.txt` and `vcpd_shift.txt`.
   2. At the top, change `DEFINE MISSIONS 97` to `DEFINE MISSIONS 98`, and
      under the last line (`DEFINE MISSION 96 AT @COKERUN`) add:
      `DEFINE MISSION 97 AT @VP_MISSION`
   3. Near the top of the MAIN section there's a list of lines that start scripts
      (`start_new_script`). Under the first one add (97 = the new mission's number):
      `start_new_script @VCPD_START 97`
   4. Just above the line `//-------------Mission 0---------------` add:
      `{$INCLUDE vcpd1984_vc.txt}`
   5. At the very end of the file add these two lines:
      `//-------------Mission 97---------------` and `{$INCLUDE vcpd_shift.txt}`
   6. Copy `vcpd_voice.txt` next to it too, then press **F6** (compile).
      If Sanny shows an error, see Troubleshooting.
5. **Install the compiled script:**
   `python vc_modkit.py install C:\vita\gtavc path\to\main.scm`
6. **Copy back to the Vita:** `data/main.scm` and `text/american.gxt`
   (plus `models/gta3.dir` and `gta3.img` if you changed textures).
7. **Start a new game.** A changed `main.scm` doesn't load old saves.

Undo anything with `python vc_modkit.py restore C:\vita\gtavc <backup zip>`.
Backups are saved in a `vc_backups` folder next to `gtavc`.

## How to play

```mermaid
flowchart LR
  A[L + Up at a police station: clock in] --> B[Patrol]
  B --> C[Dispatch call]
  C --> D{What call?}
  D -->|Reckless driver| E[Follow 3 s within 14 m: pull over]
  E --> F[Walk to window: check ID / test / search / ticket / arrest]
  D -->|Stolen car| G[Pursuit: L + Right felony stop]
  D -->|Robbery| H[Foot chase]
  D -->|DUI| E
  D -->|Domestic| L[Suspect gives up or runs]
  D -->|Shots fired| I[Armed suspect: request backup]
  D -->|Robbery crew| M[3 armed: SWAT + helicopter join]
  D -->|Hit-and-run| E
  D -->|Burglary| T[Runs, hides or shoots]
  T --> J
  G --> V[Hands up: Cross = check / search / arrest]
  V --> J
  G --> J[Arrest: Triangle within 3 m]
  H --> J
  L --> J
  F --> K[Call closed]
  J --> N[Prisoner gets in cruiser]
  N --> O[Drive into station marker: booked]
  O --> K
  I --> K
  M --> K
  K --> B
  B --> P[Radio 10-42: end of shift]
  P --> Q[Shift report]
  Q --> R[Court: each arrest is decided]
```

```mermaid
flowchart LR
  A[Arrest] --> B{Reason on record?}
  B -->|Check found a warrant or stolen plate| S[Strong case: 90% convicted]
  B -->|Breath test over the limit| S
  B -->|Search found something| S
  B -->|None of these, e.g. foot chase| W[Weak case: 45% convicted]
  S --> C[End of shift: +$75 per conviction]
  W --> C
```

| Button | What it does |
| --- | --- |
| L + Up (on foot, off duty, in the marker at a police station) | Start your shift. That station is where you book prisoners |
| L + Up (in your cruiser) | MDT. Left/Right = page, Circle = close |
| L + Down | Radio. Up/Down = pick, Cross = send, Circle = close |
| L + Square (in your cruiser) | Lights and siren on/off |
| L + Cross (no active call, in your cruiser) | Stop the car right ahead of you |
| L + Cross (no active call, on foot) | Stop a person (field contact) |
| Cross (at the window / next to the person) | Open the stop menu. Up/Down = pick, Cross = do it, Circle = close |
| L + Right | Felony stop during a pursuit (4–25 m away) |
| L + Left (on foot, on duty) | Mark your station here, for booking prisoners |
| Triangle | Arrest (on foot, within 3 m) |

**Calls** (odds): stolen car 12%, reckless driver 12%, DUI 11%, robbery on
foot 10%, domestic disturbance 10%, shoplifter 10%, burglary 8%, shots fired
7%, officer needs assistance 7%, hit-and-run 7%, armed robbery crew 6%.

- **Burglary in progress:** at 30 m the burglar runs (40%) or hides nearby -
  the blip goes away, so search the area on foot and walk right up to them.
  About 15% are armed and shoot. A search finds the stolen jewellery and cash.
- **Hit-and-run:** a pedestrian is down and a damaged car is driving away.
  Pull it over (or chase it), run the plate: "vehicle matches the
  hit-and-run" lets you arrest, and it's a strong court case. Radio EMS for
  the victim. (No voice line for these two calls yet - text only.)

- **Shoplifter:** at 25 m they either run (30%) or wait. Stop them (Cross),
  search (they match the description, so no consent needed) to find the store
  items, then arrest.
- **Officer needs assistance:** a patrol car with its lights on and an officer
  in a gunfight with an armed suspect. Take the shooter down; +$100 extra if
  the officer survives.
A new call comes 45–90 s after the last one closes (not while you have a
prisoner in the car).

- **DUI:** the car drives too fast and pushes through traffic. Stop it, then
  Square runs ID, plate and a breath test. 80% are over the limit (arrest allowed).
- **Domestic:** one person is attacking another. When you get within 20 m, the
  attacker either gives up (arrest) or runs.
- **Armed robbery crew:** three armed suspects. A SWAT van and a police
  helicopter are sent automatically. Ends when all three are down (+$300).

**Realism rules:**
- Drivers only pull over for **lights and siren** (L + Square). Switch them
  on when you're right behind the car: lighting up a code 2 suspect from
  40–90 m away gives a 35% chance they run.
- With the siren on, robbery suspects run from 60 m instead of 30, and
  domestic attackers run 70% of the time instead of 50%.
- You can only arrest at a traffic stop with a reason: an active warrant, a
  stolen car or a failed breath test. Check first (Square). About 25% of people
  have a warrant.
- 15% of drivers run instead of pulling over.
- Cops ignore you and your wanted level is locked at 0 while on duty.
- Your shift is a mission of its own, so story missions are blocked while
  you're on duty (and you can't clock in during one). End your shift on the
  radio (10-42).

**Your own stops:** with no call active, press L + Cross in your cruiser to
stop the car right ahead (lights on, stay behind it to pull it over). On foot,
L + Cross starts a field contact. Vice City's scripts can't pick the
pedestrian you're looking at (the "random person in area" command is
unsupported in VC), so a local is brought in just ahead of you and stopped.
About 10% walk off or run.

**Stop menu:** check ID and plate, breath test, ask questions, search,
ticket, arrest, or let them go with a warning.
- **Tickets:** pick the offence from a list (Circle = back). Drivers:
  speeding $100, reckless driving $150, running a red light $75, no insurance
  $200. People on foot: jaywalking $25, disturbing the peace $50. Your pay is
  50% of the fine (setting `$VP_TIXSHARE`).
- Nervous answers (someone with a warrant or carrying something) give you
  probable cause to search.
- Without probable cause, about 60% agree to a search.
- Searches can find drugs or an illegal weapon. Either one lets you arrest.
- Arrest still needs a reason: a warrant, stolen car, failed breath test, or
  something found in a search.

**Pursuit units:** one more cruiser joins 8 s into a chase and a second at
30 s. They run lights and siren and try to ram the suspect, and pull up when
the chase ends.

**Pursuits:** end a chase with a felony stop (L + Right within 25 m), or
disable the car:
- **Ram it (PIT):** once the car's health drops below 400 it's disabled.
- **Box it in, flip it or push it into water:** also disables it.
- **Shoot out a tyre:** the car slows right down.
- **Spike strip (radio):** dispatch puts one down ahead of the suspect; it hits
  15–30 s later and bursts both front tyres. One per pursuit.
- **Roadblock (radio):** 10–20 s later two patrol cars block the road about
  110 m ahead of the suspect (yellow blip). Half the drivers stop there and give
  up (+$50, setting `$VP_RBP`); the rest smash through. One per pursuit.

When the car is disabled, the driver gives up 60% of the time (+$50) or runs
on foot.

**Hands up (after a felony stop, a disabled car or a roadblock):** walk up on
foot and press **Cross** within 3 m for a short menu: check ID and plate,
search (no consent needed), arrest. **Triangle** still arrests straight away.
Checking the plate of a stolen car (or the hit-and-run car) before you arrest
makes the court case strong.

**Court:** at the end of every shift, each arrest goes to court. A **strong
case** (you ran a check that found a warrant, a stolen plate or the
hit-and-run car, a breath test over the limit, or a search that found
something, and you read them their rights if you booked them) ends in a conviction 90% of
the time; a **weak case** (no evidence on record, e.g. an arrest after a foot
chase) only 45%. Each conviction pays $75. A second box after the shift report
shows "Court: X convicted, Y dismissed, +$Z". Settings: `$VP_CONVSTRONG`,
`$VP_CONVWEAK`, `$VP_PAYCONV`. Tip: check ID, test or search before you arrest.

**Pay:** ticket 50% of the fine, felony stop $100, arrest $100, booking $150, disabled
car $50, armed suspect down $100, robbery crew down $300, conviction $75.

**Tuning:** all the main numbers (call timing, chances, pay, ticket share,
court odds, how much damage disables a car) are in the SETTINGS block at the
top of `vcpd1984_vc.txt`, each with a comment. Change them, recompile, and start a new game.

**Booking prisoners:** once per save, stand at a VCPD station door while on
duty and press **L + Left** to mark it. After an arrest the suspect walks to
your cruiser; drive into the marker at the station to book them. You're asked
to read them their rights: **Cross** = yes, **Circle** = skip (that arrest's
court case becomes weak). If you
haven't marked a station, or the prisoner can't reach the car in 30 s, a
transport unit takes them instead.

**Career rank (kept in your save):** Senior Officer at 5 arrests, Sergeant at
15, Lieutenant at 30, Captain at 50. Your rank and career arrests are on MDT
page 3. Rank and the marked station are saved when you save the game at a
safehouse (save after your shift — saving is blocked while on duty).

**MDT pages:** 1 current call · 2 last ID/plate/breath check · 3 career rank and arrests ·
4 records for this shift: ID/plate checks, warrants found, stolen vehicles,
DUIs and contraband finds, plus your last 3 results in words (e.g. "Clear
Warrant DUI", oldest first).
**Radio:** 10-8 in service · backup (1 cruiser, 2 officers) · EMS (ambulance) ·
clear call · new cruiser (if yours is wrecked) · spike strip and roadblock (pursuits only) · 10-42 end shift. One support
unit at a time.

**Shift report:** going 10-42 shows arrests, tickets, prisoners booked, felony
stops, shift pay and career arrests, then the court results. If you die or get
busted on duty, the shift ends and the reports show once you're back on your feet.

The script tracks the siren itself, so use L + Square rather than the game's
own siren button. If the two get out of step, press L + Square twice.

## Building on GitHub (Actions)

Every push runs `.github/workflows/build.yml`:

| Job | What it does |
| --- | --- |
| Checks and tests | Labels and text keys, every command against Sanny Builder's VC library (downloaded fresh), installer and modkit tests |
| Compile with Sanny Builder | Runs the installer's inject step on a stand-in main.scm (`ci/stub_main.txt`), compiles it on a Windows runner (so compile errors show up on GitHub) and checks the shift mission fits the game's 35,000-byte mission space |
| Package the mod | Builds the release zip (download it from the run's Artifacts). Push a tag like `v0.9` to also make a GitHub Release |

The compile job gets Sanny Builder from your private **erinthegato/Sanny-Build**
repo. Because that repo is private, the workflow needs a read-only token:

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
2. Repository access: **Only select repositories** → `Sanny-Build`.
   Permissions: **Contents: Read-only**. Pick an expiry you're happy with.
3. In **vcpd-1984-vc** → Settings → Secrets and variables → Actions →
   **New repository secret**: name `SANNY_REPO_TOKEN`, value = the token.

Without the token, the compile job skips itself and the rest still runs.

Your game files never go to this public repo. `INSTALL.bat` builds the final
`main.scm` on your PC from your own copy of the game.

**Private build (optional):** the private repo `vcpd-gamefiles` holds your own
`main.scm`, `american.gxt` and `default.ide` and builds the modded files as a
private Release. To rebuild it automatically after every push here, add a
second secret `GAMEFILES_TOKEN`: a fine-grained token for `vcpd-gamefiles`
only, with **Contents: Read and write**. Without it, this step is skipped.
For voice lines in that build, run
`python vc_modkit.py audio-scan <gtavc> audio_scan.txt` and upload the file there.

## Police textures and models

Car and uniform looks live in `models/gta3.img`. The workflow:

1. Find the file: `python vc_modkit.py img-list C:\vita\gtavc police`
   Likely names (check with `img-list`): `police.txd` (cruiser),
   `enforcer.txd`, `polmav.txd` (helicopter), `cop.txd` (officer uniform),
   `swat.txd`.
2. Copy it out: `python vc_modkit.py img-get C:\vita\gtavc police.txd work`
3. Edit it on the PC with a TXD editor such as **Magic.TXD**: export a
   texture to PNG, repaint it, import it back. Keep the **same size and
   format** as the original texture (the Vita has little video memory).
4. Put it back: `python vc_modkit.py img-put C:\vita\gtavc work\police.txd`
   The new file is added at the end of `gta3.img` and `gta3.dir` points to it.
   The original stays inside, and `gta3.dir.bak` keeps the first unmodded
   directory, so copying it over `gta3.dir` undoes all texture changes.
5. Copy `models/gta3.dir` and `models/gta3.img` back to the Vita.

`gta3.img` only grows when you replace files. If it gets large, rebuild it
with a full IMG editor on the PC.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Sanny: "unknown model" on `#HMYST` or `#STALLION` | Swap in any ped/car name from `data/peds.ide` / `data/vehicles.ide` |
| Sanny: wrong parameter on a line | Send me the error text and line. Every command was checked against Sanny's library, so it's most likely a variable-type issue |
| Text shows as a key like `VP_ON` | `gxt-add` wasn't run, or the old `american.gxt` was copied to the Vita |
| Nothing happens on L + Up | The Vita build maps buttons differently. Change the key numbers in the script (4 = L1, 8 = Up …) |
| Game crashes at a new game | Restore the backup, then check the manual steps 2–5 (DEFINE lines, start line with the mission number, both INCLUDE lines) |
| Game crashes when you press L + Up | Check `vc_modkit.py scm-sizes`: the last mission is the shift and must be under 35,000 bytes. Turn on `$VP_DEBUG` and note the last step number |
| Partner stands still | Opcode 01DF (follow) may differ in your build. Remove the partner-follow block; he still rides with you |

Before compiling, you can run `python script_lint.py vcpd1984_vc.txt vcpd_shift.txt vcpd_text.txt`.
After compiling, `python vc_modkit.py scm-sizes main.scm` shows how much MAIN
and mission space is used.

## Not tested yet

Sanny Builder runs on Windows, so this hasn't been compiled or played yet.
What has been checked:
- All 103 commands match Sanny Builder's official Vice City command library
  (name, number of inputs and outputs, and their order).
- `script_lint.py`: all 403 labels and 153 text keys match, and the shift
  mission never jumps into MAIN (or the other way round).
- Button, ped type and weapon numbers match the library's lists.
- Deepest chain of nested script calls: 5, counting the mission's own (the game allows 6).
- The GitHub build compiles it with the real Sanny Builder, and the private
  build compiles it into your own main.scm and checks the sizes.

Still to confirm on the Vita: how the Records page text looks (size and
position), that the hit-and-run victim lies down (the script sets their
health to 0), that the shift starts as a mission (L + Up),
that dying or getting busted on duty ends it cleanly, the button mapping of
your build, and that the
model names `#HMYST`, `#STALLION`, `#MEDIC`, `#ENFORCER`, `#SWAT`, `#POLMAV`
exist in your `data` files, and that `get_random_car_of_type_in_area` with model -1 picks any car.

## Changes in v0.10.1
- **Clock in at a police station:** the four stations (Vice Point, Washington Beach,
  Downtown, Little Havana) have light blue radar blips and a marker at the door.
  L + Up only starts a shift there (setting `$VP_STNONLY`, 0 = anywhere). The station
  you clock in at becomes your booking station.
- **Crash fix attempt (step 6):** officers the mod creates now use ped type
  `$VP_COPPT` = 4 instead of the game's police type 6, which crashed on the Vita
  build when the partner was created. The partner now spawns next to the cruiser
  and gets in. New debug steps 61 and 62 around the partner.

## Changes in v0.10
- After a felony stop, disabled car or roadblock: Cross opens check / search /
  arrest, so pursuit arrests can be strong court cases.
- New calls: burglary in progress (runs, hides or shoots) and hit-and-run
  (plate check matches the car). Call odds rebalanced.
- Booking asks you to read the suspect their rights; skipping makes the case weak.
- MDT Records page shows words ("Clear", "Warrant", "DUI"...) and labelled
  counters, drawn on screen.
- **Text changed:** the installer re-adds it automatically. Start a new game.

## Changes in v0.9
- **More room:** the shift now runs as its own mission after the game's last
  one. Only the settings and the off-duty loop stay in MAIN, which the game
  only loads up to 225,512 bytes, so new features fit again.
- Dying or getting busted on duty ends the shift cleanly (like any mission).
- MDT page 4 **Records**: this shift's checks, warrants, stolen cars, DUIs,
  contraband finds and your last 3 results.
- **Tickets** with offences and fines; you get a share (`$VP_TIXSHARE`,
  replaces `$VP_PAYTIX`).
- **Court** at the end of the shift: strong and weak cases, conviction bonus
  (`$VP_CONVSTRONG`, `$VP_CONVWEAK`, `$VP_PAYCONV`).
- 3 new dispatch voice lines: shoplifter, officer needs assistance, roadblock.
  Missing voice files are skipped instead of stopping the install.
- Fixed: the shift report showed `~2~`...`~6~` instead of numbers (Vice City
  only fills in `~1~`).
- `vc_modkit.py scm-sizes` shows MAIN and mission sizes.
- **Text changed:** the installer re-adds it automatically. Start a new game.

## Changes in v0.8
- Roadblocks: new radio entry during vehicle pursuits (setting `$VP_RBP`).
- New calls: shoplifter (search finds the store items) and officer needs assistance.
- `vc_modkit.py audio-scan` for the private build's voice lines.
- **Text changed:** the installer re-adds it automatically.

## Changes in v0.7
- Your own stops: L + Cross stops the car ahead (cruiser) or starts a field contact (on foot).
- Stop menu: check ID/plate, breath test, questioning, search (consent or probable cause; drugs/weapons), ticket, arrest, warning.
- Up to two extra units join pursuits and ram the suspect.
- New SETTINGS: unit timing, consent, drugs/weapon odds, field-contact flee chance.
- **Text changed:** the installer re-adds it automatically.

## Changes in v0.6
- One-click installer (INSTALL.bat / UNINSTALL.bat), using Sanny Builder's command line to compile.
- Dispatch voice: 15 lines with radio beep and squelch.
- Backups never overwrite each other; originals of main.scm and american.gxt are kept in `vcpd_originals`.

## Changes in v0.5
- Pursuit tactics: ram (PIT), box in, flip or sink the car to disable it; shoot out tyres to slow it; radio spike strip.
- Disabled car: driver gives up (60%) or runs.
- SETTINGS block at the top of the script for all tuning numbers.
- **Text changed:** run `gxt-add` again.

## Changes in v0.4
- Lights and siren (L + Square in the cruiser). Traffic stops need them; using them early or on approach changes how suspects react.
- Shift report at 10-42: arrests, tickets, bookings, felony stops, pay, career arrests.
- Radio "New cruiser" if yours is wrecked (dropped on the road behind you, blue blip).
- **Text changed:** run `gxt-add` again (it replaces the old lines safely).

## Changes in v0.3
- Prisoner transport: arrested suspects get in your cruiser; book them at a station you mark (L + Left).
- New calls: DUI with breath test, domestic disturbance, armed robbery crew with SWAT van and police helicopter.
- Career rank saved with your game (5 / 15 / 30 / 50 arrests), shown on MDT page 3.
- All 57 commands rechecked against Sanny Builder's VC library; deepest gosub chain 4 (limit 6).

## Changes in v0.2
- Rewritten in Sanny Builder 4 command syntax, checked line by line against Sanny's library.
- Fixed: fleeing cars only wandered (command 00A8 is "wander randomly"). They now drive fast and plough through traffic.
- Fixed: released and spawned cars were frozen (00A9 is "set idle"). They now drive normally.
- Fixed: pulled-over cars now stop for good (car mission "stop forever") instead of rolling at speed 0.
- Fixed: ambulance crew used ped type 17 (firefighter). Now 16 (emergency).

Model and weapon IDs used: police car `#POLICE` (156), cop `#COP`, ambulance
`#AMBULAN` (146), medic `#MEDIC`, weapon 4 nightstick, weapon 17 Colt 45.
