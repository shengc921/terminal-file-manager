# Adds project8 to the Start menu and the desktop, with its own icon.
# Run it again if this folder or Python is moved:
#     powershell -ExecutionPolicy Bypass -File install.ps1

$python = (Get-Command pythonw.exe -ErrorAction Stop).Source
$places = [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop')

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
    $shortcut.TargetPath = $python
    $shortcut.Arguments = '"' + (Join-Path $PSScriptRoot 'GUI-interface.py') + '"'
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.IconLocation = Join-Path $PSScriptRoot 'project8.ico'
    $shortcut.Description = 'File manager and terminal in one window'
    $shortcut.Save()
    [AppName]::Set($file, 'project8')
    "Added $file"
}
