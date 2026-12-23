# Start of every Linux terminal in project8: the same bash as in WSL, plus
#   - a prompt that tells project8 the current folder, so the file list follows
#   - a word to project8 before each command, so  revert  can take it back
#   - rm for files on Windows drives goes to the Recycle Bin
#   - @ stands for the files selected in the file list
#   - changes, snapshots, compare, revert, trash, restore, web and app, which project8 itself runs
#   - a quick Tab for commands
. /etc/profile
for file in ~/.bash_profile ~/.bash_login ~/.profile; do
    if [ -f "$file" ]; then . "$file"; break; fi
done
unset file
PS1='\[\e]9;9;$(wslpath -w "$PWD" 2>/dev/null)\e\\\]'"$PS1"

# Ask project8 something and wait until it is done. The question is a file in a
# folder only we two know (P8_DIR); the code on the screen just says "look".
# $1 = seconds to wait (0: as long as it takes), the rest = the question
_p8_ask() {
    local wait=$1 id="$BASHPID-$RANDOM$RANDOM" tries=0
    shift
    printf '%s\0' "$@" 2>/dev/null > "$P8_DIR/$id.new" || return 1
    command mv "$P8_DIR/$id.new" "$P8_DIR/$id.ask" || return 1
    printf '\e]777;p8;%s\e\\' "$id" > /dev/tty
    until [ -e "$P8_DIR/$id.done" ]; do
        tries=$((tries + 1))
        if [ "$wait" = 0 ]; then
            sleep 0.1
        elif [ $tries -gt $((wait * 50)) ]; then
            return 1
        else
            sleep 0.02
        fi
    done
    P8_ANSWER=$(< "$P8_DIR/$id.done")
}

_p8_before() {
    local line
    case $PWD in /mnt/[a-z]|/mnt/[a-z]/*) ;; *) return ;; esac
    line=$(HISTTIMEFORMAT='' history 1)
    line=${line#"${line%%[![:space:]]*}"}        # "  12  ls -l" -> "ls -l"
    line=${line#* }
    line=${line#"${line%%[![:space:]]*}"}
    # These can't change a file, unless something is added to them
    case $line in
        *[\>\|\&\;\`\$]*) ;;
        ls|ls\ *|ll|cd|cd\ *|pwd|clear|history|exit|cat\ *|less\ *|head\ *|tail\ *|grep\ *|\
        changes|snapshots|compare*|revert*|trash*|restore*|web\ *|app\ *) return ;;
    esac
    _p8_ask 5 before "$PWD" "$line"
}

rm() {
    local arg path recursive='' force='' options=1 result=0
    local -a names=() bin=() flags=()
    for arg in "$@"; do
        if [ -n "$options" ] && [[ $arg == -?* ]]; then
            case $arg in
                --) options='' ;;
                --recursive) recursive=1 ;;
                --force) force=1 ;;
                --*|*[!-rRfv]*) command rm "$@"; return ;;     # -i, --help ...
                *)  [[ $arg == *[rR]* ]] && recursive=1
                    [[ $arg == *f* ]] && force=1 ;;
            esac
        else
            names+=("$arg")
        fi
    done
    [ -n "$recursive" ] && flags+=(-r)
    [ -n "$force" ] && flags+=(-f)
    if [ ${#names[@]} -eq 0 ]; then command rm "$@"; return; fi
    for arg in "${names[@]}"; do
        path=$(realpath -s -- "$arg" 2>/dev/null)
        if [[ $path == /mnt/[a-z]/?* ]] && [[ ! $arg =~ (^|/)\.\.?/*$ ]] &&
           { [ -L "$arg" ] || [ -f "$arg" ] || { [ -d "$arg" ] && [ -n "$recursive" ]; }; }; then
            bin+=("$path")
        else                                     # inside Linux, or an error rm should explain
            command rm "${flags[@]}" -- "$arg" || result=1
        fi
    done
    if [ ${#bin[@]} -gt 0 ]; then
        if ! _p8_ask 120 rm "${bin[@]}"; then
            echo "rm: project8 did not answer. Nothing was deleted for good." >&2
            result=1
        elif [ -n "$P8_ANSWER" ]; then
            printf '%s\n' "$P8_ANSWER" >&2
            result=1
        fi
    fi
    return $result
}

# project8 sends Ctrl+X @ before the Enter if there is an @ on the screen. This
# puts the selected files in its place, so you (and history) see the real command.
_p8_at() {
    if [[ $READLINE_LINE != *@* ]]; then return; fi
    if _p8_ask 5 at "$PWD" "$READLINE_LINE" && [ -n "$P8_ANSWER" ]; then
        READLINE_LINE=$P8_ANSWER
        READLINE_POINT=${#READLINE_LINE}
    fi
}

_p8_run() {
    _p8_ask 5 run "$@" || return
    if [ -n "$P8_ANSWER" ]; then printf '%s\n' "$P8_ANSWER"; fi
}
changes() { _p8_run changes; }
snapshots() { _p8_run snapshots; }

# Waits until files are chosen in the Revert tab, then asks. Ctrl+C ends it at
# any point: project8 notices that the prompt is back.
revert() {
    local answer
    _p8_ask 5 revert "$PWD" "$@" || return
    if [ -n "$P8_ANSWER" ]; then
        printf '%s\n' "$P8_ANSWER" >&2
        return 1
    fi
    echo "Waiting: select files in the Revert tab. Ctrl+C cancels."
    _p8_ask 0 chosen || return
    read -r -p "$P8_ANSWER " answer
    _p8_ask 600 answer "$answer" && printf '%s\n' "$P8_ANSWER"
}
[ -n "$P8_SNAPSHOT" ] && compare() { _p8_run compare "$@"; }
for name in trash restore web app compare; do
    # Unless Linux has one by that name. Programs of Windows (/mnt/...) don't
    # count: Git brings a restore of its own.
    case $(type -t "$name"):$(type -P "$name") in
        :|file:/mnt/*) eval "$name() { _p8_run $name \"\$@\"; }" ;;
    esac
done
unset name

if [ -n "$P8_DIR" ]; then
    export -n P8_DIR                             # programs don't need it
    PS0='$(_p8_before)'"$PS0"
    bind -x '"\C-x@": _p8_at'
else
    unset -f rm changes snapshots compare revert trash restore web app
fi

# Tab on a command. bash would look through all Windows folders each time, which
# can take many seconds, so the Linux commands come first and those of Windows
# (notepad.exe) only if there is none.
_p8_commands() {
    local word=$2 linux
    case $word in */*|\~*|\$*) return ;; esac      # a path: bash does that itself
    linux=$(printf %s "$PATH" | tr : '\n' | grep -v '^/mnt/' | paste -sd:)
    mapfile -t COMPREPLY < <(PATH=$linux; compgen -c -- "$word" | command -p grep -v '^_p8_')
    if [ ${#COMPREPLY[@]} -eq 0 ] && [ ${#word} -ge 3 ]; then
        mapfile -t COMPREPLY < <(compgen -c -- "$word")
    fi
}
complete -o default -I -F _p8_commands
complete -E -F _p8_commands
