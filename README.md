# Kingdom Sim

**v2.1.0 - Game Studio Graphics Update** · [Release notes](CHANGELOG.md) · [Download the latest source](https://github.com/jaimiemontague/Kingdom/archive/refs/heads/main.zip)

A goblin warband is on the road. Your best ranger has found its camp, your warriors are out hunting, and the masons are still working on the south gate. Do you pay for a strike on the camp, call everyone home, or spend the last of your gold on another guild?

Kingdom Sim is a fantasy strategy game about ruling a town full of independent heroes. You build the town, set rewards and issue decrees. Heroes decide which risks to take, who to travel with and when to turn back. The whole game runs locally with the built-in AI. Optional language models add conversations and help shape decisions.

![The Hearthwood castle, guilds and market inside a completed ring of walls as a goblin warband approaches](docs/releases/v2-hearthwood.jpg)

*The first wall ring, shown in a staged in-game capture. A new town starts with open roads.*

## Play on Windows

Download and extract the source archive or clone the repository. Open PowerShell in the folder containing **main.py**. Use 64-bit Python 3.13 and a graphics driver that supports the Ursina 3D window.

### First launch

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --no-llm
```

For later games, run just the last command. No API key is needed. If the `noise` package fails to build on Windows, see the [Windows setup guide](.cursor/plans/windows_development_setup.md) for the C++ Build Tools and Windows SDK requirements.

## Your first five minutes

1. **Pick a pace.** Choose Easy for time to build or Normal for early skirmishes. Press Enter to begin. On Normal, lairs can send their first scouts 12 seconds in. They still have to reach town.
2. **Staff both guilds.** Start with 4,800 gold, a castle, warrior and ranger guilds, a marketplace, a food stand and a guardhouse. Tap **H** to hire at 200 gold each. Filling the 12 starting slots leaves 2,400 gold for construction and replacements.
3. **Watch the roads.** The wave warning shows where to look. Press **C** for Call to Arms if the town is threatened. Use **B** to fund exploration, target a discovered lair or defend a building under attack.
4. **Decide where to expand.** Select the castle and choose **Edit Wall Outline** to plan the perimeter. Check the price, then use **Fortify Town** to send masons. Leave room for an inn, a temple or a new guild.
5. **Follow a story.** Build a Herald's Post and open the Quest Journal with **J**. A newly discovered fortress, ruin or dragon cave can lead to a longer adventure. Pin a hero to watch the trip in 3D while you manage town.

## What changed in v2

- **Hearthwood.** Clay roofs, stone battlements and timber guild halls rise in stages. Windows glow when someone is inside. Enter the blacksmith to inspect the gear on offer or visit a guild or inn to talk to a hero while time is paused.
- **Sixteen hosts to meet.** Ask for news, win a host's seal in a tabletop game or try your luck at dice with Bram at the inn. You can also recruit, research upgrades and issue orders from inside buildings.
- **Heroes with lives of their own.** Warriors, rangers, rogues, wizards and clerics remember what they saw and build relationships. They can invite companions on expeditions, seek shelter and find a new home after losing a guild.
- **A siege you can shape.** Lock a gate, repair a breach or add a second ring. Small raiding parties grow into sustained attacks. Destroying a lair cuts off that source of raiders.
- **Consequences that last.** Captures can trigger rescue missions. The fallen may leave a graveyard that draws undead. Your quest chronicle records the deeds behind the final score.

See the [full changelog](CHANGELOG.md) for progression, economy, combat, camera and AI changes since v1.6.1.

## Controls

| Action | Input |
| --- | --- |
| Select a unit or building · follow a hero | Left-click · double-click the hero |
| Pan · orbit and tilt · zoom | WASD, screen edge or middle-drag · right-drag · mouse wheel |
| Return to the castle | Space |
| Hire · post a bounty · place a Go-To flag | H · B · N |
| Royal Decrees · Quest Journal | C · J |
| Selected hero's inventory · use a potion | I · P |
| Show tax stashes · toggle right sidebar | Hold G · Tab |
| Pause or resume · slow down or speed up | Backtick · [ or ] |
| Close the current panel or open the pause menu | Esc |
| Reduce or increase lair raid intensity | F6 or F7 |
| Debug panel · performance · controls · screenshot | F1 · F2 · F3 · F12 |

## Optional AI and display modes

Use the [connection guide](docs/llm_connection.md) and [.env.example](.env.example) to set up OpenAI, Claude, Gemini or Grok. Keep keys in your local **.env**. Live providers may charge for hero, storyteller and commander calls.

| Mode | PowerShell command |
| --- | --- |
| Built-in AI, no provider | `.\.venv\Scripts\python.exe main.py --no-llm` |
| Offline chat test with mock replies | `.\.venv\Scripts\python.exe main.py --provider mock` |
| Provider configured in .env | `.\.venv\Scripts\python.exe main.py` |
| Configured provider with optional enemy commander | `.\.venv\Scripts\python.exe main.py --enemy-commander` |
| Legacy 2D view with built-in AI | `.\.venv\Scripts\python.exe main.py --renderer pygame --no-llm` |

## Development

The default client uses Ursina and Panda3D for the world and pygame for the HUD. Start with [config.py](config.py) for balance, [game/sim_engine.py](game/sim_engine.py) for simulation rules and [ai/basic_ai.py](ai/basic_ai.py) for hero decisions.

```powershell
.\.venv\Scripts\python.exe tools\bootstrap_windows.py --check-only
.\.venv\Scripts\python.exe tools\qa_smoke.py --quick
.\.venv\Scripts\python.exe tools\qa_smoke.py --full
```

[Design pillars](docs/vision_pillars.md) · [Test plan](QA_TEST_PLAN.md) · [Bug report template](BUG_REPORT_TEMPLATE.md) · [Release checklist](RELEASE_QA_CHECKLIST.md)

## Credits and license

Inspired by *Majesty: The Fantasy Kingdom Sim* by Cyberlore Studios. The game code uses the MIT License. See [asset credits and licenses](assets/ATTRIBUTION.md) for third-party art and audio.
