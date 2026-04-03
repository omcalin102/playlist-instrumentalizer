# MyPlay (Playlist instrumentalizer)

MyPlay is a small personal project built to make local audio files easier to work with, in a world where ownership is becoming a fading relic of the past I believe in power being handed back to the consumer wherever possible.

The main idea is simple. Take local audio files, convert them if needed (opus to mp3), split out the vocals, keep the instrumental versions, and then play them in a lightweight local app with basic playlist support.

This was put together as a side project while I absolutely should have been writing my thesis, so parts of it are still pretty rough around the edges. The frontend is intentionally simple, some of the backend is still a bit crude, and there is definitely more polish to come. That said, it works, it's useful, and it already does exactly what I wanted it to do.

There will be more updates in the future to improve the workflow, smooth out the UX, and make the player look a bit better. Although, if the whole thing feels a little late 90s / early 00s, that is not entirely accidental lmao

NOTE: This software is not something "revolutionary", this all exists and maybe it exists in the same format as I have it right now (2010s bootleg music apps come to mind), however this is just to make the experience slightly easier wherever possible and to avail of the tech we all have at our disposal.
---

## What the project does

At the moment, the project can:

- convert local audio files such as `.opus` into `.mp3`
- generate instrumental versions of songs using Demucs
- save instrumental outputs into a local folder
- play local instrumentals through a simple desktop player
- create and manage lightweight local playlists
- shuffle, skip, pause, stop, and loop tracks, all the basics you ever need

This project is designed for local audio files already on your machine, ensure they are placed in the correct folder when beginning.

---

## Requirements

You only need a few things installed locally:

Python (recommended 3.10+)
Download: https://www.python.org/downloads/

Python 3.9 can work (what I have used), but newer versions are better supported.

FFmpeg
Download: https://ffmpeg.org/download.html

After installing, verify it works:

ffmpeg -version

If that fails, FFmpeg is not properly added to your PATH. 
NOTE: ffmpeg is not my software, I cannot verify the security of the software however I can point towards general positive sentiment held in the community

Virtual Environment (Recommended)

Not strictly required, but strongly recommended, obviously.

## Setup

Clone the repository:

git clone <the url of this project>
cd playlist-instrumentalizer

Create a virtual environment:

py -3.10 -m venv .venv

Activate it:

..venv\Scripts\Activate.ps1

If PowerShell blocks scripts:

Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

Install dependencies:

python -m pip install -r requirements.txt

## How to Use
**Add Your Audio**

Drop your files into:

input_audio/

**Convert Files**

python .\src\convert_audio.py

Outputs go to:

converted_audio/

**Generate Instrumentals**

python .\src\separate_folder.py

Outputs go to:

output_audio/

## Launch the Player

Run directly:

python .\src\player_app.py

Or use:

run_player.vbs

The VBS launcher runs silently without opening a terminal window, highly recommended but this is purely visual.

## Player Features
Play, pause, and stop
Next and previous track
Shuffle mode
Loop current track
Playlist creation
Add and remove tracks from playlists

Note: Removing a track from a playlist does not delete it from your computer.

## Launcher Setup (Optional)

To make it feel more like a desktop app:

Create a shortcut to run_player.vbs (right click and choose "more options" then click "create shortcut")
Move it to your desktop (copy and paste the newly created shortcut file)
Right-click the shortcut → Properties
Click Change Icon (should be near the bottom of "general")
Select:

assets/MyPlay.ico

This will add a nice little logo I made on Canva, purely optional but looks somewhat nicer than the usual icons imo.


## Final Note

This might feel awkward to use initially and the setup might be daunting if you are unfamiliar with this stuff, however I think you will find it hard to justify paying £10-20 per month when this exists (maybe for the mobile aspect but I will look at a mobile app version if I find time in June)

Have Fun!
OMCA

## Project structure

```text
playlist-instrumentalizer/
├─ assets/
│  └─ MyPlay.ico
├─ data/
│  └─ playlists.json
├─ input_audio/
├─ converted_audio/
├─ output_audio/
├─ temp_demucs/
├─ src/
│  ├─ convert_audio.py
│  ├─ separate_folder.py
│  ├─ player_app.py
│  └─ main.py
├─ .gitignore
├─ README.md
├─ requirements.txt
├─ run_player.bat
└─ run_player.vbs

