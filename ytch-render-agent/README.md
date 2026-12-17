# ytch-render-agent — render Studio samples on your own Mac or PC

A small program for your **Mac (Apple Silicon)** or **Windows PC (NVIDIA)**.
While it runs, every Studio **Try a sample** is rendered here instead of in
the cloud, using all CPU cores and the GPU:

- **Mac:** Chrome with ANGLE (`--gl=angle`) and Apple's hardware H.264 encoder (VideoToolbox).
- **Windows:** Chrome with ANGLE and NVIDIA's NVENC encoder (with an ffmpeg that has it; otherwise the CPU).

The cloud still writes the script, the voice, the sound effects and the
music. It prepares the Remotion project and hands over a **render job**.
This agent then:

1. asks the Hub for a job every 3 seconds,
2. downloads the prepared project,
3. renders only the sample's frames (720p for Draft, 1080p for Final),
4. uploads the mp4 to the Hub's storage (`ytch/samples/…`),
5. reports progress all the time ("Rendering on your Mac · frame 300 of 900").

**When the agent is offline** (the PC is shut down or asleep, or it sends no
heartbeat for **2 minutes**), the Hub moves the job to the cloud. The cloud carries on
from the same prepared project: no new script, voice or sound effects, and the same
look (a three.js scene renders in software there: only slower). The panel shows
**Your Mac went offline, finishing in the cloud**. When the computer wakes up, its
next heartbeat is told the job moved: it stops, deletes its copy and never uploads
its half-finished video over the cloud's. If no agent is online when a sample starts,
it renders in the cloud from the start.

It talks only to the Hub's `ytch-worker` address, with its **own token**. The
token can only fetch render jobs, report on them and upload their video, and
you can revoke it in the Hub at any time.

## What you need

- **Node.js 20 or newer** (22 LTS recommended; `node -v`). On a Mac: `brew install node` (or the installer from nodejs.org). On Windows: `winget install OpenJS.NodeJS.LTS`, then open a **new** PowerShell window.
- **The agent.** In the Hub: **Studio › Try a sample › Your computers › How to connect your computer** has the download (`ytch-render-agent-<version>.zip`, made with `node bin/pack.mjs`, served by the Hub as a file) and every command with a Copy button. Or use this folder of the worker repo. Nothing to `npm install`: the agent has no dependencies.
- **Windows with NVIDIA, for NVENC:** an ffmpeg that has `h264_nvenc`: `winget install Gyan.FFmpeg`. Without it, the PC encodes on the CPU (slower, still fine).
- The first job installs Remotion (once per version) and its headless Chrome. `prepare` (below) does this beforehand.

## 1. Get a token (in the Hub)

**Studio › Try a sample › Your computers › How to connect your computer › Get a token** (anyone in the Hub, for their own computer, at most 3 each; an Admin can add one for someone else). The Hub shows the token **once**. It starts with `ytra_`. The Hub keeps only a fingerprint of it.

## 2. Download, log in, prepare, install the service

macOS (Terminal):

```zsh
cd ~ && curl -fsSLO <Hub address>/downloads/ytch-render-agent-1.1.0.zip && unzip -oq ytch-render-agent-1.1.0.zip && cd ytch-render-agent
read -s "T?Agent token: " && echo && printf %s "$T" | node bin/agent.mjs login --url https://ozhvkkvthditeodjptdb.supabase.co/functions/v1/ytch-worker; unset T
node bin/agent.mjs prepare
node bin/agent.mjs install-service
node bin/agent.mjs status
```

Windows (PowerShell, not as Administrator):

```powershell
cd $HOME; Invoke-WebRequest <Hub address>/downloads/ytch-render-agent-1.1.0.zip -UseBasicParsing -OutFile ytch-render-agent.zip; Expand-Archive -Force ytch-render-agent.zip .; cd ytch-render-agent
$t = Read-Host -AsSecureString "Agent token"; [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($t)) | node bin\agent.mjs login --url https://ozhvkkvthditeodjptdb.supabase.co/functions/v1/ytch-worker; Remove-Variable t
node bin\agent.mjs prepare
node bin\agent.mjs install-service
node bin\agent.mjs status
```

- The token is read without being shown and never goes on the command line, in your shell history or in a log. It is saved in `~/.ytch-render-agent/token` (Mac, mode 600) or `%APPDATA%\ytch-render-agent\token` (Windows, your own profile).
- `prepare` installs Remotion, its headless Chrome and Rhubarb now (1–2 minutes, once).
- `install-service`: Mac, a LaunchAgent that starts at login and restarts itself. Windows, a Task Scheduler task **ytch-render-agent** for your user that starts at logon in a hidden PowerShell window, restarts if it stops, has no 3-day time limit and also runs on battery. It writes `%APPDATA%\ytch-render-agent\logs\agent.log`.
- Keep the folder where it is: the service starts `bin/agent.mjs` from there. After moving it, or after updating Node, run `install-service` again.

## 3. Check that it is connected

```zsh
node bin/agent.mjs status
# Connected as "Zahid's Mac" (Mac, 10 CPU cores, GPU: Apple M2 Pro (19 cores)).
# The agent is running in the background (pid 4242, asked the Hub 2 s ago).
```

`status` exits with 3 when no agent runs on this computer. In the Hub, **Your computers** shows the computer with a green dot, **online**, and **rendering now** while it renders.

## The switches (in the Hub)

- **Use GPU**: OFF sends every sample to the cloud and moves a render in progress there at once; the computer stays connected. ON again takes the next sample, no new login.
- **Only my samples** (the owner or an Admin): ON, the computer takes only its owner's samples; everyone else's go to another computer or the cloud. A render already running on it finishes there.
- **Render on** (on the sample form): *Any team computer (fastest)* (the free computer with the most CPU cores), *My computer only*, or *Cloud*. When the chosen computer is offline, busy or switched off the cloud renders it and the sample says why; when it goes quiet mid-render the cloud finishes it.

## Running it in the background

| | macOS | Windows |
|---|---|---|
| Start in the background | `node bin/agent.mjs install-service` | `node bin\agent.mjs install-service` |
| Logs | `~/.ytch-render-agent/logs/agent.log` | `%APPDATA%\ytch-render-agent\logs\agent.log` |
| Is it running? | `node bin/agent.mjs status` | `node bin\agent.mjs status` |
| Stop and remove | `node bin/agent.mjs uninstall-service` | `node bin\agent.mjs uninstall-service` |
| Run in this window instead | `node bin/agent.mjs start` (Ctrl+C stops) | `node bin\agent.mjs start` |

`install-service --dry-run` prints what it would write and run without doing it. To remove a computer for good: `uninstall-service` on it, then **Remove** in the Hub (its token stops working at once).

## Updates

From 1.3.0 the agent updates itself. 1.5.3 (17 Dec 2026) uses its own npm cache, so a `~/.npm` with root-owned files no longer stops voice and sound jobs. 1.4.0 (4 Dec 2026) also takes a web page's screenshot for a review comment's link, with the Chrome (or Edge) on the computer, in a fresh empty profile. At every start, and every 6 hours between jobs, it asks the Hub for the
newest agent. A newer one is downloaded (https only), checked against the Hub's SHA-256, written over the agent's own
files, and the background service starts it again. Nothing changes when the check fails, while a job renders, in a
git checkout (update it with `git pull`), or with `YTCH_AGENT_NO_UPDATE=1`. An agent older than 1.3.0 cannot do
this: the Hub shows a popup with the one line that reinstalls it (the token and settings stay).

## Common errors

| Message | What to do |
|---|---|
| `Bootstrap failed: 5: Input/output error` (Mac, install-service) | The old copy was still stopping. The agent waits and retries twice by itself; if it still says so, wait 3 seconds and run `install-service` again. |
| `The Hub did not accept this agent's token` (exit 4) | The computer was removed in the Hub, or the token is wrong. Get a new token and run `login` again. |
| `Pipe the token in…` | Run the whole login line as given (it reads the token without showing it). |
| `That is not an agent token` | Copy the token again (it starts with `ytra_` and has 64 more characters). |
| `node` is not recognized (Windows) | Open a new PowerShell window after installing Node. |
| `running scripts is disabled` (Windows) | Only when you run a `.ps1` by hand; the task passes `-ExecutionPolicy Bypass` for its own script. |
| The task does not start (Windows) | `schtasks /Query /TN ytch-render-agent /V /FO LIST`; run `node bin\agent.mjs start` in a window to see the error. |
| `npm could not install Remotion` | Check the internet connection, then `prepare` again. |

## Windows: what was tested

The Windows parts were checked on a Mac with unit tests only (the paths, the task XML and its UTF-16 file, the PowerShell loop, `tar.exe`, npm, the GPU name). **Not yet run on a real Windows PC:** `install-service` / `uninstall-service` (the task), `prepare` (npm and Remotion's Chrome on Windows), a real render, NVENC, the GPU name from Windows. Tell the Hub's owner what you see on the first PC.

## How a job is rendered

The cloud makes a **bundle** (`ytch.render/1`, see `docs/WORKER_CONTRACT.md` §3.15):

- `render.json`: the composition, frames, size and quality;
- `site/`: the Remotion project, already bundled by `remotion bundle`;
- `audio.wav`: the finished mix.

The agent renders the site with the Remotion version the job names. It keeps
one install per version in its folder, together with Remotion's headless
Chrome, so a job downloads nothing but the bundle. It renders only the
sample's frames, then adds the audio:

| Machine | Command (the important flags) |
|---|---|
| Mac | `remotion render … --gl=angle --concurrency=<all cores> --hardware-acceleration=if-possible --video-bitrate=6M --scale=… --frames=a-b --muted`, then the audio with `remotion ffmpeg` |
| Windows + NVENC | `remotion render … --gl=angle --concurrency=<all cores> --sequence --image-format=jpeg`, then `ffmpeg -c:v h264_nvenc -preset p5 -cq 21` with the audio |
| Windows, no NVENC | `remotion render … --gl=angle --crf=20`, then the audio |
| Cloud (Linux) | `remotion render … --gl=swiftshader --crf=20`, then the audio |

Remotion runs in its own install folder, with an empty config file. A kit's
`remotion.config.ts` (made for the cloud's Chrome) therefore never applies
here. If the Mac's GPU path fails, the agent renders once more on the CPU and
reports it in the job's timings.

While a job runs, the agent reports progress at least every 5 s. When the
Hub answers **stop** (the job moved to the cloud, or a person pressed
Cancel), it kills the render at once, deletes the job's files and waits for
the next job. When a render fails, it tells the Hub, which moves the job to
the cloud.

## Safety

- The token is read only from stdin (or `YTCH_AGENT_TOKEN`, for tests). It is stored owner-only and never printed: errors replace it with `[redacted]`.
- The token works only for the agent's six Hub calls: `agent_hello`, `agent_claim`, `agent_progress`, `agent_upload_url`, `agent_done` and `agent_fail`.
- **GPU on/off:** in the Hub, **Your computers › Use GPU** (the computer's owner, or an Admin). OFF sends every sample to the cloud and moves a render in progress there at once; the agent stays connected and logs "GPU switched off in the Hub". Switch it back ON and the next sample renders here again, with no new login.
- **Remove:** in the Hub, **Your computers › Remove** (the owner or an Admin). The agent then stops with "The Hub did not accept this agent's token" and exits with code 4. To connect again, add a new computer and run `login` again.
- Uploads go only to the signed URL the Hub gives (under `ytch/samples/`).

## Tests

```zsh
npm test      # node --test: the command lines per platform, Windows paths and the task, the token file, the zip, and the handoff with a fake Hub
node bin/pack.mjs --out <folder>   # the zip the Hub serves (copy it to Caparison-ERP/public/downloads/)
```
