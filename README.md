# project8: a file manager and a terminal in one window

[中文](source/README.zh.md)

Files on the left, a terminal on the right, and both are always in the same folder:

- Type `cd xxx` and the file list follows.
- Double-click a folder and the terminal types the `cd` for you.

```
+------- back, address, search / toolbar -------+
| sidebar | file list         | terminal (tabs) |
|         |-------------------|                 |
|         | tabs: results,    |                 |
|         | programs, Changes,|                 |
|         | Revert, bin       |                 |
+-----------------------------------------------+
```

It looks like Windows File Explorer in dark mode, and every divider can be dragged.

**Contents:**
[What you need](#what-you-need) ·
[Install and open](#install-and-open) ·
[First five minutes](#first-five-minutes) ·
[Guide to every feature](#guide-to-every-feature) ·
[Commands](#commands) ·
[Keys](#keys) ·
[Problems and fixes](#problems-and-fixes) ·
[Limits](#limits) ·
[For developers](#for-developers)

## What you need

| | Needed? | How to get it |
|---|---|---|
| **Windows 11** | Yes | Developed and tested only on Windows 11. It doesn't run on Linux or macOS. |
| **WSL with a Linux** | For the Linux terminal | See below. Without it, project8 opens its own simpler terminal. |

`project8.exe` brings its own Python. Only to run or change the source code do you need Python yourself; see [For developers](#for-developers).

**To install WSL**, open PowerShell as administrator, run this, and restart the computer. Then open Kali once from the Start menu to choose a user name and password.

```powershell
wsl --install -d kali-linux
```

Kali is what project8 was developed with. `wsl --install` alone gives you Ubuntu, which should work too, but hasn't been tested.

**Tools inside Linux.** A new Kali has very few tools. For CTFs, these are a good start. Type them in a Linux tab; the password stays invisible while you type it.

```bash
sudo apt update
sudo apt install file binutils xxd libimage-exiftool-perl binwalk zip unzip gdb nmap
```

## Install and open

1. Put the folder `project8-app` where you want to keep it. If you got `project8-app.zip`, unzip it first.
2. Open `project8.exe` in it.

Keep `project8.exe` together with the folder `files`; it doesn't work without it. Windows may warn about an unknown publisher, because the program isn't signed.

To add it to the Start menu and the desktop, open PowerShell in that folder and run this once. Run it again if you move the folder.

```powershell
powershell -ExecutionPolicy Bypass -File files\install.ps1
```

## First five minutes

1. Double-click a folder on the left. The terminal types `cd ...`.
2. Click the up arrow at the top left to go back up.
3. Click the terminal and type `ls`.
4. Type `mkdir play && cd play`, then `touch demo{1..5}.txt`. Five files appear on the left.
5. Type `changes`. The list shows what each command did. Find the number in front of `touch`, for example 2.
6. Type `revert 2`. The terminal waits. On the left, click **Select all**, then **Revert selected**. Answer `y`, and the five files are gone again.

## Guide to every feature

### 1. Which terminal am I in?

The name on the tab tells you. Click **+** next to the tabs to open another one.

| Tab | What it is | Use it for |
|---|---|---|
| **Linux** | The real bash of your WSL. project8 starts with it. | Almost everything |
| **project8** | project8's own terminal. Type `help` in it for all its commands. | Results as clickable tabs, easy `vi` and `cat`, running Windows commands |
| **PowerShell**, **Command Prompt** | The real Windows ones | Windows work, if you already know them |

Each tab has its own folder, and the file list follows the tab you are in. `exit` or the x closes a tab; closing the last one closes project8.

**What works where:**

| | Linux | project8 | PowerShell, Command Prompt |
|---|---|---|---|
| File list follows `cd` | ✓ | ✓ | ✓ |
| `@` for the selected files | ✓ | ✓ | |
| `changes`, `revert` | ✓ | ✓ | |
| `trash`, `restore`, `web`, `app` | ✓ | ✓ | |
| `rm` goes to the Recycle Bin | ✓ on Windows drives | ✓ | |
| `{1..5}`, `&&`, vim, gdb, nc, ssh | ✓ | | some |
| `find` and `ls *.pdf` open as tabs | | ✓ | |

### 2. Find folders and files

| To do this | Do this |
|---|---|
| Open a folder | Double-click it, click it in the sidebar, or `cd folder` |
| Go back, forward, up | The arrows at the top left |
| Jump to a path | Click a part of the address bar, or click its empty space, paste a path and press Enter |
| Sort | Click a heading (Name, Date modified ...) and click again to reverse, or use **Sort** |
| Hide dates and sizes | **View** → **List** |
| Find files by name, subfolders too | Type part of the name in the search box and press Enter |
| Find text inside files | `grep -r flag .` |
| See size, type and dates of a file | Select it and click **Details** |
| Open a file in its Windows app | Double-click it, or **Open**. It opens in a tab, see [part 10](#10-programs-and-websites-inside-the-window) |
| Open this folder in File Explorer | **...** → **Open in Explorer** |

Search results open as a tab at the bottom left. Right-click a result → **Reveal in folder** to go where it is.

**Pin a folder:** right-click it in the file list → **Pin to sidebar**. Right-click it in the sidebar to unpin it.

### 3. Select files and use them in a command

Click selects one, Ctrl+click adds more, Ctrl+A selects all. To select a range, drag from the empty space beside a name; dragging the name itself takes that file somewhere else (part 4).

Then write `@` in a command. It stands for the selected files:

```bash
file @
strings @ | grep flag
python3 @
```

When you press Enter in Linux, `@` changes into the real names, so you see what runs. An `@` in quotes or inside a word (`me@host`) is left alone.

### 4. Make, rename, copy and move

| To do this | With the mouse or keys | With a command |
|---|---|---|
| New folder | **New** → **Folder** | `mkdir name` |
| New file | **New** → **Text file** | `touch name.txt` |
| Many at once | | `touch demo{1..100}.txt` (Linux) |
| Rename | F2 | `mv old.txt new.txt` |
| Copy | Ctrl+Shift+C, go to the other folder, click the file list, Ctrl+Shift+V | `cp a.txt backup`, folders: `cp -r folder backup` |
| Move | The same with Ctrl+X | `mv a.txt backup` |

**With other programs:** files you copy or cut here can be pasted in File Explorer, Discord, an email and so on, and files copied there can be pasted here. Windows has one clipboard, so copying anything else replaces them.

**By dragging** one file or folder by its icon or name:

- **Onto a folder:** moves it there. The folder turns green, and you see the `mv` in the terminal. It can be a folder in the list, in the sidebar, or a part of the address bar (to move something up).
- **Out:** onto another program, also one in a tab. It gets a copy.
- **In:** drop files from another program on the file list. They are copied into the folder you are in, and you see the `cp` in the terminal.

Press Esc while dragging to cancel. A move can be taken back with `revert`. For several files, use cut or copy and paste.

Names with spaces or symbols need quotes: `rm 'my file.txt'`. Or type the first letters and press **Tab**.

The toolbar works by running commands. From a Linux tab, most of them run in a project8 terminal behind it, which you can open to see them.

### 5. Delete, and the Recycle Bin

Select files and press **Delete**:

- In a Linux tab, the `rm` command is typed for you. **Enter** deletes, **Ctrl+C** cancels.
- Anywhere else, project8 asks in the project8 terminal. Type `y` to delete.

You can also type it: `rm a.txt`, or `rm -r folder`. In Linux `rm` doesn't ask first.

Deleted files go to the **Recycle Bin**, into a folder named after today, such as `2026-12-20`. To get them back:

1. Click **Recycle Bin** in the sidebar, or type `trash`.
2. Open the day and select the files, or select the whole day.
3. Click **Restore**.

Faster, if you know the name: `restore report.docx`. `trash report` shows only names with "report" in them.

> **These delete for good, without the Recycle Bin:** files inside Linux (such as `~`), `sudo rm`, `rm -i`, `command rm`, and `rm` inside a script.

Windows' own Recycle Bin shows the day folders but can't look inside them. Restoring there puts the whole day in `Deleted files` in your user folder, so use project8 to restore single files.

### 6. See what a command did: `changes`

`changes` (or **...** → **Changes**) lists every command that added, removed, moved or changed files, with a number. It is only for reading.

It works for any command, also for your own scripts such as `python3 clean.py`, because project8 compares the folder before and after.

### 7. Take a command back: `revert`

1. Type `revert 5` for step 5, `revert 5-10` for several, or `revert` for all of them. The terminal waits; **Ctrl+C** cancels.
2. The **Revert** tab shows what can be taken back. Select files, or use **Select all**. Selecting a step means everything in it.
3. Click **Revert selected**.
4. The terminal lists what will happen and asks. Only `y` does it.

Files that were added go to the Recycle Bin, removed ones come back, and moved ones go back. A revert is a step too, so you can revert the revert.

Good to know:

- **What is inside a file is not kept.** A *changed* file is shown, but can't be taken back. Use Git for that.
- Steps can rely on each other. If you made `a.txt`, renamed it to `b.txt` and deleted it, `revert` on the first step takes back all three, newest first. They are in the list before you answer y; steps about other files stay as they are.
- project8 looks at the folder you are in and the ones inside it. If there are more than 2000 files, it only looks at the top level, so work in a project folder, not on the desktop.
- The steps are forgotten when you close project8.

### 8. Read and edit files

**In a Linux tab**, use `cat`, `less`, `nano` or `vim` as always. `nano` is the easiest: Ctrl+O and Enter saves, Ctrl+X leaves.

**In a project8 terminal**, `cat a.txt` and `vi a.txt` open in a tab at the bottom right:

- Just type to edit; you don't press `i` first. **Ctrl+S saves and closes.**
- To leave without saving, press Esc, then type `:q!`.
- Long texts open in a **reading view** with a normal font. **AA** turns it on or off, and the double arrow gives it the full height.

### 9. Run and stop programs

**In a Linux tab**, programs run as in any Linux terminal, and you can type into them: `python3`, `gdb`, `nc`, `ssh`, `top`. **Ctrl+C** stops them. Shift+Page Up scrolls back.

**In a project8 terminal**, what a program prints goes to the **Output** tab below. Pick an older command under **Past commands** to see its output again. A program that takes longer than a second gets its own tab, so you can keep typing:

- ✓ on the tab means it ended normally, ✗ that it failed or was stopped.
- To stop it, click in its tab and press Ctrl+C.
- **Running** in the toolbar is red while something runs there. Click it to stop programs one by one.
- `linux <command>` runs one command in Linux, and Windows commands such as `ipconfig` work too.

### 10. Programs and websites inside the window

The area under the file list holds windows of your other programs: Chrome, VS Code, Notepad, Claude ... One tab is one window. There are four ways to get one in:

| Do this | What happens |
|---|---|
| Double-click a file, or **Open** | It opens in its Windows app, and that window comes into a tab |
| Drag a window by its title bar onto the area | It gets a tab when you let go |
| **+** at the bottom left | Choose an open window, or start a program |
| `app chrome`, `app vscode`, `app notepad` | An open window of that program, or a new one. Again: the next window |

- The window moves and resizes with its tab.
- **To take it out**, drag it away by its title bar, maximise it, or close the tab with **×**. The program stays open; only its own × closes it.
- You can drag a file from the file list into the program, for example into VS Code.
- The double arrow makes the tab taller, over the file list. A program that can't get small enough does this by itself.

**Websites** open in a new window of your own browser, also in a tab:

| Type | What opens |
|---|---|
| `web cyberchef` | CyberChef |
| `web example.com` | That address |
| `web what is rot13` | A Google search |

You are signed in to the same accounts as always, because it is your own browser. project8 stores no cookies, passwords or history.

### 11. Try out your own website

1. In a project8 terminal, go to the folder with the web page and type `python -m http.server 8000 --bind 127.0.0.1`. `--bind 127.0.0.1` means only your own computer can open it.
2. A tab called `server :8000` appears at the bottom right.
3. Type `web localhost:8000`.
4. To stop it, click in the `server :8000` tab and press Ctrl+C.

### 12. Zip and unzip

These are for the project8 terminal. In Linux, `zip` and `unzip` are Linux's own, with other options (`unzip file.zip -d out`).

| Type | What it does |
|---|---|
| `zip homework.zip report.pdf images` | Packs a file and a folder |
| `zip homework.zip @` | Packs the selected files |
| `unzip -l homework.zip` | Only lists what is inside |
| `unzip homework.zip out` | Unpacks into the folder `out` |
| `unzip -P password file.zip` | For a zip with a password |

Files that already exist are skipped, unless you add `-o`.

### 13. Protected folders (administrator)

Some folders, such as `C:\ProgramData`, belong to Windows. If `rm` says it needs administrator rights, click **...** → **Restart as administrator** and answer Windows with Yes. project8 opens again in the same folder, with a red **Administrator** label.

Everything you open from that window has these rights too, so don't run downloaded or CTF files there. Close it when you are done.

## Commands

These are project8's own, and work in Linux and project8 tabs:

| Command | What it does |
|---|---|
| `changes` | Lists what each command did to files |
| `revert 5`, `revert 5-10`, `revert` | Takes back a step, several, or lets you choose from all |
| `trash`, `trash word` | Opens the Recycle Bin, or only names with that word |
| `restore name`, `restore 2026-12-20` | Puts back a file, or a whole day |
| `web address` | Opens a website in your browser, in a tab |
| `app name` | Puts the window of a program in a tab |

In Linux, all other commands are the normal ones. A project8 terminal has its own versions of these:

| Command | What it does |
|---|---|
| `cd` `ls` `pwd` | Change folder, list files, show the full path |
| `find` `grep` | Search by name, search inside files |
| `cat` `vi` `head` `tail` | View, edit, show the start, show the end |
| `cp` `mv` `rm` | Copy, move or rename, delete |
| `mkdir` `rmdir` `touch` | Make a folder, remove an empty one, make a file |
| `wc` `stat` | Count lines and words, show size and dates |
| `zip` `unzip` | Pack, unpack |
| `open` | Open in its Windows app |
| `linux` | Run one command in Linux |
| `history` `which` `help` | Past commands, where a command is, all commands |
| `close` `clear` `exit` | Close the tab below, clear the screen, close the terminal |

## Keys

| Key | What it does |
|---|---|
| Ctrl+C | In a terminal: stop the program, or cancel what you typed. It never copies there. |
| Ctrl+Shift+C / Ctrl+Shift+V | Copy / paste, for text and for files |
| Ctrl+X, Ctrl+A | In the file list: cut, select all |
| F2, Delete | Rename, delete |
| Tab | Complete a command (`histo` → `history`), file or folder name. If several fit, it lists them: at once in a project8 tab, on the second Tab in Linux. |
| ↑ ↓ | Go through past commands |
| Shift+Page Up / Page Down | Scroll in a Linux, PowerShell or Command Prompt tab |
| Ctrl+S | Save and close in project8's `vi` |
| Esc | Go from a tab below back to the project8 terminal |

## Problems and fixes

| What you see | What to do |
|---|---|
| `command not found` in Linux | It isn't installed: `sudo apt install name`. If apt can't find it, run `sudo apt update` first. |
| The password doesn't show while typing | That is normal in Linux. Type it and press Enter. |
| project8 starts with a `project8` tab, not Linux | WSL isn't installed. See [What you need](#what-you-need). |
| `nothing to take back there` | The step was already reverted, or only changed what is inside files. |
| A change is missing in `changes` | It was made in PowerShell or Command Prompt, inside Linux (outside `/mnt`), or deep in a folder with more than 2000 files. |
| `needs administrator rights` | See [part 13](#13-protected-folders-administrator). |
| Nothing happens when you type | A program or a `revert` is still waiting. Press Ctrl+C. |
| The shortcut stopped working | Run `files\install.ps1` again, see [Install and open](#install-and-open). |
| After an update, nothing changed | Close project8 completely and open it again. |

## Limits

- The real terminals have no mouse support inside programs (clicking in `htop` or `vim`), and the Linux one always uses bash.
- After you resize the window, programs like `top` may look wrong until they next refresh.
- In a project8 terminal you can't type into a running program, `cp`, `mv` and `grep` can't be stopped halfway, and copying a very large folder freezes the window until it is done.
- On Windows, stopping a command ends it by force, so `finally` in Python doesn't run.
- If project8 runs as administrator, normal programs can't drop files on it. That is a rule of Windows.
- A program in a tab is still its own window, kept in the right place. So it follows a moment later when you move project8, and a program that runs as administrator can't be put in a tab.
- Only real files can be dropped. For a picture on a web page or a file inside an open zip, save or unzip it first.
- Once a dragged file has left the project8 window, you can't go back to a folder with it. Let go and drag again.
- While you drag a file out, the window waits until you let go. Running commands go on.
- `zip` in a project8 terminal can't make zips with a password or open AES-encrypted ones.
- Files a script deletes can only be brought back on the C: drive, and not if they are read-only, only in the cloud, or inside `.git`, `node_modules` or `venv`.
- A file that a script deletes keeps taking up space until you close project8, so that `revert` can bring it back.

## For developers

The code is in the folder `source`. Run the commands below in that folder. To read everything in one file, open `project8-source.md`.

| File | What is in it |
|---|---|
| `GUI-interface.py` | Start here: window layout, file list, result tabs |
| `gui_chrome.py` | Toolbar, sidebar, copy and paste |
| `address_bar.py` | Address bar and search box |
| `shell_icons.py` | Asks Windows for file icons and type names |
| `changes.py` | Records what each command did to files, and takes it back |
| `revert.py` | `changes`, `revert` and their tabs |
| `recycle_bin.py` | The Recycle Bin: day folders, its tab, Restore |
| `admin.py` | Restart as administrator |
| `one_window.py` | Brings the open window to the front instead of opening a second |
| `terminal_tabs.py` | The terminal tabs and switching between them |
| `real_terminal.py` | A real terminal tab: shows the screen, sends the keys |
| `console.py` | Starts a shell in a real Windows console (ConPTY) |
| `screen.py` | Works out the screen from what a program prints: cursor, colours, scrolling |
| `linux_start.sh` | Start of every Linux tab: reports its folder and commands, safe `rm`, `revert` |
| `cli_interface.py` | One project8 terminal, the tabs below it, running commands |
| `unix_commands.py` | Linux-style commands: `cp`, `mv`, `grep`, `zip` ... |
| `zip_tool.py` | Packs and unpacks, as a separate background program |
| `running.py` | One running command: reads its output, stops it |
| `ports.py` | Checks whether a command opened a port (is it a server?) |
| `wsl_bridge.py` | Decides whether a command runs in Windows or WSL |
| `app_tab.py` `app_windows.py` | A tab with the window of another program / finding and moving such windows |
| `websites.py` | The command `web`: opens your browser |
| `file_clipboard.py` `file_drag.py` | Files on the Windows clipboard / dragged to and from other programs |
| `move_drag.py` | Dragging a file onto a folder |
| `completion.py` | What Tab fills in for commands |
| `com.py` | Calling Windows' COM objects, for dragging |
| `build` | Makes `project8.exe`: `launcher.c` is the program, `build.py` puts everything together, `one_file.py` makes `project8-source.md` |
| `tests` | The automatic tests |
| `theme.py` | Colours, fonts, icons, rounded widgets |
| `install.ps1` `project8.ico` | Makes the shortcuts / the icon |

Pinned sidebar folders are kept in `%LOCALAPPDATA%\project8\pins.json`.

### Run the source code

This needs [Python](https://www.python.org/downloads/) 3.12 or newer (tested with 3.13; tick **Add python.exe to PATH**) and Pillow, which draws the icons.

```powershell
pip install pillow
python GUI-interface.py
```

### Make project8.exe

```powershell
python build/build.py
```

This takes about 15 seconds and makes the folder `project8-app`, the zip `source\dist\project8-app.zip` to give to others, and `project8-source.md`. It needs `gcc`, for example from [MSYS2](https://www.msys2.org). The exe is a small C program that runs the Python beside it. **After changing the code, build again**: the exe has its own copy in `files`. Close project8 first.

### Tests

After changing something, run this in the project folder. It takes about two minutes.

```powershell
python -m unittest discover tests
```

`OK` at the end means everything works. A project8 window opens and works by itself; it moves the mouse too, so don't use the mouse, the keyboard or the clipboard meanwhile. Run one part with `-p`, for example `python -m unittest discover tests -p test_linux.py`.

The tests use their own temporary folder, never your files. They cover the terminals, the Recycle Bin, `changes` and `revert`, the clipboard, dragging and programs in tabs.

### Things you may want to change

- Short names for websites: `SITES` in `websites.py`
- How long before a command gets its own tab: `OWN_TAB_SECONDS` in `cli_interface.py`
- How long a path can be before the prompt shortens it: `MAX_PROMPT` in `cli_interface.py`
- Colours, and how high the file list is (`TOP_SHARE`): the top of `theme.py`

### Where the idea came from

The file list should do more than follow the path. It should understand the commands: `ls *.pdf` highlights the matches,
the files you select become `$sel` (or `@`) in the terminal, `rm` marks files red before deleting them, and
`find` / `grep -r` results become a list you can click. All four work now.

Similar tools: KDE Dolphin (F4 opens a terminal), Total Commander, yazi, ranger, Midnight Commander.
