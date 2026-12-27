# oraspi

**A small Yocto Linux for the Raspberry Pi 3 B+: Wi-Fi, SSH, A/B updates over
SSH with automatic rollback, and an on-board language model. It builds in
Docker on Linux, macOS and Windows.**

[![Yocto 6.0 LTS](https://img.shields.io/badge/Yocto-6.0%20wrynose%20LTS-blue)](https://www.yoctoproject.org/)
[![Raspberry Pi 3 B+](https://img.shields.io/badge/Raspberry%20Pi-3%20B%2B-c51a4a)](https://www.raspberrypi.com/products/raspberry-pi-3-model-b-plus/)
[![Build in Docker](https://img.shields.io/badge/build-Docker-2496ed)](https://docs.docker.com/get-docker/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## What it does

| Area | What you get |
|---|---|
| System | busybox init, no systemd, no udev. SSH answers about 10 s after power on. 26 MB image, 58 MB root file system, 56 MB of RAM in use without a model. |
| Updates | Two systems on the card. A new build goes to the running board over SSH in about 40 s. Every file is checked by SHA-256. The new system runs once as a trial under the hardware watchdog and is kept only if it answers over SSH. Otherwise the board returns to the previous system. |
| Security | SSH with keys only. Only SSH (port 22) and the key pairing (port 8022) are open by default. The boot partition is read-only. The image holds the WPA hash, not the Wi-Fi passphrase. |
| Language model | llama.cpp runs a small model on the board, with no cloud. A home command becomes a tool call in about 3.5 s. |
| Assistant | A chat in the terminal or at `https://oraspi.local` for one owner. It keeps a memory of facts about them, reads their files, searches the web, and can pass work to free remote models. Its first screen is a briefing of news picked for the owner, readable on the page. |
| Build | One command, in Docker. Yocto 6.0 LTS and all sources are pinned by commit. The build has no warnings. |

## Contents

- [Quick start](#quick-start)
- [Step by step](#step-by-step)
- [Command reference](#command-reference)
- [Local language model](#local-language-model)
- [How updates work](#how-updates-work)
- [The system](#the-system)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [Development](#development)
- [Contributing](#contributing)
- [License](#license)

## Quick start

You need:

- [Docker](https://docs.docker.com/get-docker/): Docker Engine on Linux, Docker
  Desktop on macOS and Windows. Give Docker at least 8 GB of memory and about
  100 GB of disk space.
- Git 2.42 or newer (the repository uses SHA-256 object IDs).
- A Raspberry Pi 3 B+ and an SD card of 1 GB or more.
- An SSH key. If you have none: `ssh-keygen -t ed25519`.

Run these commands in this order (Linux and macOS):

```sh
git clone https://github.com/bakialmaci/oraspi.git   # 1. get the project
cd oraspi
./oraspi configure                                   # 2. Wi-Fi and SSH key
./oraspi build                                       # 3. build the image
scripts/flash.sh /dev/sdX                            # 4. write the SD card
./oraspi ssh                                         # 5. log in to the Pi
```

After a change, build again and send the update to the running Pi:

```sh
./oraspi build
./oraspi ota
```

You never type the address of the Pi. The commands that talk to it (`ssh`,
`ota`, `ai`, `model`, `find`) look for it on your network and remember it.

| Step | Linux | macOS | Windows |
|---|---|---|---|
| Settings | `./oraspi configure` | `./oraspi configure` | `.\oraspi.cmd configure` |
| Build | `./oraspi build` | `./oraspi build` | `.\oraspi.cmd build` |
| Flash | `scripts/flash.sh /dev/sdX` | Raspberry Pi Imager | Raspberry Pi Imager |
| Connect | `ssh root@<address>` | `ssh root@<address>` | `ssh root@<address>` |
| Update | `scripts/ota.sh <address>` | `scripts/ota.sh <address>` | `scripts/ota.sh <address>` in Git Bash or WSL |

## Step by step

The examples use the Linux and macOS form. On Windows, write `.\oraspi.cmd`
instead of `./oraspi` (Command Prompt or PowerShell).

### 1. Get the project

```sh
git clone https://github.com/bakialmaci/oraspi.git
cd oraspi
```

`oraspi` (Linux, macOS) and `oraspi.cmd` (Windows) are thin wrappers: they
build the container image when it changed, then run the command in it. Docker
keeps the build tools and the build data in its own storage, so nothing else is
installed on your computer.

### 2. Settings

```
$ ./oraspi configure
Wi-Fi name (SSID): HomeWiFi
Wi-Fi passphrase (hidden):
Wi-Fi country code [NL]: DE
Paste the SSH public key that may log in as root (one line, for example
the content of ~/.ssh/id_ed25519.pub):
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA... you@laptop
Saved .env. Next: oraspi build
```

- Show your public key with `cat ~/.ssh/id_ed25519.pub`. On Windows:
  `type %USERPROFILE%\.ssh\id_ed25519.pub` (Command Prompt) or
  `type ~\.ssh\id_ed25519.pub` (PowerShell).
- The answers are saved in `.env` in the project folder. Git ignores this file.
- You can also copy [.env.example](.env.example) to `.env` and fill it in.
- To change a setting later, run `./oraspi configure` again, then build and
  update.

### 3. Build

```
$ ./oraspi build
...
Image: out/oraspi-raspberrypi3-64.wic.xz
Update file: out/oraspi-raspberrypi3-64.ota
```

- The first build fetches the pinned layers and takes one to a few hours,
  depending on the machine.
- Later builds take minutes. Downloads, the shared state cache and the kernel's
  compiler cache (ccache) are kept in the Docker volume `oraspi-work`. Git
  sources are fetched at the pinned commit only, not with their whole history.
- Results in `out/`:
  - `oraspi-raspberrypi3-64.wic.xz`: the SD card image, for step 4.
  - `oraspi-raspberrypi3-64.wic.bmap`: a block map for faster flashing.
  - `oraspi-raspberrypi3-64.ota`: the update file, for step 6.
- The image and the update file contain your Wi-Fi key hash and SSH key. Do
  not share them.

### 4. Flash the SD card

Flashing runs on your computer, not in Docker, because Docker on macOS and
Windows cannot reach the card. Everything on the card is erased.

Linux: run `scripts/flash.sh` without arguments to list the removable disks,
then give the card's device. For example:

```
$ scripts/flash.sh
Usage: scripts/flash.sh <device> [image.wic.xz | image.wic]

Removable disks:
NAME   SIZE MODEL          TRAN RM
sdb   29.8G Storage Device usb   1

$ scripts/flash.sh /dev/sdb
...
All data on /dev/sdb will be erased. Type /dev/sdb to go on: /dev/sdb
...
Done. Put the card in the Pi and power it on.
```

- It refuses system disks and partitions, checks the image before it writes,
  and asks you to type the device name again.
- It uses `bmaptool` when installed (faster), otherwise `dd`. It asks for your
  password through `sudo`.
- To write another image: `scripts/flash.sh /dev/sdX path/to/image.wic.xz`. An
  unpacked `.wic` file works too.

macOS and Windows: use [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
Choose "Use custom", select the `.wic.xz` file, choose the card, and answer
"No" when it offers OS customisation.

### 5. Connect

Put the card in the Pi and power it on. When the Pi gets an address, it prints
it on the serial console:

```
oraspi: wlan0 192.168.1.23
```

You do not need the address. Log in with:

```sh
./oraspi ssh
```

The first time, the command looks for the board: first by its name
(`oraspi.local`), then at every address of each network your computer is on
(cable, Wi-Fi). It knows the board by its chat page or, with your SSH key, by
asking it. It keeps the address that worked in `.oraspi-board`. When the
address changes later, it looks again. The computer must be on the same
network as the board.

The board lets in SSH keys only, at first the one from `.env` at build time.
A second computer on the same network sets itself up. Set a password for the
board once, on a computer that can log in:

```sh
./oraspi key password
```

Then, on any other computer, the same command as always is enough:

```sh
./oraspi ssh
```

It finds the board, makes an SSH key when the computer has none, asks for
the password of the board and logs in. From then on that computer logs in
with its key, without a question. The password is not sent over the
network: the computer sends a proof made from it (`oraspi-pair`, port 8022),
and five wrong tries close the door for 10 minutes. Without a password no
computer can add itself.

`./oraspi key list` shows the keys the board lets in, `./oraspi key remove N`
takes one off, and `./oraspi key add 'KEY'` adds one by hand. Added keys are
kept on the data partition, so updates do not lose them. `./oraspi find` prints the address, for `ssh root@ADDRESS`,
`scp` or a browser. The examples below show `192.168.1.23`: yours is
different.

If the search finds nothing: the computer and the Pi must be on the same
network (the search covers the /24 network of the computer), and the Wi-Fi
name and password in `.env` must be right. The host name `oraspi` in your
router's list of DHCP clients also shows the address, and you can give it
yourself: `./oraspi ssh 192.168.1.23`, or set `ORASPI_BOARD`.

### 6. Update over SSH (OTA)

Change something, build, and send the new build to the running board:

```
$ ./oraspi build
$ ./oraspi ota
Board: 192.168.1.23
Update: oraspi 1.0-20261219123635
Sending 9 MiB to slot b (83 boot files are already on the board).
Root file system: 64 MiB written to /dev/mmcblk0p3 and checked in 10 s.
Boot files: written to /boot/slot-b and checked in 3 s.
Rebooting into slot b for a trial boot.
Waiting for the board to start slot b.
Slot b is now the default. Slot a keeps the previous system.
Done in 38 s.
```

See which system is in each slot:

```
$ ./oraspi ota --status
Board: 192.168.1.23
Slot a: 1.0-20261219122329
Slot b: 1.0-20261219123635, running, default
```

Go back to the previous system:

```
$ ./oraspi ota --rollback
Board: 192.168.1.23
Rebooting into slot a for a trial boot.
Waiting for the board to start slot a.
Slot a is now the default. Slot b keeps the previous system.
Done in 18 s.
```

If the new system does not start, nothing is lost:

```
$ ./oraspi ota
...
Rebooting into slot b for a trial boot.
Waiting for the board to start slot b.
Slot b did not start. The board runs slot a.
error: The update was not kept. The board runs the previous system.
```

- Boot files that are already on the board, for example an unchanged kernel,
  are not sent again.
- The SSH host key stays the same, so `ssh` does not warn after an update.
- If an update stops halfway, for example when the network drops, the running
  system is not touched. Run `ota.sh` again.
- An update does not change the boot firmware (`bootcode.bin`, `start*.elf`) or
  the partition layout. To change those, flash the card. A card flashed with an
  image from before update support needs to be flashed once.

## Command reference

### On your computer

| Command | What it does |
|---|---|
| `./oraspi configure` | Ask for the Wi-Fi and SSH settings and save them in `.env`. |
| `./oraspi build` | Build the image and the update file, and copy them to `out/`. |
| `./oraspi shell` | Open a shell in the build environment, with `bitbake` and `devtool`. |
| `./oraspi clean` | Remove the build output. Downloads and the cache are kept. |
| `./oraspi help` | Show the list of commands. |
| `./oraspi ai` | Chat with the assistant on the board, in the terminal. |
| `./oraspi ai lan on` | Open the chat page to the local network as `https://oraspi.local`. `off` closes it. |
| `./oraspi ai learn PATH` | Give the assistant a text file, a PDF or a folder. Run again to bring it up to date. |
| `./oraspi ai docs` | List the learned files. `./oraspi ai unlearn NAME` removes one. |
| `./oraspi ssh` | Log in to the board as `root`. It finds the board like `ai` does. |
| `./oraspi key password` | Set the password with which a new computer adds itself: there, `./oraspi ssh` asks for it once. |
| `./oraspi key list` | The SSH keys the board lets in. `./oraspi key remove N` takes one off, `./oraspi key add 'KEY'` adds one by hand. |
| `scripts/flash.sh` | List the removable disks (Linux). |
| `scripts/flash.sh /dev/sdX` | Write `out/oraspi-raspberrypi3-64.wic.xz` to the card. |
| `scripts/flash.sh /dev/sdX FILE` | Write another image (`.wic.xz` or `.wic`). |
| `./oraspi find` | Find the board on the local network and print its address. |
| `./oraspi ota` | Send `out/oraspi-raspberrypi3-64.ota` to the board. |
| `./oraspi ota FILE.ota` | Send another update file. |
| `./oraspi ota --status` | Show the system in each slot. |
| `./oraspi ota --rollback` | Go back to the system in the other slot. |
| `./oraspi model FILE.gguf` | Send a language model to the board and start it. |
| `scripts/ota.sh ADDRESS ...`, `scripts/model.sh ADDRESS ...` | The same with an address that you give. |
| `scripts/model.sh ADDRESS --status` | Show the model and the server. |
| `docker volume rm oraspi-work` | Remove all build data, including downloads and the cache. |

On Windows, `.\oraspi.cmd` takes the same commands as `./oraspi`.

`scripts/ota.sh` logs in as `root` with your default SSH key. To use another
key or other ssh options, set `ORASPI_SSH_OPTS`:

```sh
ORASPI_SSH_OPTS="-i $HOME/.ssh/oraspi" ./oraspi ota
```

`ota.sh` exits with 0 on success and with another value when the update is not
kept, so it can be used in scripts.

### On the Pi

| Command | What it does |
|---|---|
| `oraspi-ota status` | Show the system in each slot. |
| `oraspi-ota rollback` | Start the system in the other slot once, as a trial. |
| `oraspi-ota commit` | During a trial, keep the system that runs now (within 120 s of the start). |
| `oraspi-llm status` | Show the language model, the server, the memory and the space on `/data`. |
| `oraspi-llm lan on` | Open the assistant and the model API to the local network over HTTPS. `off` closes it. |
| `oraspi-llm remote URL MODEL [TOOL [ROUTER]]` | Use a bigger model on the internet for messages that are not about you. `off` removes it. |
| `oraspi-llm share on\|off` | Let the remote model see the facts of the memory that fit a question. Off by default. |
| `oraspi-llm compact` | Show what `oraspi-compact` did to the memory. `now` starts a round, `undo` puts back the facts of before the last round. |
| `oraspi-llm eval` | Print how often the memory finds the right fact for a question. `make` writes the questions first (needs `share on`). |
| `/etc/init.d/oraspi-llm restart` | Restart the model server and the assistant. `stop` frees their RAM. |
| `tailscale status` | Show the devices that reach the board from other networks, once Tailscale is [set up](#reach-it-from-other-networks). |
| `wpa_cli status` | Show the Wi-Fi connection. |
| `ip addr` | Show the IP addresses. |
| `netstat -ltnup` | Show the open ports. |
| `mount -o remount,rw /boot` | Make the boot partition writable. `mount -o remount,ro /boot` makes it read-only again. |
| `reboot`, `poweroff` | Restart or stop the board. |

After `oraspi-ota rollback` by hand, run `oraspi-ota commit` within two minutes
of the restart to keep the other system, or the board goes back.
`scripts/ota.sh ADDRESS --rollback` does both steps for you.
`oraspi-ota prepare`, `install` and `watch` are used by `ota.sh` and at boot.

## Local language model

The image contains [llama.cpp](https://github.com/ggml-org/llama.cpp)
(`llama-server`, pinned by commit, built for the Cortex-A53). It serves one
model in GGUF format with an OpenAI-compatible API. The model is not part of
the image: you send it once. In front of it runs `oraspi-brain`, the
[assistant](#the-assistant) that you chat with.

### Send a model

The tested model is
[LFM2.5-350M](https://huggingface.co/LiquidAI/LFM2.5-350M-GGUF), file
`LFM2.5-350M-QAD-Q4_0.gguf` (209 MiB, English). Check its license before you
use it. Download the file, then:

```sh
./oraspi model LFM2.5-350M-QAD-Q4_0.gguf
```

```
Sending LFM2.5-350M-QAD-Q4_0.gguf (209 MiB) to the board.
Waiting for the server to load the model.
Model: LFM2.5-350M-QAD-Q4_0.gguf, 209 MiB
Server: ready on 127.0.0.1:8081, 342 MiB RAM
Network: closed (open it with: oraspi-llm lan on)
Memory: 0 facts about the owner
Data: 28.9G free of 29.1G
Done in 83 s.
```

The first model makes a fourth partition, `/data`, on the free space of the
card. It is not part of a slot, so updates and rollbacks keep the model, the
memory of the assistant and the certificate. The board checks the file by
SHA-256 before it replaces the old model. The server starts at every boot
when there is a model.

### Use the model from a program

`llama-server` listens on `127.0.0.1:8080` on the board only. From your
computer, open an SSH tunnel, then talk to `localhost:8080`:

```sh
ssh -N -L 8080:127.0.0.1:8080 root@192.168.1.23
```

```sh
curl -s http://localhost:8080/v1/chat/completions -d '{
  "messages": [{"role": "user", "content": "Turn off the kitchen light"}],
  "temperature": 0, "repeat_penalty": 1.0,
  "tools": [{"type": "function", "function": {
    "name": "light", "description": "Turn lights on or off",
    "parameters": {"type": "object", "properties": {
      "room": {"type": "string", "enum": ["kitchen", "bedroom", "all"],
               "description": "all if no room is named"},
      "state": {"type": "string", "enum": ["on", "off"]}},
      "required": ["room", "state"]}}}]
}'
```

The answer has `tool_calls` with `light` and
`{"room":"kitchen","state":"off"}`. Plain questions work the same way without
`tools`. Programs on the board use `http://127.0.0.1:8080` directly.

### The assistant

`oraspi-brain` (Python, standard library only) sits between you and the
model. A model of this size only completes text, so the assistant adds what
the model cannot do by itself:

- **Date and time.** Every message carries the clock of your device, so "what
  day is it" has a true answer.
- **Memory.** It learns lasting facts about you from what you write (name,
  home, job, family, likes, habits) and gives them to the model in every new
  conversation. `remember that ...` keeps a note word for word. The memory is
  one file, `/data/brain/memory.json`, with at most 300 facts. A fact that says
  nearly the same as an old one replaces it. Updates keep the file.
- **Your files.** `./oraspi ai learn PATH` sends a text file, or all text
  files of a folder (`.md`, `.txt`, `.rst`, `.org`, `.csv`, `.log`). The board
  cuts them into pieces of about 70 words and builds a word index (BM25). A
  question pulls in the pieces that fit it, and the answer names the file it
  came from. Run the command again after a change: only changed files are
  sent, and files that are gone from the folder are forgotten. `./oraspi ai
  docs` lists the files and `./oraspi ai unlearn NAME` removes one.

The model proposes the facts, and code checks them: a fact is kept only when
the message speaks about you and most of its words come from your message. It
can still keep a passing remark or miss a name, so look at `/memory` now and
then and remove mistakes with `/forget N`.

Measured on a Pi 3 B+ with LFM2.5-350M:

| Step | Time |
|---|---|
| First answer of a new conversation | 2 to 7 s |
| Later answers in the same conversation | 3 to 6 s |
| First answer after a new fact was learned, or after a restart | 10 to 14 s |
| Learning from one message, in the background | 3 to 4 s |

Limits, as measured with LFM2.5-350M:

- Answers from your files were right for 5 of 6 test questions. The search
  matches words, not meaning: "where did I study" does not find a piece that
  says "education".
- Without a file or a fact to lean on, the model invents details and
  sometimes misses the point of a question. This is the limit of a model of
  this size. The next section is the way around it.

### Your own files

The assistant keeps two things about you: the facts it gathers from what you
say (the memory), and your own documents (the files). Give it a file in one
of three ways:

- On the chat page: the paper clip beside the message field, or drop files
  on the page. The **Files** tab of the panel lists them, shows how far each
  is read, and removes one.
- In the terminal: `./oraspi ai learn PATH` for a file or a whole folder,
  `./oraspi ai docs` to list them and `./oraspi ai unlearn NAME`.

Text files and PDFs work (up to 20 MB on the page). The board reads a PDF
itself and keeps its text in `/data/brain/files`, not the PDF. A scan is a
picture and has no text to read. The text is cut into pieces and indexed, so
a question that a file answers is answered from it, with the file named
under the answer. The model on the board also reads each new file once for
facts about you and adds them to the memory. That takes a few seconds for
each piece, behind the chat.

Files never leave the board. A question that a file answers is answered by
the model on the board, also when a remote model is set up.

### A bigger model for general questions

The model on the board is good with your own data and weak at everything
else. So the assistant can pass general questions to a bigger model on the
internet. Any service with an OpenAI-compatible API works. Several have a
free tier that needs an account but no payment, for example
[Groq](https://console.groq.com). Check the limits and the data policy of the
service you pick.

On the board (`./oraspi ssh`), give the address, the model name and, if the
service has them, its web search tool and a second, fast model that sorts
the messages. A service counts the use of each model apart, so a web search
does not use up the sorting. Both can be lists with commas. A free tier
gives each model a number of requests a day (100 at Groq when this was
written), and each message costs two: one to sort it, one to answer it. When
a model has no requests left, the next one in the list is asked, and after
the last one the board answers by itself. The command asks for the API key and
does not show it:

```sh
oraspi-llm remote https://api.groq.com/openai/v1 openai/gpt-oss-120b,qwen/qwen3.8-27b browser_search qwen/qwen3.8-27b,openai/gpt-oss-20b
```

`oraspi-llm remote off` removes it. The model names of a service change. Its
`/models` address lists the current ones. A wrong name is not an error for
the chat: the board answers by itself, and the answer has no `from: internet`
line.

The remote model first reads each message alone and sorts it:

| Message | Answered by | Leaves the board |
|---|---|---|
| About you: a fact you tell, or a question that needs your memory or files | the board | the message, for sorting |
| General knowledge, advice, small talk | the remote model, with a web search when it needs one | the message, and earlier turns that the remote model answered itself |

The files are never sent. The sorting also fills the memory, on the board:

- **Facts about you.** The remote model names every lasting fact that a
  message states, also in passing inside a question, and what it is about
  (name, age, home city). A new fact replaces the old one about the same
  thing, so the memory stays current.
- **Groups.** Each fact and each message belongs to a part of life: me,
  family, work, health, sport, food, home, life, fun, music, art, travel,
  tech, money or other. `/memory` lists the facts by group. For an answer,
  the assistant takes the facts of the message's group and the facts that
  share a word with it, not the whole memory.
- **Context.** The sorting sees the two turns before a message, so "save
  this" keeps what was said just before.
- **Only what you said.** A model reads much into a message, so the board
  checks every fact before it is kept. A fact comes only from a message
  that you typed and in which you speak of yourself ("I", "my", "we"), and
  at least half of its words must be yours. A request that a button made,
  such as "tell me more" on a story or an idea, teaches nothing about you:
  it holds the words of a headline, not yours. A fact about who you are
  (name, age, home) needs you as the one who speaks, and it takes the
  place of an older one only when the message names what changes: "my
  name is ..." may change the name, a question about the news may not.
  What you wrote by hand is never replaced. What you read and ask about
  is learned apart from this, as interests.
- **Advice that fits.** When you ask for advice or a suggestion, the
  answer opens with what it went by: the facts and interests it used
  ("since you like ..."), or, when nothing it knows touches the subject,
  that it does not know your taste in it yet. Then it gives general
  advice and asks one question to do better next time.
- **Your own hand.** **Facts** in the panel lists every fact by group, in
  order and numbered, with the count of each group. Change a line and
  press Enter, move it to another group, remove it, search, or add a note
  of your own (an account, an address). A group can be one of your own:
  choose "new group...". **Memory** shows the picture made from them.
- **Found by meaning, without a model at the time of the question.** A
  fact is found by the words it shares with your message: a rare word
  counts more than a common one, and a word that only starts the same
  still counts. With `oraspi-llm share on` a remote model also gives each
  new fact, once, the words a question about it may use in its place
  ("car" for a fact about a Volvo). So a fact that shares no word with
  the question is found too, and the search itself stays on the board and
  takes a few milliseconds.
- **Now and then.** A fact that changes keeps what was true before, with
  the month it ended: the assistant can say that you lived somewhere else
  until last spring. A new fact carries the month from which it is known.
- **What you asked before.** Your own typed questions are kept with the
  day, the newest 1500, on the board. When a new question goes with
  earlier ones, the model sees them with their dates.
- **Measured.** `oraspi-llm eval make` lets a remote model write one
  question for every fact, in other words than the fact. `oraspi-llm eval`
  asks the memory each question and prints how often the right fact is
  among the first 8 and the first 40. A change to the search is judged by
  this number. The questions stay on the board.
- **Kept tidy.** A service of its own, `oraspi-compact`, goes over the
  memory every minute. A round on a memory that did not change is one
  look at the facts: no model is asked and nothing is written. On the board it removes facts that say the same
  in the same words. With `oraspi-llm share on` a remote model also reads
  the facts that are new or changed: it may make an unclear sentence
  clear, move a fact to the right group, join two facts that say the same,
  and drop a line that is no fact about you. The service checks each
  change before it is made: a new sentence may lose no name, no number and
  no "not", and may bring in almost no new word; notes of your own hand
  are only moved, never rewritten or dropped; and only a few facts may go
  in one round. A fact that was looked at is not sent again until it
  changes. When a round changed something, **Just tidied** shows in the
  Facts section with what was changed and a way to undo the last round;
  "Got it" puts it away, and it stays away while there is nothing new. The
  list of facts follows the service while it is open. The facts of the
  last ten rounds that changed something are kept in
  `/data/brain/compact.d`.
- **Words in your languages.** A double press on a word of a story or of
  an answer turns it into Turkish, the next one into Dutch, the third
  brings the word back. The board keeps every word that it was asked in
  `/data/brain/words.json`, so a word costs a request only the first time
  (to MyMemory, a free translation memory; only the word goes there).
- **More like this.** Under an open story stand up to five stories that
  go with it: ones that share its rare words, of its topic first, and
  weighed by what you like. They come from the stories the board already
  has, so nothing is searched and nothing leaves the board.
- **Pull to refresh.** On a phone, a pull down at the top of the first
  screen looks for news again: the new stories come in at the top and
  what you were reading stays under them.
- **No story again and again.** A story that you opened, or that stood on
  the first screen on three visits, has had its turn: another story takes
  its place. What you open and read also counts for what comes next.
- **One picture.** With `oraspi-llm share on`, a remote model joins the
  facts into a profile: who you are, the people around you and what you do
  together, work and study in order of time, daily life, interests, places
  and plans. It is made again when facts change, shown on top of the panel,
  and given to the model for every message about you, so an answer tells who
  and what belongs together and does not list loose facts.
- **Where it is from.** An answer that used your memory says so: "From your
  memory, N facts" and "written by MODEL". The facts come from the board;
  the model only puts them into words.
- **A sign.** Under an answer, `memorized: ...` shows each fact that went
  into the memory with this message.
- **Nothing lost.** A message with a word for yourself in it (I, my, me...)
  always gets a look for facts. When the remote model found nothing in such
  a statement, or has no requests left, the model on the board looks while
  the answer is written.
- **Other words for a question,** so "what age am I" finds a fact that says
  "29 years old".
- **Your interests.** The third message about a subject adds a fact such as
  "The user often asks about cooking".

Each answer from the remote model is also kept on the board (the newest 300,
listed as `internet/answers`) for when the internet is away. An answer from
the remote model is marked `from: internet: MODEL`. Without a network, or
when the service refuses a request, the board answers by itself.

#### The chat page

Answers on the chat page are written as plain explaining text, with a list
for real steps, a table only when the answer is a grid of several things
with the same fields, and code. Under each answer are the model, the
web pages it used as links, what went into the memory, and the time it
took. It fits a phone and follows the light or dark setting of the device.
From a conversation, the arrow in the header, the back button of the
browser or phone, or a swipe to the right goes back to the first screen,
to the place where you were reading; the conversation stays under
**Chats**. **New chat** starts a conversation with a context of its own; the last
three before it stay under **Chats**, kept in the browser. A line at the
foot of the page shows the board live: processor, heat, memory, storage,
ping, Wi-Fi signal and how many remote models can be asked.

**Keep** under an answer stores it on the board with its question. The star
in the header opens the kept answers: search them, unfold one to read it,
copy it, ask the question again or remove it.

The header has four buttons: a new conversation, the last conversations,
the kept answers, and the panel. The panel is a menu in groups: about you
(**Memory**, **Facts**, **Files**), reading (**Interests**, **Stories**, **Answers**),
accounts (**Following**, **Mail**) and privacy (**Lock**). On a phone it
comes in from the right and follows the finger: swipe left on the page to
pull it in, swipe right to go back or push it out. The colours of the glow
behind the first screen change at every visit.

The first screen is whole at once: the browser keeps the last one (for six
hours) and paints it before the board answers, the board sends what the
screen needs in one packed answer, and a page that did not change is not
loaded again.

The first screen is made for you:

- **For you today.** The first screen is a briefing made for you. Twice a
  day a remote model lays out what you read, from the profile, from what you
  ask about and from the stories you keep: eight to ten areas (such as
  world news, technology, your sport, travel, food, your city), each with
  three or four branches (travel by kind of trip, for example). Every three
  hours, and on **Refresh**, one branch from each of six areas is searched
  by `oraspi-osint`, always the ones shown longest ago, and stories that
  were shown before stay out, so every refresh brings other areas and other
  news. All branches are searched at the same time: the headlines show as
  soon as a search comes back, and the written stories take their place.
  A story on the page never changes its place by itself. After a press on
  **Refresh**, places to wait in open at the top and the new stories take
  them; stories that come without being asked for wait behind a small sign
  until you press it. A new conversation starts on a new first page, with
  stories that were not shown yet. It needs `oraspi-llm share on`.
- **What to ask.** A press on the empty message box opens a list of up to
  ten requests over it, in the room the screen has left, fading as they
  go up, and the page behind steps back and takes no press. While you type, the list narrows down to the requests that fit your
  words. A press beside it or a pull down puts it away.
  The list follows what you did last: the stories you read or kept, the
  branches you read most, one corner that is new to you, then the requests
  the remote model thought up with the layout.
- **Read it here.** A press on a story opens it in a sheet over the page:
  the board fetches the article and shows its picture, title, paper, date,
  reading time and text, without the menus and banners of the site. The
  sheet has buttons to keep the story, to ask the assistant about it and to
  open the site. The board reads only pages that are stories of the briefing
  or kept ones, never an address on the home network. A site that refuses
  to be read shows a note and the button to open it. On a phone, a pull
  down from the top of the story closes it.
- **Three days on the shelf.** Every story a search brings is kept for
  three days, shown or not. A round that brings little new, or a search
  that does not answer, is filled from the shelf with stories that were not
  shown yet, so the screen stays full.
- **Scroll on.** At the end of the list more stories come by themselves,
  for as long as you scroll: unseen ones from the shelf, mixed over the
  topics. When the shelf runs low the board searches the next branches
  behind your reading. These come as the papers wrote them, a headline and
  often a line of text; no model is asked, so scrolling costs no requests.
- **What you care about.** The page tells the board what you do with a
  story: that it came into view, that you stayed on it, opened it, how long
  you read, that you went to the site, asked about it or kept it. The plus
  and minus on a story say it outright. From this the board keeps a number
  for every area, branch and paper. The numbers fade, with a half-life of
  ten days, so the picture follows you and does not freeze. The stream puts
  what you read first but stays wide: every area comes once on a page of
  six, one liked area may come twice, and one place in six goes to a corner
  you have seen little of, marked "new for you". The layout of areas is
  made again twice a day and keeps the branches you read, swaps the ones
  you scroll past and tries a new area. The **Interests** tab shows all of
  it, with a plus and minus for each branch and a way to start again. The
  numbers and the log of what you did stay on the board.
- **Accounts you follow.** Under **Following** in the panel you can follow accounts;
  their posts come into the stream. Bluesky handles, Mastodon accounts
  (`user@server`) and any RSS or Atom feed are free to read. X has no free
  way to read posts: with a Bearer Token of your own it costs about half a
  cent a post, so the board reads at most 5 new posts an account every 3
  hours and stops at 150 a day. The X part is written from the documents of
  X and was not tried with a real key.
- **Saved.** The star on a story keeps it; the kept stories are in the
  **Stories** tab of the panel. Keeping a story also writes one fact for its
  topic into the memory ("The user is interested in ..."), so the profile
  and the next briefing follow what you keep.

The profile, the briefing, the shelf, the kept stories and the kept answers
are files in `/data/brain`, beside the memory, and stay through updates.

#### Answers that know you

The small model on the board reads the facts but often uses them badly. With

```sh
oraspi-llm share on
```

the remote model writes the answers about you as well. For each message it
gets who you are (the group "me") and the facts that fit the message: a
question about dinner sends what the memory holds about food, not about your
health. Files stay on the board, and a question that a file answers is still
answered there. `oraspi-llm share off` goes back, and is the default.

Sharing also turns on the profile and the briefing. For the profile a remote
model reads all facts of the memory, when they change. For the briefing it
reads the profile, the subjects you ask about and the titles of the stories
you kept, twice a day.

#### Web search

The remote model answers from what it knows. When a message needs facts that
are new or local (a place, opening hours, a price, news), the sorting gives
the words to search for, and `oraspi-osint` looks them up before the model
answers. It runs on the board all the time and asks several open sources at
once:

| Source | For |
|---|---|
| DuckDuckGo (its light page) | web results |
| Up to five of the best pages, each from another site | the part that holds the search words, tables too |
| Wikipedia API | background |
| Google News feed | news of the last days |
| Bing News feed | news with the address of the paper and a line of text |
| Bing (its feed) | web results, next to DuckDuckGo |
| OpenStreetMap (Nominatim) | places and addresses |

None of them needs an account or a key. Only the search words leave the
board. The model gets about 1700 tokens of found text and writes one clean
answer from it, marked `from: internet: MODEL, web: SITES`. A search takes 1
to 4 s and is kept for 15 minutes. The DuckDuckGo page is made for people,
not for programs, so it can change or refuse; then the search tool of the
service is used when one is set, which costs about 10000 tokens.

For the briefing the search asks only the two news feeds, and it reads the
page of a story when you open it on the chat page.

`oraspi-keep` runs the model server, the assistant and the search. It starts
one again within 6 seconds when it stops. The model runs a little below the
other services in priority, so the page stays quick while it works, and the
board has 384 MB of packed swap in RAM (zram, LZ4): when memory runs short,
resting pages are packed in place of a program being stopped, and nothing
is written to the card for it. The assistant and the search are
also started again when they do not answer three times in a row, so a frozen
one is back within a minute.

#### More than one service

A free tier ends: a number of requests or tokens for each model, each minute
and each day. Add more services, and the assistant always has a model to ask:

```sh
oraspi-llm provider add NAME https://HOST/v1   # asks for the key, not shown
oraspi-llm provider models NAME                # the models the service has
oraspi-llm provider set NAME ANSWER-MODELS SORT-MODELS
oraspi-llm provider list
```

Each service has models that write answers (the best first) and models that
sort messages (the quickest first), as lists with commas. `main` is the
service of `oraspi-llm remote`. For an answer the answer models of all
services are tried in order, then the sorting models; for sorting the other
way round. A model that refuses rests for the time the service names, and
the next one is asked. Any OpenAI-compatible service works.

When no model can be asked at all, a question about the world gets the
results of the web search as they are: titles, sites and the text found. A
message about you is answered by the model on the board.

`https://oraspi.local/limits` shows which remote models rest and why the
service refused, and how often each model answered.

Measured with Groq: sorting takes 0.3 s, a general answer 1 to 3 s, an
answer with a web search 3 to 7 s.

### Chat in the terminal

```sh
./oraspi ai
```

```
oraspi ai  personal assistant on the board
  Board: 192.168.1.23, CPU 48 C
  Model: LFM2.5-350M-QAD-Q4_0.gguf, 209 MiB
  Server: ready on 127.0.0.1:8081, 342 MiB RAM
  Network: closed (open it with: oraspi-llm lan on)
  Memory: 6 facts about the owner
  Data: 28.9G free of 29.1G
  /help lists the commands. The first answer takes a few seconds longer.

you> What is my name and where do I live?
ai> Your name is Alex and you live in Rotterdam.
  7 tokens, 7.1 tokens/s, 2.7 s
```

The answer appears while the model writes it. `/memory` shows what the
assistant knows about you and `/forget N` removes a fact. `/new` starts a new
conversation, `/status` shows the board, Ctrl+C stops an answer and `/exit`
or Ctrl+D leaves. The command opens the SSH tunnel itself and closes it at the
end. It needs `python3` and `ssh` on your
computer, not Docker.

The command finds the board by itself. It looks on the local network for
hosts that answer on the SSH port like the board does, and asks them with your
SSH key. The address that worked is kept in `.oraspi-board` for the next time.
To choose a board yourself, use `./oraspi ai 192.168.1.23` or set
`ORASPI_BOARD`.

### Share it on the local network

Other people on the same network can chat from a browser, on Windows, Linux,
macOS or a phone. Nothing is installed on their side. It is closed by default.
Open it with:

```sh
./oraspi ai lan on
```

```
Network: open to the local network, https://oraspi.local (https://192.168.1.23)
```

The board then:

- serves the chat page and the model API over HTTPS (TLS 1.3) on port 443,
- answers for its name, `oraspi.local`, by multicast DNS,
- sends plain HTTP requests on port 80 to the HTTPS address.

`./oraspi ai lan off` closes all three. The choice is kept through restarts and
updates.

The board makes its own certificate, so a browser shows a warning the first
time. The connection is encrypted, but the browser cannot check who made the
certificate. Accept it once per device, or install `/data/tls/cert.pem` from
the board as a trusted certificate. A certificate without a warning needs a
public domain name that you own.

Without a lock, whoever reaches the page uses the memory and the files, and
can read and change them. Set the lock (**Lock** in the panel) to
close that: see [The lock and your mail](#the-lock-and-your-mail). Do not
forward the ports to the internet. If a device does not find `oraspi.local`, use the
address in brackets.

### Reach it from other networks

[Tailscale](https://tailscale.com) connects your own devices to the board from
anywhere, with no open port on the router. It is free for personal use and needs
an account. It is not part of the image: you put it in `/data/tailscale`, where
it stays through updates, and the board starts it from then on.

First limit what your devices can reach. In the Tailscale admin console, under
**Access controls**, put this in place of the default rule:

```json
{
  "grants": [
    {"src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["tcp:22", "tcp:443"]}
  ]
}
```

Then, on the board (`./oraspi ssh`):

```sh
v=tailscale_1.106.6_arm64
mkdir -p /data/tailscale && cd /data/tailscale
curl -fO https://pkgs.tailscale.com/stable/$v.tgz
echo "$(curl -f https://pkgs.tailscale.com/stable/$v.tgz.sha256)  $v.tgz" | sha256sum -c &&
    tar xzf $v.tgz && mv $v/tailscale $v/tailscaled . && rm -r $v $v.tgz
/etc/init.d/oraspi-tailscale start
tailscale up --hostname=oraspi --accept-dns=false --netfilter-mode=off
```

Open the link it prints and log in. `--netfilter-mode=off` is needed because the
kernel of the board has no firewall. Turn off key expiry for the board in the
admin console, or it asks for a new login after some months.

`tailscale ip -4` prints the address. Use it with `ssh root@ADDRESS`, or with
`https://ADDRESS` after `oraspi-llm lan on`. Type the `https://`: plain HTTP
leads to `oraspi.local`, a name that works only at home. The chat page asks for
the passphrase as it does on the local network, so set the lock first.

### The lock and your mail

**The lock.** Under **Lock** in the panel you set a passphrase. From then on a
device on the network gets nothing but the empty page until it gives the
passphrase: no memory, no files, no stories, no mail. It stays open on that
device for 30 days or until the board restarts. Three wrong tries make the
next one wait, longer each time. Reaching the board through SSH
(`oraspi ai`, a tunnel) needs no passphrase, since it needs your key.

The passphrase is not kept. A key is made from it with scrypt and held in
memory only. It seals the passwords of your mail accounts and the key for
X on the card (a stream of HMAC-SHA256 blocks and a tag over it), so
someone who takes the card cannot read them. After a restart the mail and
X stay closed until you open the lock once. If you forget the passphrase,
`oraspi-llm lock off` on the board takes the lock away together with what
it sealed; connect the accounts again after it. The memory and the files
are not sealed: they are kept as plain files that only the assistant's user
can read.

**Mail.** With the lock set you can connect Gmail, iCloud, Yahoo or any
IMAP server. Gmail, iCloud and Yahoo want an app password, made in the
security settings of the account; the board tries it and keeps it only when
the service accepts it. Signing in with a Google or Microsoft button is not
there: it needs an app registered with them, and Outlook.com takes no
passwords over IMAP at all.

The board shows the 25 newest messages of each inbox. It only reads: the
inbox is opened read-only, nothing is sent, deleted or marked as read. The
messages are held in memory for three minutes and never written to the
card. No model sees them, not the one on the board and not one on the
internet, and they are not used for the memory, the profile or the stream.

### Get fast and correct answers

Measured on a Pi 3 B+ with LFM2.5-350M: the model reads about 33 tokens per
second and writes about 7 tokens per second.

| Task | Time |
|---|---|
| Home command to a tool call (8 tools, 20 test commands) | 3.5 s, 16 of 20 right |
| The first request after a start, or with new tools | about 9 s |
| A day plan of 76 tokens | 12 s |

- Use tools, one small tool per device, with `enum` for rooms and states. This
  is the format the model was trained on. It was clearly better in the test
  than JSON with a schema or a grammar (8 to 10 of 20 right).
- Keep the system prompt and the tools the same in every request. The server
  keeps their state, so only the new user text is processed.
- Send `"temperature": 0` and `"repeat_penalty": 1.0` for commands: the answer
  must repeat words from the command.
- Keep answers short. Every 7 tokens cost a second.
- Cool the board. After a few minutes of requests the CPU was at 62 degrees
  without a heat sink, and the Pi 3 B+ slows down from 60 degrees.
- A model this small makes mistakes and invents facts. Check the tool call in
  your program before you act on it, and do not use it for anything that must
  not fail.
- Other GGUF models up to 600 MiB work too. A bigger model is slower by about
  its size.

## How updates work

```
SD card
  p1  /boot (FAT, read-only)   firmware, config.txt, tryboot.txt during a trial
        slot-a/                kernel, device trees, cmdline.txt of slot a
        slot-b/                kernel, device trees, cmdline.txt of slot b
  p2  root file system of slot a (ext4)
  p3  root file system of slot b (ext4)
```

`os_prefix` in `config.txt` tells the firmware which slot to start. An update
goes like this:

1. `ota.sh` sends the update's file list. The board answers with the free slot
   and the boot files it already has.
2. `ota.sh` sends only the missing files, as one stream over SSH.
3. The board checks every file by SHA-256, writes the root file system to the
   free partition and the boot files to its folder, and reads everything back
   from the card. The slot is marked complete only after that.
4. The board sets the firmware's one-shot `tryboot` flag and restarts. For this
   one boot the firmware reads `tryboot.txt` (the new slot, with the hardware
   watchdog on) instead of `config.txt`.
5. On the new system, `oraspi-ota watch` keeps the watchdog fed. `ota.sh` logs
   in and runs `oraspi-ota commit`, which makes the new slot the default in
   `config.txt`.
6. If there is no commit within 120 s, the board restarts. If the kernel or the
   system hangs, the watchdog resets the board. Either way the firmware reads
   `config.txt` again and starts the previous system. A power cut during the
   trial does the same.

Measured on a Raspberry Pi 3 B+ over Wi-Fi:

| Case | Result |
|---|---|
| Update with an unchanged kernel (9 MiB sent) | kept, about 40 s in total |
| Rollback to the other slot | kept, about 18 s in total |
| New system: the kernel panics at boot | back on the previous system, reported after about 1 minute |
| New system: starts, but SSH does not | back on the previous system, reported after about 3 minutes |

On the board, updates need only a busybox shell script (`oraspi-ota`) and a
small C program that sets the `tryboot` flag. No other package is installed.

## The system

| Part | Choice |
|---|---|
| Base | Yocto 6.0 "wrynose" LTS (yocto-6.0.5) and meta-raspberrypi, pinned in [layers.conf](layers.conf). |
| Init | busybox init with mdev. No udev, no systemd. |
| Network | `oraspi-network` starts Wi-Fi (wpa_supplicant) and Ethernet in the background. IPv4 address by DHCP (udhcpc), IPv6 addresses from router advertisements. Time sync (ntpd) starts once there is an address, because HTTPS needs a correct clock and the Pi has no RTC. |
| SSH | dropbear, key login only. Host keys are created on the first connection. |
| Tools | busybox (`ping`, `traceroute`, `nslookup`, `ip`, `netstat`, `wget`), `curl`, `wpa_cli`, `ssh`, `scp` |
| Boot | No U-Boot, no splash, `boot_delay=0`, `gpu_mem=16`, kernel `quiet`. |
| Storage | Two root file systems (slot a and b), ext4, read-write. `/boot` is mounted read-only. Logs and `/tmp` are in RAM. `/data` (the language model, the memory of the assistant, the certificate) is made on the rest of the card when the first model is sent. It is ext4 with a journal, mounted read-write. |
| Updates | A/B over SSH with `scripts/ota.sh`, trial boot with the firmware's `tryboot` flag and the hardware watchdog, automatic return to the previous system. |
| Language model | llama.cpp 1.2.0 (`llama-server`) on 127.0.0.1:8080 and the assistant (`oraspi-brain`, Python 3) on 127.0.0.1:8081, both as user `llm`, started at boot when `/data/model.gguf` exists. The model is read into RAM once. Shared on the network, the assistant serves HTTPS on port 443 and `oraspi-names` answers for `oraspi.local`. `oraspi-osint` on 127.0.0.1:8082 searches the web for the assistant. `oraspi-keep` starts each of them again when it stops. |
| Console | Serial console on GPIO 14/15, 115200 baud. |

## Security

- SSH accepts keys only. Password login over SSH is off.
- SSH (TCP port 22) and the pairing service (TCP port 8022) accept
  connections from the network. Check with `netstat -ltnup`. The DHCP and
  NTP clients only send requests.
- The pairing service runs as root and does one thing: it adds an SSH key
  for a computer that proves it knows the password of the board. Until
  `./oraspi key password` sets one, it accepts nothing. Choose a long
  password: it is all that stands between the local network and a root
  login.
- The model server and the assistant listen on 127.0.0.1 only and run as
  their own user, not as root. Reach them from another computer through an SSH
  tunnel. Only `oraspi-llm lan on` opens the assistant to the local network:
  HTTPS on port 443, with a passphrase once you set the lock, a redirect on port 80, and multicast DNS on
  UDP port 5353.
- Tailscale does not run until you install it. Then your own devices reach the
  board from other networks, on the ports that your access rules allow.
- The memory of the assistant and the learned files stay on the board, in a
  directory that only its user can read. Until you set the lock, everyone on the
  local network can read and change them through the chat page after
  `oraspi-llm lan on`. Mail is never given to a model and never leaves the
  board; its passwords are sealed with the passphrase. With a remote model set up, each message goes
  to that service for sorting, and general ones for the answer. After
  `oraspi-llm share on` the facts that fit a message go with it, and all
  facts go to a remote model when the profile is made. Its API key is kept
  in the same directory.
- The search sends only search words to its sources. For the briefing these
  are the names of what you follow. A story that you open is fetched by the
  board, so the site sees the board and not your browser; only the picture
  of the story is loaded by the browser from the site. The board fetches
  only pages of stories it showed or kept, and no address on the local
  network.
- `root` has no password on the serial console. Only someone with physical
  access to the board can use it.
- Only the WPA hash of the Wi-Fi passphrase goes into the image. The passphrase
  itself is not stored in the image, the layer or the build logs.
- wpa_supplicant is built without D-Bus, WPS, P2P, access point mode and
  Hotspot 2.0, so less code faces the network.
- debugfs is not mounted, so kernel internals are not exposed.
- The boot partition is read-only, so a power cut does not leave it dirty.
- Updates come only over SSH, with the root key. The board checks every file of
  an update by SHA-256.
- All upstream sources are pinned by commit, and every download is checked
  against its checksum.

## Troubleshooting

| Problem | What to do |
|---|---|
| `ssh` warns that the host key changed | A new flash creates a new host key. Remove the old one: `ssh-keygen -R 192.168.1.23`. Updates keep the key. |
| `ota.sh`: "The board has no update support" | The card has an image from before update support. Flash it once. |
| `ota.sh`: "The board already runs this build" | Nothing changed since the last update. |
| `ota.sh`: "The update was not kept" | The new system did not start or could not be reached. The board runs the previous system. Check the serial console. |
| `ota.sh` or `ssh`: "Permission denied (publickey)" | The key in `.env` is not your default key. Use `ssh -i path/to/key` or `ORASPI_SSH_OPTS="-i path/to/key"`. |
| `model.sh`: "the model is damaged" | The transfer was cut. Run it again: the old model was not changed. |
| `oraspi-llm status` shows "Server: stopped" with a model | The model is too big for the RAM, or not a model llama.cpp 1.2.0 knows. Run `llama-server -m /data/model.gguf` on the board to see the error. |
| The Pi does not show up on the network | Check the Wi-Fi name, passphrase and country code with `./oraspi configure`, then build and flash again. The serial console shows the address when there is one. |
| The first build stops with a disk or memory error | Give Docker more disk space (about 100 GB) and memory (8 GB or more). |

## Project layout

```
oraspi, oraspi.cmd        command line wrappers (Linux and macOS, Windows)
layers.conf               pinned upstream layers
docker/                   build container: Dockerfile and entrypoint
layers/meta-oraspi/       this project's Yocto layer
  conf/distro/oraspi.conf     distro settings and Raspberry Pi boot options
  conf/templates/default/     local.conf and bblayers.conf for new builds
  classes-recipe/             oraspi-ota-image: boot partition and update file
  files/wic/oraspi.wks.in     SD card layout: boot partition, two root partitions
  recipes-core/images/        oraspi-image: the full package list
  recipes-core/oraspi-ota/    update tool on the board (oraspi-ota)
  recipes-support/llama-cpp/  llama-server, pinned, with one patch
  recipes-support/oraspi-llm/ model tool (oraspi-llm), assistant (oraspi-brain), web search (oraspi-osint), memory care (oraspi-compact), /data
  recipes-connectivity/       oraspi-config (Wi-Fi, SSH key), oraspi-network,
                              oraspi-tailscale
  recipes-*/ (*.bbappend)     changes to busybox, the boot scripts, dropbear,
                              wpa_supplicant, curl, config.txt, fstab and the
                              kernel
scripts/flash.sh          write the image to an SD card (Linux, host)
scripts/ota.sh            update a running board over SSH (host)
scripts/model.sh          send a language model to a running board (host)
scripts/chat.py           terminal chat and login ("./oraspi ai", "./oraspi ssh")
.env.example              settings template
```

## Development

`./oraspi shell` opens a shell in the build environment with `bitbake` and
`devtool` ready. Your layer is at `/work/layers/meta-oraspi` (the same files as
`layers/meta-oraspi` in the project folder), the build is in `/work/build`.

- Add a package: append it to `IMAGE_INSTALL` in
  `layers/meta-oraspi/recipes-core/images/oraspi-image.bb`, then
  `./oraspi build` and `scripts/ota.sh <address>`.
- Change Wi-Fi or SSH settings: `./oraspi configure`, then `./oraspi build`
  and `scripts/ota.sh <address>`.
- Update Yocto: change the commits in `layers.conf`.
- Start the build output from scratch: `./oraspi clean`. To remove everything,
  including downloads and the cache: `docker volume rm oraspi-work`.

## Contributing

Issues and pull requests are welcome. Please keep changes small and focused,
check that the build has no new warnings, and test on a Raspberry Pi when you
can.

## License

[MIT](LICENSE)
