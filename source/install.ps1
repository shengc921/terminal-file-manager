# Adds project8 to the Start menu and the desktop, with its own icon.
# Run it again if this folder is moved:
#     powershell -ExecutionPolicy Bypass -File install.ps1

# The exe is one folder up from project8-app\files, or beside the folder source.
# Without it, Python runs the code.
$program = '..\project8.exe', '..\project8-app\project8.exe' |
    ForEach-Object { Join-Path $PSScriptRoot $_ } | Where-Object { Test-Path $_ } |
    Select-Object -First 1 | Resolve-Path | ForEach-Object Path
$arguments = ''
$icon = $program
if (-not $program) {
    $program = (Get-Command pythonw.exe -ErrorAction Stop).Source
    $arguments = '"' + (Join-Path $PSScriptRoot 'GUI-interface.py') + '"'
    $icon = Join-Path $PSScriptRoot 'project8.ico'
}
$places = [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop')
# Pinned to the taskbar by you? Then that shortcut has to follow too
$taskbar = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
if (Test-Path (Join-Path $taskbar 'project8.lnk')) { $places += $taskbar }

# A shortcut also carries the name the program gives itself ("project8"), so
# Windows knows the window belongs to it. Only this Windows interface sets it.
Add-Type @'
using System;
using System.Runtime.InteropServices;

public static class AppName {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct Key { public Guid Format; public int Id; }

    [StructLayout(LayoutKind.Sequential)]
    struct Value { public short Type; short a, b, c; public IntPtr Text; IntPtr d; }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out Key key);
        void GetValue(ref Key key, out Value value);
        void SetValue(ref Key key, ref Value value);
        void Commit();
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHGetPropertyStoreFromParsingName(
        string path, IntPtr context, int flags, ref Guid id, out IPropertyStore store);

    public static void Set(string shortcut, string name) {
        Guid id = typeof(IPropertyStore).GUID;
        IPropertyStore store;
        SHGetPropertyStoreFromParsingName(shortcut, IntPtr.Zero, 2, ref id, out store);  // 2 = write
        Key key = new Key { Format = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Id = 5 };
        Value value = new Value { Type = 31, Text = Marshal.StringToCoTaskMemUni(name) };
        store.SetValue(ref key, ref value);
        store.Commit();
        Marshal.FreeCoTaskMem(value.Text);
        Marshal.ReleaseComObject(store);
    }
}
'@

foreach ($place in $places) {
    $file = Join-Path $place 'project8.lnk'
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
    $shortcut.TargetPath = $program
    $shortcut.Arguments = $arguments
    $shortcut.WorkingDirectory = Split-Path $program
    $shortcut.IconLocation = $icon
    $shortcut.Description = 'File manager and terminal in one window'
    $shortcut.Save()
    [AppName]::Set($file, 'project8')
    "Added $file"
}
