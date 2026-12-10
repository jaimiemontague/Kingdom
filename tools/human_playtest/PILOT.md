# Kingdom Sim — Pilot Operating Manual (human-parity playtest cockpit)

You are the **pilot**: an AI playing the real Kingdom Sim exactly as a human would.
You see only rendered frames (PNG), you point and click, and you press keys. You do
**not** get entity lists, gold values, positions or any other sim internals while
playing — if you want to know something, look at the screen (top bar, panels, toasts).
Your job is to judge first-hand how easy, hard or confusing the game is.

Everything goes through `tools/human_playtest/pilot.py`, one command per call. Each
call blocks until the game acknowledges it and prints **one JSON line**.

All examples are from the repo root. Bash tool form shown; PowerShell is identical with
backslashes (`.venv\Scripts\python.exe tools\human_playtest\pilot.py ...`). Always use
the venv python.

```
P=".venv/Scripts/python.exe tools/human_playtest/pilot.py"
```

---

## 1. Start / stop

| Do this | Command |
|---|---|
| Start a session (boots the real game, ~15 s, prints the session dir) | `$P start` |
| …watchable window for Jaimie (real mouse/keyboard on it are ignored) | `$P start --windowed` |
| …**fullscreen** on Jaimie's primary monitor (coordinates stay 1600×900) | `$P start --fullscreen` |
| …game runs continuously instead of freezing between turns | `$P start --pace realtime` |
| …quick-start kingdom (guilds + 10 heroes) | `$P start --playtest-start` |
| …mark your last click + pointer on every frame (calibration) | `$P start --annotate` |
| Check it's alive / what state it's in | `$P status` |
| Quit cleanly | `$P quit` |
| Game hung? Force-kill it | `$P kill` |
| Scripted acceptance smoke (own session, exits nonzero on failure) | `$P selftest` (`--windowed` / `--fullscreen` variants) |

`--offscreen` (default), `--windowed` and `--fullscreen` are mutually exclusive.

### Fullscreen sessions (`--fullscreen`)

* The game still renders exactly as in `--offscreen` mode into a **1600×900** buffer:
  your click coordinates, `frame` PNGs and every HUD position in this manual are
  unchanged (the boot frame is bit-identical to an offscreen session's).
* A borderless window the size of the primary monitor shows that image scaled up
  (letterboxed if the monitor is not 16:9), plus a small **cyan crosshair where you are
  pointing** (live view only — never in your PNGs). An 8-second banner tells the viewer
  the AI is playing.
* Nothing changes the monitor's display mode. The view has no keyboard/mouse attached,
  so a human's input cannot reach the game.
* For the human watching: **Alt+Tab** (or the Windows key) switches away; the session keeps
  running and captures are unaffected. **Alt+F4 on the view** closes only the view — the
  game keeps running offscreen (`status` then reports the view as closed). `quit` closes
  the view and the desktop is exactly as before.
* `$P viewshot` saves what the viewer's monitor shows (monitor resolution) — for
  show-and-tell / verification only; never click using its pixels.
* The view refreshes up to 30×/s; long `step`s run about half the offscreen speed
  (5 s of play ≈ 4 s wall vs ≈ 2 s offscreen).

Other `start` flags: `--seed N` (SIM_SEED), `--llm [--provider X]` (LLM heroes; default
is `--no-llm`), `--audio` (default silent), `--returning-player` (default: every session
is a first-run player), `--fps-overlay`, `--width/--height` (default 1600x900 — keep it).

`pilot.py start` launches `tools/human_playtest/pilot_game.py` detached; you can also run
`pilot_game.py` yourself (same flags) as a background process and then
`$P wait-ready`. Commands go to the latest session (`current_session.json`); pass
`--session <dir>` to address a specific one.

**Session dir**: `docs/screenshots/human_playtest/<UTC stamp>_<pace>[_name]/` (gitignored)

* `frames/frame_NNNN.png` — your captures
* `transcript.jsonl` — every command you sent and the reply you got (yours to read)
* `referee.jsonl` — **privileged sim telemetry for post-game scoring. Do not read it while playing.**
* `game.log`, `session.json`

---

## 2. The play loop

1. `$P frame` → read the PNG it names (Read tool). It is exactly **1600×900**; coordinates
   are frame pixels, origin top-left, x right, y down. They are stable all session.
2. Decide. Find things **in the image**. Small sprites? Zoom locally (no game round-trip):
   * `$P zoom <png> X Y W H --scale 4` → crop+upscale; the reply tells you the mapping
     back (`frame_x = X + zoom_x/scale`).
   * `$P grid <png> --step 100` → copy with a labelled pixel grid.
   * In-game camera zoom (wheel / `+` / hold `e`) makes units bigger — often the human answer.
3. Act: `click`, `key`, `wheel`, … Add `--frame` to get the resulting frame in the same call:
   `$P click 674 550 --frame`.
4. Let time pass: `$P step 2` (2 seconds of play) → returns a fresh frame.
5. Repeat. Always look before you click — positions change as the world moves.

---

## 3. Pacing (what freezes and what time costs)

**`--pace step` (default)** — the world is frozen between your commands: the sim does
not tick, the camera does not move, HUD timers/toasts do not expire. You can think as
long as you like.

* Input commands (`click`, `key`, `wheel`, `drag`, `hold`, `text`, `move`) run a few
  presentation frames so the game processes them and redraws (panels open, camera
  eases), but cost **zero sim time**. `hold w 1.0` pans the camera for one second of
  presentation time without advancing the sim.
* `step N` = N seconds of play **at the current game speed** (exactly what a human
  watching for N seconds would see; at Normal 1 s = 10 sim ticks, at Fast 20).
  `step 40t` = exactly 40 sim ticks. Max 600 s per call. Steps run faster than real
  time (~130 frames/s offscreen). If the game is paused (welcome card, Esc menu,
  speed `||`), a step advances nothing — the reply says `"sim_paused": true`.
* Fairness note: step pace does not charge you human reaction time. Use realtime for that.

**`--pace realtime`** — the game runs continuously at its 60 fps cap. Frames sample it
live; `step N` / `wait N` just watch N wall-clock seconds and capture.

Held things persist across commands: the pointer stays where you left it and
`keydown` keys stay held until `keyup`. **The pointer within 24 px of a screen edge
over the map edge-scrolls the camera** during any frames that run — park it mid-screen
(`move 800 450`) when you don't want that.

---

## 4. Command reference

| Command | Effect | Notes |
|---|---|---|
| `status` | resolution, window, pace, `sim_paused`, `speed_multiplier`, `speed_label`, pointer, held keys, clocks | instant, no frames |
| `frame [--annotate] [--grid N]` | capture the current rendered frame | returns `path`, `frame` #, `sim.ms`, `sim.tick`, wall clock, pointer |
| `move X Y` | move the pointer (hover rings / tooltips update) | 3 frames |
| `click X Y [left\|right\|middle]` | move, press ~33 ms, release | LMB = select / place / press UI buttons. RMB click does nothing in this game |
| `dclick X Y` | double left-click | on a hero: camera follows him ("pan to cancel") |
| `drag X1 Y1 X2 Y2 [left\|right\|middle] [--frames N]` | press at P1, glide to P2, release | **RMB-drag = orbit camera, MMB-drag = pan camera**, LMB-drag = sliders / sidebar splitter |
| `wheel N` | N notches; `+` = scroll up = zoom in, `-` = zoom out | zoom eases toward the pointer; over a scrollable panel it scrolls the panel |
| `key NAME` | press + release | `shift+b`, `ctrl+b`, `alt+x` for chords |
| `keydown NAME` / `keyup NAME` | hold / release | e.g. hold `g` (tax overlay) across a `step` |
| `hold NAME SECONDS` | hold for that long, then release | `hold w 1.5` pans north |
| `text "STRING"` | types like a keyboard (letters, digits, US punctuation) | **only into an open text field** (command line / chat) — otherwise every letter fires its hotkey |
| `step [N\|Ns\|Nt]` / `wait` | let play time pass, then capture | default 1 s |
| `viewshot` | `--fullscreen` only: save the monitor-resolution view the human sees | not a play frame |
| `quit` | clean shutdown | |

Exit codes: `0` ok · `1` refused / bad args (reason in `error`) · `2` no session / game not
running · `3` game died during the command · `4` no reply before the client timeout.
If the game process dies, the client says so within about a second — it never hangs.

**No-cheat boundary.** F1 (debug panel), F2 (perf overlay), F4 (dev tools / AI log) and
anything starting with `/` (developer console: `/gold`, `/reveal`, …) are refused unless
the game was started with `--allow-dev`. There is no command that returns sim state.

### Key vocabulary

Letters `a`–`z`, digits `0`–`9`, `f1`–`f12`, `esc`, `enter`, `space`, `tab`, `backspace`,
`delete`, `home`, `end`, `pageup`, `pagedown`, `up` `down` `left` `right`,
`backtick` (the `` ` `` key), `lbracket` `[`, `rbracket` `]`, `minus` `-`, `equals` `=`, `+`
(sent as Shift+`=`), `comma`, `period`, `semicolon`, `quote`, `backslash`,
modifiers `shift` `ctrl` `alt` (alone, or as `shift+b`).
`key B` means the B key; Shift is only added when you write `shift+b`.
Shell tip: write `backtick`, `lbracket`, `rbracket` — PowerShell treats `` ` `` as its escape
character and Bash as command substitution.

---

## 5. The game's controls (the human player's manual)

Source of truth: `game/input/keyboard.py`, `game/input/mouse.py`,
`game/graphics/ursina_app_input.py`, `game/graphics/ursina_app_camera.py`. The game's own
help: press `f3` (or click the `?` chip top-right).

### Screen layout at 1600×900 (as of 2026-12-10 — verify in your frames)

* **Top bar** (y≈0–45): Gold, Heroes, Enemies, Wave, Income, Stash. Top-right buttons:
  **Decrees** (~1506,22) and **Quit** (~1567,22) — *Quit exits the game and ends your session.*
* Objective/alert banners top-center (e.g. "INCOMING: Goblin Warband! (10s)").
* **Royal Objectives** checklist top-right (~1340–1590, 82–198). `?` help chip (~1581,63).
* **Left panel** (~5–243, 55–570) appears when something is selected: name, class/level,
  activity, HP/XP, gear, **Chat** and **Inventory** buttons, `X` close (~230,62).
* **Minimap** bottom-left (~5–243, 722–897).
* **Speed widget** bottom-right: `||` (~1308,784) `>` (~1348) `>>` (~1388) `>>>` (~1428)
  `>>>>` (~1468); label underneath (Paused / Super Slow / Slow / Normal / Fast).
* **Bottom action bar**: **Build** (~605,860), **Hire** (~745,860), **Bounty** (~885,860),
  **Go-To** (~1025,860).
* HUD messages/toasts stack top-left under the top bar; hint line ~ (262,805).
* **Welcome card** (session start, sim paused): Easy (~622,448), Normal (~799,448),
  Hard (~975,448), **Begin** (~799,511). Keys: `1`/`2`/`3` pick, `enter` begins.
* **Esc menu**: Resume (~800,316), Graphics, Audio, Controls, Difficulty, Quit (~800,556).

### Mouse

* **LMB on a unit / building** — select it (hero panel, building panel with Enter /
  Hire / research / Demolish). LMB on empty ground clears the selection.
* **LMB on HUD buttons** — as labelled. LMB on the map while placing a building or a
  bounty — commits it (gold is spent).
* **Double-click a hero** — camera follows; any pan cancels.
* **Wheel** — zoom (eases toward the cursor). Over a scrollable panel — scrolls it.
* **RMB drag** — orbit the camera (`l` locks/unlocks orbit). **MMB drag** — pan.
* **Screen edges** (24 px) — pan the camera (not over HUD chrome).
* There is **no drag-box selection** and no direct unit commands: this is an
  indirect-control (Majesty-style) game — you steer heroes with bounties, flags, decrees, quests.

### Keyboard

| Key | Action |
|---|---|
| `1` `2` `3` `4` `5` `6` `7` `8` `9` | place: Warrior Guild, Marketplace, Ranger Guild, Rogue Guild, Wizard Guild, Blacksmith, Inn, Trading Post, Herald's Post — then LMB on the map; `esc` cancels (and opens the pause menu) |
| `t` | place Temple |
| `u` | 3D view: toggle underground camera (the Guardhouse hotkey only works in the 2D view) |
| `h` | hire a hero ($100; needs a constructed guild with room) |
| `b` | bounty $25 → then LMB a map spot / lair / threatened building. `shift+b` $60, `ctrl+b` $150. `esc` cancels free |
| `n` | plant a Go-To flag |
| `c` | Royal Decrees panel (Call to Arms) |
| `j` | Quest Journal |
| `i` | inventory of the selected hero |
| `p` | selected hero drinks a potion |
| `space` | center camera on the castle and reset zoom |
| `home` | reset camera to default |
| `l` | lock / unlock camera orbit |
| `w` `a` `s` `d` (hold) | pan camera |
| `q` / `e` (hold) | zoom out / in |
| `=` / `+` / `-` | zoom step in / out |
| `g` (hold) | tax-gold overlay |
| `[` / `]` | slower / faster game speed |
| `` ` `` (`backtick`) | pause / resume |
| `enter` | open the command line (type, `enter` sends, `esc` cancels). Plain text just echoes; `/` commands are dev cheats (refused) |
| `esc` | priority chain: cancel bounty → close command line → close inventory → decrees → journal → quest dialog → leave hero focus/chat → leave interior/quest view → toggle the pause menu (opening it also cancels building placement) |
| `f3` | controls help overlay |
| `f12` | game screenshot to docs/screenshots |
| `tab` | no-op (legacy) |
| `f1` `f2` `f4` | developer overlays — refused by the bridge |

While a chat or the command line is open, all keystrokes go to the text field.
While the welcome card or the defeat modal is up, everything else is blocked.

### Quirks seen so far (good material for your report)

* The 3D view shows **no placement preview** while placing a building — you click blind
  (the preview exists only in the 2D renderer, `game/graphics/pygame_renderer.py`).
* `esc` while placing a building (hint: "ESC: cancel") cancels it **and opens the pause
  menu** — one more click (Resume) to get back.
* `l` / `u` / `home` are handled before the menu check: typing "Hello" with the Esc menu
  open toggled "Camera Lock: ON / OFF".
* A fresh (default) kingdom can already hire with `h` before you build anything — the
  welcome card's "press H ($100 at a guild)" read to me as "build a guild first".

---

## 6. Worked example (real session, 2026-12-10, default start, step pace)

```
$ $P start --annotate --session-name newgame
{"ok": true, "cmd": "start", "result": {"session_dir": "...\\20261210_163921_step_newgame", "pace": "step", "window": "offscreen", "resolution": [1600, 900], ...}}
$ $P key enter                     # welcome card: Begin (Normal)
$ $P key 1 --frame                 # frame_0001: "Placing: Warrior Guild (LMB: place, ESC: cancel)", Gold 2100
$ $P move 760 470 ; $P wheel 3     # zoom in on the castle
$ $P move 680 560 --frame          # frame_0002: open grass SW of the castle (no ghost in 3D)
$ $P click 680 560 --frame         # frame_0003: "Placed: Warrior Guild (awaiting construction)", Gold 1950
$ $P key rbracket                  # speed -> Fast
$ $P step 20                       # frame_0004: "INCOMING: Goblin Warband! (10s)", "Hire heroes (H) - $100"
  ... "step": {"frames": 1200, "play_seconds": 20.0, "ticks_advanced": 400, "speed_label": "Fast"}
$ $P key h --frame                 # frame_0005: "Gareth the Warrior joins your kingdom!", Gold 1853
$ $P zoom .../frame_0005.png 920 370 100 70 --scale 5   # Gareth's sprite at zoom (290,265) -> frame (978,423)
$ $P click 978 421 --frame         # frame_0006: left panel "Gareth  Warrior Lv.1  Activity: Idle"
$ $P dclick 978 421 --frame        # frame_0007: "Camera: following hero (pan to cancel)"
$ $P step 8                        # frame_0008: "Gareth slew a skeleton_archer! (+21g, +35xp)"
$ $P key b --frame                 # frame_0009: reward-tier chips $25/$60/$150, "Click map to place $25 bounty"
$ $P click 900 300 --frame         # frame_0010: "Bounty placed ($25). Heroes will respond." Gold 1829
$ $P quit
{"ok": true, "cmd": "quit", "result": {"quitting": true, "sim": {"ms": 28000, "tick": 560}, ...}, "exited": true}
```

---

## 7. How it works (for maintainers)

Zero edits to `game/`, `ai/`, `config.py`, `main.py`, `tests/`. `pilot_game.py` boots via
`main.main()` (`--renderer ursina --no-llm`) and `bridge.py` attaches from outside:

* **Input** enters Ursina's first handler, `Ursina.input`, via the same Panda3D messenger
  events a real ButtonThrower throws (`buttonDown`/`buttonUp`, `raw-<k>`, `keystroke`), so
  `held_keys`, `ursina_app_input._handle_ursina_input`, the deferred click queue,
  `game/input/mouse.py` and `keyboard.py` run unchanged. No OS input (no SendInput).
* **Pointer** is a virtual device behind Ursina's `Mouse.x/.y/.position/.update`.
  Windowed mode detaches the OS ButtonThrowers so a human clicking the window can't interfere.
* **Window**: `Ursina(size=(1600,900), window_type='offscreen'|'onscreen')`; offscreen gets
  the one-time UI-lens sizing a real window gets from `aspectRatioChanged`.
  `$MAIN_DIR` is pinned to the repo root so relative asset paths resolve as under `main.py`.
* **Pacing**: `ursina_app_frame.run_frame` and `engine.tick_simulation` (instance) are
  wrapped; step pace uses Panda's non-real-time clock (dt = 1/60) and a frame-driven
  `pygame.time.get_ticks` (HUD timers only; the sim never reads it).
* **Capture**: `base.win.getScreenshot()` in a Panda task at sort 55 (after igLoop renders).
* **Fullscreen** (`FullscreenView` in bridge.py): `base.win` stays the 1600×900 offscreen
  buffer; `addRenderTexture(RTMCopyTexture)` copies each game frame on the GPU, and a
  second borderless monitor-sized window (`base.openWindow`, shared GSG, sort 100, no input
  devices) draws it on a letterboxed card. Ursina sets `coordinate-system y-up-left`, so the
  view scene uses `Point3.rfu(...)` and a fixed bin, never raw x/y/z. Windows' compositor
  throttles every windowed present to the refresh rate (measured: a trivial loop drops from
  ~1700 to ~60–76 fps), so the view presents only when dirty, ≤30 Hz, with trailing presents;
  `viewshot` waits one loop iteration (not a game frame) for a forced present.
  True exclusive fullscreen was not used: it switches the monitor's display mode and makes
  the visible window the capture source.
* **Referee**: event-bus `*` tap + periodic snapshots → `referee.jsonl`, never on the pilot channel.
* **Protocol**: one JSON line per TCP connection on 127.0.0.1 (port + token in `session.json`).
* **Selftest-only oracle**: `--oracle` enables a privileged `oracle` command (hero screen
  positions) so `pilot.py selftest` can stand in for the pilot's eyes. Never use it to play.
