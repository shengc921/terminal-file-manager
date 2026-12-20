# project8：文件管理器 + 终端，在同一个窗口

[English](../README.md)

左边是文件，右边是终端，两边永远在同一个文件夹：

- 输入 `cd xxx`，文件列表跟着走。
- 双击文件夹，终端会自动帮你输入 `cd`。

```
+---------- 后退、地址、搜索 / 工具栏 -------+
| 侧边栏 | 文件列表          | 终端（标签）   |
|        |-------------------|                |
|        | 标签：搜索结果、  |                |
|        | 网页、Changes、   |                |
|        | Revert、回收站    |                |
+--------------------------------------------+
```

界面像 Windows 文件管理器的深色模式，分隔线都可以拖动。

**目录：**
[需要准备什么](#需要准备什么) ·
[安装和打开](#安装和打开) ·
[前五分钟](#前五分钟) ·
[全部功能指南](#全部功能指南) ·
[命令](#命令) ·
[按键](#按键) ·
[遇到问题](#遇到问题) ·
[限制](#限制) ·
[给开发者](#给开发者)

## 需要准备什么

| | 必须吗 | 怎么装 |
|---|---|---|
| **Windows 11** | 必须 | 只在 Windows 11 上开发和测试，不能在 Linux 或 macOS 上运行。 |
| **WSL 和一个 Linux** | 要用 Linux 终端才需要 | 见下面。没有的话，project8 会用自己的简单终端。 |
| **Edge WebView2** | 要看网页才需要 | Windows 11 自带 |

`project8.exe` 自带 Python。只有想直接运行或修改源代码，才要自己装 Python，见[给开发者](#给开发者)。

**安装 WSL**：用管理员身份打开 PowerShell，运行下面这行，再重启电脑。然后从开始菜单打开一次 Kali，设定用户名和密码。

```powershell
wsl --install -d kali-linux
```

project8 是用 Kali 开发的。只输入 `wsl --install` 会装 Ubuntu，应该也能用，但没有测试过。

**Linux 里的工具。** 刚装好的 Kali 工具很少。打 CTF 可以先装这些，在 Linux 标签里输入；输入密码时屏幕不会显示。

```bash
sudo apt update
sudo apt install file binutils xxd libimage-exiftool-perl binwalk zip unzip gdb nmap
```

## 安装和打开

1. 把 `project8-app` 文件夹放到你想长期保存的地方。拿到的是 `project8-app.zip` 就先解压。
2. 打开里面的 `project8.exe`。

`project8.exe` 要和 `files` 文件夹放在一起，分开就打不开。程序没有签名，所以 Windows 可能会提醒"未知发布者"。

想加进开始菜单和桌面，就在那个文件夹里打开 PowerShell，运行一次。移动了文件夹要再运行一次。

```powershell
powershell -ExecutionPolicy Bypass -File files\install.ps1
```

## 前五分钟

1. 双击左边任意一个文件夹，终端会自动输入 `cd ...`。
2. 点左上角的向上箭头，回到上一层。
3. 点一下终端，输入 `ls`。
4. 输入 `mkdir play && cd play`，再输入 `touch demo{1..5}.txt`。左边会出现 5 个文件。
5. 输入 `changes`，会列出每条命令做了什么。看 `touch` 前面的编号，例如 2。
6. 输入 `revert 2`，终端会停下来等。在左边点 **Select all**，再点 **Revert selected**，回答 `y`，那 5 个文件就撤掉了。

## 全部功能指南

### 1. 我在哪种终端里？

看标签上的名字。点标签旁边的 **+** 可以再开一个。

| 标签 | 是什么 | 用来做什么 |
|---|---|---|
| **Linux** | WSL 里真正的 bash，project8 一打开就是它 | 几乎所有事 |
| **project8** | project8 自己的终端，输入 `help` 看全部命令 | 结果开成可以点的标签、简单的 `vi` 和 `cat`、运行 Windows 命令 |
| **PowerShell**、**Command Prompt** | Windows 真正的终端 | 已经会用它们的人 |

每个标签有自己的文件夹，文件列表会跟着你正在用的那个。`exit` 或 x 关闭标签，关掉最后一个就退出 project8。

**哪里能用什么：**

| | Linux | project8 | PowerShell、Command Prompt |
|---|---|---|---|
| 文件列表跟着 `cd` | ✓ | ✓ | ✓ |
| 用 `@` 代表选中的文件 | ✓ | ✓ | |
| `changes`、`revert` | ✓ | ✓ | |
| `trash`、`restore`、`web`、`app` | ✓ | ✓ | |
| `rm` 放进回收站 | ✓ 在 Windows 的盘 | ✓ | |
| `{1..5}`、`&&`、vim、gdb、nc、ssh | ✓ | | 一部分 |
| `find`、`ls *.pdf` 开成标签 | | ✓ | |

### 2. 找文件夹和文件

| 想做的事 | 怎么做 |
|---|---|
| 进入文件夹 | 双击，或点侧边栏，或 `cd 文件夹名` |
| 后退、前进、上一层 | 左上角的箭头 |
| 跳到某个路径 | 点地址栏里的某一段，或点空白处粘贴路径，按回车 |
| 排序 | 点标题（Name、Date modified ...），再点一次反过来；或用 **Sort** |
| 隐藏日期和大小 | **View** → **List** |
| 按名字找文件（包括子文件夹） | 在搜索框输入一部分名字，按回车 |
| 找文件里面的文字 | `grep -r flag .` |
| 看大小、类型、日期 | 选中文件，点 **Details** |
| 用 Windows 的程序打开 | 双击，或点 **Open** |
| 用 File Explorer 打开这个文件夹 | **...** → **Open in Explorer** |

搜索结果会开成左下角的标签。右键一个结果 → **Reveal in folder**，跳到它所在的文件夹。

**固定文件夹：** 在文件列表里右键 → **Pin to sidebar**。在侧边栏右键可以取消。

### 3. 选中文件，交给命令

单击选一个，Ctrl+单击加选，Ctrl+A 全选。要选一片，从名字旁边的空白处开始拖；拖名字本身是把这个文件拿到别的地方（见第 4 部分）。

然后在命令里写 `@`，它代表选中的文件：

```bash
file @
strings @ | grep flag
python3 @
```

在 Linux 里按回车时，`@` 会变成真正的文件名，所以你看得到实际运行了什么。引号里的 `@`，以及单词里的（`me@host`）不会变。

### 4. 新建、改名、复制、移动

| 想做的事 | 鼠标或按键 | 命令 |
|---|---|---|
| 新建文件夹 | **New** → **Folder** | `mkdir 名字` |
| 新建文件 | **New** → **Text file** | `touch 名字.txt` |
| 一次建很多 | | `touch demo{1..100}.txt`（Linux） |
| 改名 | F2 | `mv 旧.txt 新.txt` |
| 复制 | Ctrl+Shift+C，进入目标文件夹，点一下文件列表，Ctrl+Shift+V | `cp a.txt backup`，文件夹用 `cp -r 文件夹 backup` |
| 移动 | 同上，改用 Ctrl+X | `mv a.txt backup` |

**和其他程序：** 在这里复制或剪切的文件，可以粘贴到 File Explorer、Discord、邮件等；在那边复制的文件，也可以粘贴到这里。Windows 只有一个剪贴板，所以复制别的东西会取代它们。

**用拖的**，按住一个文件或文件夹的图标或名字：

- **拖到文件夹上：** 移动过去。那个文件夹会变绿，终端里看得到 `mv`。可以是列表里的文件夹、侧栏的文件夹，或地址栏的一段（把东西移到上一层）。
- **拖出去：** 放到其他程序或网页标签上，对方得到一份复制。
- **拖进来：** 把其他程序的文件放到文件列表上，会复制到当前文件夹，终端里看得到 `cp`。

拖的时候按 Esc 取消。移动了可以用 `revert` 恢复。很多个文件就用剪切或复制，再粘贴。

名字里有空格或符号要加引号：`rm 'my file.txt'`。也可以输入开头几个字母，再按 **Tab**。

工具栏的按钮其实是在运行命令。在 Linux 标签里，大多数会在后面的 project8 终端里运行，点过去就能看到。

### 5. 删除和回收站

选中文件，按 **Delete**：

- 在 Linux 标签里，会帮你把 `rm` 命令打好。按**回车**删除，按 **Ctrl+C** 取消。
- 其他情况，会在 project8 终端里问你，输入 `y` 才删。

也可以自己输入：`rm a.txt`，文件夹用 `rm -r 文件夹`。在 Linux 里 `rm` 不会先问。

删掉的文件会进**回收站**，放在以当天日期命名的文件夹里，例如 `2026-12-20`。要找回来：

1. 点侧边栏的 **Recycle Bin**，或输入 `trash`。
2. 展开那一天，选中文件；也可以直接选中整天。
3. 点 **Restore**。

知道名字的话更快：`restore report.docx`。`trash report` 只显示名字里有 "report" 的。

> **以下是彻底删除，不进回收站：** Linux 内部的文件（例如 `~`）、`sudo rm`、`rm -i`、`command rm`，以及脚本里的 `rm`。

Windows 自己的回收站里看得到日期文件夹，但不能点进去。在那里还原，会把一整天的文件放到用户文件夹的 `Deleted files` 里，所以要还原单个文件请用 project8。

### 6. 看命令做了什么：`changes`

`changes`（或 **...** → **Changes**）列出每条增加、删除、移动或改过文件的命令，并有编号。它只能看。

什么命令都可以，包括你自己的脚本，例如 `python3 clean.py`，因为 project8 会比较运行前后的文件夹。

### 7. 撤销命令：`revert`

1. 输入 `revert 5`（第 5 步）、`revert 5-10`（几步）或 `revert`（全部步骤）。终端会停下来等，按 **Ctrl+C** 取消。
2. **Revert** 标签列出可以撤销的文件。选文件，或按 **Select all**。选中一个步骤，就是选它里面的全部。
3. 点 **Revert selected**。
4. 终端会列出要做什么再问你，输入 `y` 才会执行。

增加的文件会进回收站，删掉的会回来，移动的会回到原处。撤销本身也是一步，所以撤错了还能撤回来。

要知道的：

- **不保存文件内容。** *changed* 的文件会显示，但不能撤销。要恢复内容请用 Git。
- 步骤可以互相依赖。例如新建 `a.txt`，改名成 `b.txt`，再删掉：撤销第一步时，会从最新的开始把这三步一起恢复。回答 y 之前就看得到会恢复哪些；和这个文件无关的步骤不受影响。
- project8 会看你所在的文件夹和里面的子文件夹。超过 2000 个文件时只看第一层，所以请在项目文件夹里工作，不要在桌面。
- 关掉 project8，步骤就清空了。

### 8. 查看和编辑文件

**在 Linux 标签里**，照常用 `cat`、`less`、`nano`、`vim`。最简单的是 `nano`：Ctrl+O 再按回车保存，Ctrl+X 离开。

**在 project8 终端里**，`cat a.txt` 和 `vi a.txt` 会开在右下角的标签：

- 直接打字就能编辑，不用先按 `i`。**Ctrl+S 保存并关闭。**
- 不想保存：按 Esc，再输入 `:q!`。
- 文字多的文件会用**阅读视图**打开，字体比较好读。**AA** 可以开关，双箭头可以让它占满高度。

### 9. 运行和停止程序

**在 Linux 标签里**，和一般的 Linux 终端一样，也可以给程序输入文字：`python3`、`gdb`、`nc`、`ssh`、`top`。**Ctrl+C** 停止，Shift+Page Up 往上滚。

**在 project8 终端里**，程序的输出在下面的 **Output** 标签。在 **Past commands** 里选以前的命令，可以再看它的输出。运行超过 1 秒的程序会有自己的标签，你可以继续输入：

- 标签上 ✓ 是正常结束，✗ 是出错或被停止。
- 要停止，点进它的标签，按 Ctrl+C。
- 有程序在那里运行时，工具栏的 **Running** 是红色的，点开可以逐个停止。
- `linux <命令>` 在 Linux 里运行一条命令；`ipconfig` 这类 Windows 命令也能用。

### 10. 在窗口里放程序和网页

**程序：Chrome、VS Code、记事本、Claude……** 点左下角的 **+**，选一个已经打开的窗口，或者启动一个程序。也可以输入命令：

| 输入 | 结果 |
|---|---|
| `app chrome` | 把一个打开着的 Chrome 窗口放进标签。没有就启动 Chrome |
| 再输入一次 `app chrome` | 下一个 Chrome 窗口有自己的标签 |
| `app vscode`、`app notepad`、`app claude` | 开始菜单里的程序都可以，只写一部分名字也行 |

- 一个标签就是一个窗口，窗口会跟着标签移动、改变大小。
- **拿出来：** 按住它的标题栏拖走、把它最大化，或点标签的 **×**。程序不会关闭，要按它自己的 × 才会关。
- 可以把文件列表里的文件拖进程序里，例如拖进 VS Code。
- 双箭头可以把标签放大，盖住文件列表。程序缩不到那么小时，会自动放大。

**网页**

| 输入 | 会打开 |
|---|---|
| `web cyberchef` | CyberChef |
| `web example.com` | 那个网址 |
| `web what is rot13` | Google 搜索 |

**+** > **Web page** 会打开 Google。地址旁边的双箭头可以把网页放大。网页里用普通的 Ctrl+C 复制，粘贴到终端用 Ctrl+Shift+V。

### 11. 试看自己做的网站

1. 在 project8 终端里，进入放网页的文件夹，输入 `python -m http.server 8000 --bind 127.0.0.1`。`--bind 127.0.0.1` 表示只有自己的电脑能打开。
2. 右下角会出现 `server :8000` 标签。
3. 输入 `web localhost:8000`。
4. 要停止，点进 `server :8000` 标签，按 Ctrl+C。

### 12. 压缩和解压

这些是 project8 终端里的写法。Linux 里的 `zip`、`unzip` 是 Linux 自己的，选项不同（`unzip file.zip -d out`）。

| 输入 | 作用 |
|---|---|
| `zip homework.zip report.pdf images` | 打包一个文件和一个文件夹 |
| `zip homework.zip @` | 打包选中的文件 |
| `unzip -l homework.zip` | 只看里面有什么 |
| `unzip homework.zip out` | 解压到 `out` 文件夹 |
| `unzip -P 密码 file.zip` | 有密码的 zip |

已经存在的文件会跳过，加 `-o` 才会替换。

### 13. 受保护的文件夹（管理员权限）

有些文件夹属于 Windows，例如 `C:\ProgramData`。如果 `rm` 说需要管理员权限，点 **...** → **Restart as administrator**，再在 Windows 的确认里点"是"。project8 会在同一个文件夹重新打开，并显示红色的 **Administrator**。

从这个窗口打开的东西也都有这些权限，所以不要在里面运行下载来的或 CTF 的文件。用完就关掉。

## 命令

这些是 project8 自己的命令，在 Linux 和 project8 标签里都能用：

| 命令 | 作用 |
|---|---|
| `changes` | 列出每条命令对文件做了什么 |
| `revert 5`、`revert 5-10`、`revert` | 撤销一步、几步，或从全部步骤里选 |
| `trash`、`trash 词` | 打开回收站，或只显示名字里有那个词的 |
| `restore 名字`、`restore 2026-12-20` | 还原一个文件，或一整天 |
| `web 网址` | 打开网页 |
| `app 名字` | 把程序的窗口放进标签 |

在 Linux 里，其他命令都是原本的。project8 终端有自己的版本：

| 命令 | 作用 |
|---|---|
| `cd` `ls` `pwd` | 换文件夹、列出文件、显示完整路径 |
| `find` `grep` | 按名字找、按内容找 |
| `cat` `vi` `head` `tail` | 查看、编辑、看开头、看结尾 |
| `cp` `mv` `rm` | 复制、移动或改名、删除 |
| `mkdir` `rmdir` `touch` | 新建文件夹、删空文件夹、新建文件 |
| `wc` `stat` | 数行数和字数、看大小和日期 |
| `zip` `unzip` | 打包、解压 |
| `open` | 用 Windows 的程序打开 |
| `linux` | 在 Linux 里运行一条命令 |
| `history` `which` `help` | 以前的命令、命令在哪、全部命令 |
| `close` `clear` `exit` | 关下面的标签、清屏、关闭终端 |

## 按键

| 按键 | 作用 |
|---|---|
| Ctrl+C | 在终端里：停止程序，或取消正在输入的内容。它在终端里不是复制。 |
| Ctrl+Shift+C / Ctrl+Shift+V | 复制 / 粘贴，文字和文件都可以 |
| Ctrl+X、Ctrl+A | 在文件列表里：剪切、全选 |
| F2、Delete | 改名、删除 |
| Tab | 补全命令（`histo` → `history`）、文件名或文件夹名。有多个可能时会列出来：project8 标签里马上列，Linux 里按第二次才列。 |
| ↑ ↓ | 找以前的命令 |
| Shift+Page Up / Page Down | 在 Linux、PowerShell、Command Prompt 标签里滚动 |
| Ctrl+S | 在 project8 的 `vi` 里保存并关闭 |
| Esc | 从下面的标签回到 project8 终端 |

## 遇到问题

| 看到什么 | 怎么办 |
|---|---|
| Linux 里显示 `command not found` | 没有安装：`sudo apt install 名字`。如果 apt 找不到，先运行 `sudo apt update`。 |
| 输入密码时没有显示 | Linux 里这是正常的，打完按回车。 |
| 打开后是 `project8` 标签，不是 Linux | 没有装 WSL，见[需要准备什么](#需要准备什么)。 |
| `nothing to take back there` | 那一步已经撤销过，或只改了文件内容。 |
| `changes` 里少了某个改动 | 它是在 PowerShell、Command Prompt 或 Linux 内部（`/mnt` 以外）做的，或在超过 2000 个文件的文件夹深处。 |
| `needs administrator rights` | 见第 13 节。 |
| 打字没有反应 | 有程序或 `revert` 还在等，按 Ctrl+C。 |
| 快捷方式打不开 | 再运行一次 `files\install.ps1`，见[安装和打开](#安装和打开)。 |
| 更新后没有变化 | 把 project8 完全关掉，再打开。 |

## 限制

- 真正的终端里，程序不支持鼠标（例如在 `htop`、`vim` 里点击）；Linux 固定用 bash。
- 改变窗口大小后，`top` 这类程序的画面可能要等下一次刷新才正常。
- 在 project8 终端里，不能给运行中的程序输入文字；`cp`、`mv`、`grep` 不能中途停止；复制很大的文件夹时窗口会卡住。
- 在 Windows 上停止命令是强制结束，Python 的 `finally` 不会执行。
- project8 用管理员身份运行时，普通程序的文件拖不进来，这是 Windows 的规定。
- 标签里的程序其实还是独立的窗口，只是一直放在正确的位置。所以移动 project8 时它会慢一点跟上；以管理员身份运行的程序不能放进标签。
- 只能拖进真正的文件。网页上的图片、打开的 zip 里面的文件，要先保存或解压。
- 文件一旦拖出 project8 的窗口，就不能再拖回来放进文件夹，要放手重新拖。
- 拖出文件时，窗口会等你放手；正在跑的命令会继续。
- project8 终端的 `zip` 不能制作带密码的 zip，也解不开 AES 加密的。
- 脚本删掉的文件，只有在 C 盘才能找回；只读的、只在云端的、以及 `.git`、`node_modules`、`venv` 里面的找不回。
- 脚本删掉的文件，在关掉 project8 之前仍会占用空间，这样 `revert` 才能找回来。

## 给开发者

代码在 `source` 文件夹里，下面的命令也在那个文件夹里运行。想一次看完全部代码，打开 `project8-source.md`。

| 文件 | 内容 |
|---|---|
| `GUI-interface.py` | 入口；窗口布局、文件列表、结果标签 |
| `gui_chrome.py` | 工具栏、侧边栏、复制粘贴 |
| `address_bar.py` | 地址栏和搜索框 |
| `shell_icons.py` | 向 Windows 要文件图标和类型名称 |
| `changes.py` | 记录每条命令对文件做了什么，并负责撤销 |
| `revert.py` | `changes`、`revert` 命令和它们的标签 |
| `recycle_bin.py` | 回收站：日期文件夹、标签页、还原 |
| `admin.py` | 以管理员身份重新打开 |
| `one_window.py` | 已经开着时跳到那个窗口，不再开第二个 |
| `terminal_tabs.py` | 终端标签，以及切换 |
| `real_terminal.py` | 真正的终端标签：显示画面、发送按键 |
| `console.py` | 在真正的 Windows 控制台（ConPTY）里启动 shell |
| `screen.py` | 根据程序的输出算出画面：光标、颜色、滚动 |
| `linux_start.sh` | Linux 标签的启动脚本：报告文件夹和命令、安全的 `rm`、`revert` |
| `cli_interface.py` | 一个 project8 终端、下方的标签、运行命令 |
| `unix_commands.py` | `cp`、`mv`、`grep`、`zip` 等 Linux 风格的命令 |
| `zip_tool.py` | 打包和解压，单独在后台运行 |
| `running.py` | 一个正在运行的外部命令：读取输出、停止 |
| `ports.py` | 检查命令有没有打开端口（是不是服务器） |
| `wsl_bridge.py` | 判断命令该在 Windows 还是 WSL 运行 |
| `app_tab.py` `app_windows.py` | 放其他程序窗口的标签 / 查找和移动这些窗口 |
| `web_tab.py` `web_page.py` | 网页标签的界面 / 调用 WebView2 |
| `WebView2Loader.dll` | 微软官方的 WebView2 启动文件，来自他们的 NuGet 包，附有许可证 |
| `file_clipboard.py` `file_drag.py` | Windows 剪贴板上的文件 / 和其他程序互相拖文件 |
| `move_drag.py` | 把文件拖到文件夹上 |
| `completion.py` | 按 Tab 时补全命令 |
| `com.py` | 调用 Windows 的 COM 对象，网页和拖放都用它 |
| `build` | 生成 `project8.exe`：`launcher.c` 是程序本身，`build.py` 把全部东西放在一起，`one_file.py` 生成 `project8-source.md` |
| `tests` | 自动测试 |
| `theme.py` | 颜色、字体、图标、圆角控件 |
| `install.ps1` `project8.ico` | 安装快捷方式 / 图标 |

侧边栏固定的文件夹记在 `%LOCALAPPDATA%\project8\pins.json`。

### 直接运行源代码

需要 [Python](https://www.python.org/downloads/) 3.12 或更新（测试用的是 3.13，安装时勾选 **Add python.exe to PATH**），还有画图标用的 Pillow。

```powershell
pip install pillow
python GUI-interface.py
```

### 生成 project8.exe

```powershell
python build/build.py
```

大约 15 秒，会生成 `project8-app` 文件夹、可以给别人的 `source\dist\project8-app.zip`，还有 `project8-source.md`。需要 `gcc`，例如 [MSYS2](https://www.msys2.org) 里的。exe 是一个很小的 C 程序，用旁边自带的 Python 来运行。**改了代码要重新生成**，因为 exe 用的是 `files` 里的那一份。生成前先关掉 project8。

### 测试

改了代码之后，在项目文件夹里运行，大约两分钟：

```powershell
python -m unittest discover tests
```

最后显示 `OK` 就是全部正常。它会打开一个 project8 窗口自己操作，它也会移动鼠标，这时不要用鼠标、键盘和剪贴板。只跑一部分可以加 `-p`，例如 `python -m unittest discover tests -p test_linux.py`。

测试只用自己的临时文件夹，不会碰你的文件。内容包括终端、回收站、`changes` 和 `revert`、剪贴板、拖放、网页标签、标签里的程序。

### 想调整的话


- 常用网站：`web_tab.py` 的 `SITES`
- 多久移到自己的标签：`cli_interface.py` 的 `OWN_TAB_SECONDS`
- 提示符里路径多长才缩短：`cli_interface.py` 的 `MAX_PROMPT`
- 颜色、文件列表的高度（`TOP_SHARE`）：`theme.py` 开头

### 想法的由来

最初的想法是让文件列表不只同步路径，还能理解命令的意思：`ls *.pdf` 把匹配的文件标出来，
选中的文件在命令行里就是 `$sel`，`rm` 之前先把要删的标红，`find` / `grep -r` 的结果变成可以点的列表。
这四个现在都有了。

类似的工具：KDE Dolphin（F4 开终端）、Total Commander、yazi、ranger、Midnight Commander。
