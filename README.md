# riftclip

<div align="center">

**Free game recorder for Windows that keeps your videos on YouTube instead of your disk**

[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square)](#requirements)
[![Price](https://img.shields.io/badge/Price-Free-57F287?style=flat-square)](#license)
[![Python](https://img.shields.io/badge/Python-3.12-blue?style=flat-square&logo=python)](https://www.python.org/)
[![YouTube](https://img.shields.io/badge/Uploads%20to-YouTube-FF0000?style=flat-square&logo=youtube)](#setting-up-youtube)
[![Ko-Fi](https://img.shields.io/badge/Support-Ko--fi-FF5E5B?style=flat-square&logo=ko-fi)](https://ko-fi.com/harukidev)
[![License](https://img.shields.io/badge/License-AGPL--3.0-green?style=flat-square)](LICENSE)

![The library](docs/library.png)

</div>

---

## What is riftclip?

riftclip is a free, open source recording tool for gamers. It sits in the tray, records your matches by itself, saves clips at the press of a key and uploads everything to your own YouTube channel as unlisted videos. The local files are deleted afterwards, so your whole history stays watchable without filling your disk.

No subscription, no watermark, no riftclip account, no ads.

## Supported Games

| Game | Recording | Clip key | Automatic highlights | Timeline |
|---|---|---|---|---|
| League of Legends | Full matches | Yes | Multikills, aces, objective steals | Kills, deaths, assists, objectives |
| Escape from Tarkov | Full raids | Yes | No | Markers set with the clip key |
| Counter-Strike 2 | Full matches | Yes | No | Kills, deaths, assists, markers |
| Valorant | Full matches | Yes | No | Markers set with the clip key |
| Fortnite | Full matches | Yes | No | Markers set with the clip key |
| Dota 2 ¹ | Full matches | Yes | No | Kills, deaths, assists, markers |
| Deadlock ¹ | Full matches | Yes | No | Markers set with the clip key |
| Rocket League | Full online matches | Yes | No | Goals, markers |
| Rainbow Six Siege ² | Full matches | Yes | No | Markers set with the clip key |
| PUBG: Battlegrounds ² | Full matches | Yes | No | Markers set with the clip key |
| World of Warcraft ³ | Raid bosses, Mythic+, arenas | Yes | No | Bosses of a dungeon, markers |
| Hearthstone | Full games | Yes | No | Markers set with the clip key |
| StarCraft II | Full matches | Yes | No | Markers set with the clip key |
| War Thunder | Full battles | Yes | No | Markers set with the clip key |
| World of Tanks ² | Full battles | Yes | No | Markers set with the clip key |
| World of Warships ² | Full battles | Yes | No | Markers set with the clip key |
| Roblox | Every server you play on | Yes | No | Markers set with the clip key |
| Apex Legends | Full sessions | Yes | No | Markers set with the clip key |
| Overwatch | Full sessions | Yes | No | Markers set with the clip key |
| Marvel Rivals | Full sessions | Yes | No | Markers set with the clip key |

¹ Needs a launch option on Steam (right-click the game > Properties): `-gamestateintegration` for Dota 2, `-condebug` for Deadlock.  
² Replays have to be switched on in the settings of the game.  
³ Needs the combat log: type `/combatlog` in the chat.

Recording starts by itself in these games. Apex Legends, Overwatch and Marvel Rivals do not tell when a match runs, so they are recorded as a session: from opening to closing the game, menus included, split every 2 hours. The same happens when one of the other games does not answer, for example without its launch option. Each game can be switched off in the settings. Other games are not detected yet.

---

## Features

- **Automatic recording** — starts and stops with each match, nothing to press
- **Automatic highlights** — the best moments become their own clips where the game reports them
- **Clip key** — F8 saves the last 30 seconds
- **Match timeline** — jump straight to every moment; "Fights only" skips everything in between
- **YouTube as storage** — resumable uploads that wait until the match is over, with chapters for every match
- **Library** — every video grouped by day, with search, filters, favourites, and copying links or deleting in bulk
- **Alt-Tab stays private** — moments where another window covers the game are cut out
- **Light on the PC** — the picture is captured and encoded on the graphics card (NVIDIA or AMD)

---

## Requirements

- Windows 10 or 11
- An NVIDIA or AMD graphics card
- [ffmpeg](https://ffmpeg.org/) — `winget install Gyan.FFmpeg`
- A Google account with a YouTube channel

The game has to run in borderless or windowed mode.

## Installation

1. Download the ZIP from the [latest release](https://github.com/oHaruki/riftclip/releases/latest) and unpack it. Keep the whole folder together, the exe needs the files next to it.
2. Set up YouTube as described [below](#setting-up-youtube).
3. Start `riftclip.exe` and click **Connect YouTube**.

Windows may warn about an unknown publisher because the exe is not signed. Click **More info > Run anyway**.

Closing or minimising the window keeps the recorder running in the tray. Right-click the tray icon to quit. "Start with Windows" is in the settings.

A button in the sidebar tells you when there is a new version. Click it and riftclip downloads it, replaces itself and starts again, after the match if one is running. Settings and videos stay.

### Setting up YouTube

riftclip uploads through your own free Google project, so you need one file from Google. You do this once.

**[Step by step guide](docs/youtube.md)**

YouTube limits uploads per project and day; anything beyond that waits on the PC and uploads later.

---

## Shortcuts

### In game
| Key | Description |
|---|---|
| `F8` | Save the last 30 seconds (key and length can be changed) |

### Library
| Key | Description |
|---|---|
| `Ctrl+F` or `/` | Search by champion, map, title or date |
| `Ctrl+click`, `Shift+click` | Select one more video, or a range |
| Right-click | Menu of a video |

### Player
| Key | Description |
|---|---|
| `Space` or `K` | Play / pause |
| `←` `→` | 5 seconds back / forward |
| `N` / `P` | Next / previous moment |
| `Shift+N` / `Shift+P` | Next / previous video of the list |
| `M` / `F` | Mute / full screen |

---

## How it works

1. While a match runs, ffmpeg records the game area. 30 minutes take about 2.7 GB at 12 Mbit/s, briefly twice that while the file is put together after the match. The card that shows the game also encodes it. If an AMD driver refuses that, every picture takes a detour through memory, which costs a little more.
2. In League, Riot's local Live Client API reports kills, deaths and objectives. They become the highlights and the timeline.
3. Tarkov has no such interface, so riftclip reads the log files the game writes. They show the map and when a raid starts and ends, but no kills.
4. Counter-Strike 2 reports the match to riftclip through Valve's Game State Integration. For that riftclip puts the file `gamestate_integration_riftclip.cfg` into the game's `cfg` folder; CS2 reads it at its next start. Switching CS2 off in the settings removes it.
5. For Valorant riftclip asks the Riot Client whether a match is running, for Fortnite it reads the game's log file.
6. The result of a League match comes from the League client when the game was closed too early to report it.
7. The other games are asked or read in the way their makers intended:
   - **Dota 2** reports like Counter-Strike, with the same kind of file in its `cfg` folder.
   - **Rocket League** has a Stats API. riftclip switches it on by setting `PacketSendRate` in `TAGame\Config\DefaultStatsAPI.ini` (or `TAStatsAPI.ini`).
   - **Hearthstone** writes its games down once `log.config` and `client.config` ask for it, the same way deck trackers do it.
   - **StarCraft II** and **War Thunder** answer questions on this PC by themselves.
   - **Deadlock**, **World of Warcraft** and **Roblox** write log files.
   - **Siege**, **World of Tanks** and **World of Warships** write replay files while a match runs. **PUBG** completes its replay after the match, so riftclip records from the start and cuts the video to the match.
8. Games are found by the name of their program.
9. After the match everything is uploaded, highlights first.
10. The local file is deleted only once YouTube has finished processing the video. A thumbnail, the stats and, for highlights, a silent 10 second preview stay on the PC.

riftclip films the monitor. It never touches a running game or its memory.

**Good to know:** all PC sound is recorded, including Discord and music. The microphone is off by default.

Settings, the video list and the encrypted YouTube login live in `%LOCALAPPDATA%\riftclip`, never in this folder.

---

## Development

```
riftclip/
├── app.py          start of the program, actions of the window
├── server.py       local web server
├── desktop.py      window and tray icon
├── engine.py       detects matches, triggers clips
├── capture.py      picture, sound, cutting
├── youtube.py      login, upload, sync
├── store.py        settings and video list
├── updates.py      finds and installs new releases
├── games/          the supported games
└── web/            the interface: plain HTML, CSS and JavaScript
packaging/          build script and PyInstaller recipe
tests/              unit tests and a simulated match
```

Run from source and run the tests (needs [Python 3.12](https://www.python.org/)):
```bat
python -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\python -m riftclip
.venv\Scripts\python -m unittest
```

Build the app into `dist\riftclip` (quit riftclip first):
```bat
.\packaging\build.cmd
```

A pushed tag like `v0.1.0` builds and publishes a release. It has to match the version in `riftclip/__init__.py`.

`tests\fake_match.py` plays through a match with a real recording and a fake YouTube. It opens a flashing, beeping window for about four minutes.

---

## Support the Project

If riftclip saves your disk, consider supporting development:

[![Ko-Fi](https://img.shields.io/badge/Buy%20me%20a%20coffee-Ko--fi-FF5E5B?style=for-the-badge&logo=ko-fi)](https://ko-fi.com/harukidev)

## Credits

- Champion artwork and symbols come from Riot's [Data Dragon](https://developer.riotgames.com/docs/lol#data-dragon) and [CommunityDragon](https://www.communitydragon.org/). They are loaded when needed and are not part of this repository.

riftclip isn't endorsed by Riot Games, Battlestate Games or the makers of any other supported game and doesn't reflect their views or opinions. League of Legends and Riot Games are trademarks or registered trademarks of Riot Games, Inc. Escape from Tarkov is a trademark of Battlestate Games. All other names belong to their owners.

## License

riftclip is licensed under the **[GNU AGPL-3.0](LICENSE)**.

Copyright © 2026 Haruki ([@oHaruki](https://github.com/oHaruki))
