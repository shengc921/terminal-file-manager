/* project8.exe: loads the Python that comes with it (the folder "python") and
   runs app\GUI-interface.py in this same process. So Windows shows one program,
   project8.exe, and no Python has to be installed. build.py compiles it. */

#include <windows.h>
#include <stdlib.h>
#include <wchar.h>

#define ROOM 32768                     /* the longest path Windows allows */

static int fail(const wchar_t *what)
{
    wchar_t text[ROOM + 200];
    _snwprintf(text, ROOM + 200,
               L"%ls\n\nKeep project8.exe together with the folders \"app\" and \"python\".", what);
    text[ROOM + 199] = 0;
    MessageBoxW(NULL, text, L"project8", MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE before, PWSTR line, int show)
{
    static wchar_t program[ROOM], folder[ROOM], library[ROOM + 64], script[ROOM + 64];
    (void)self; (void)before; (void)line; (void)show;

    DWORD length = GetModuleFileNameW(NULL, program, ROOM);
    if (length == 0 || length >= ROOM)
        return fail(L"The path of project8.exe is too long.");
    wcscpy(folder, program);
    *wcsrchr(folder, L'\\') = 0;
    _snwprintf(library, ROOM + 64, L"%ls\\python\\%ls", folder, PYTHON_DLL);
    _snwprintf(script, ROOM + 64, L"%ls\\app\\GUI-interface.py", folder);

    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES)
        return fail(L"app\\GUI-interface.py is missing.");
    /* With its full path, so that no other Python on this computer is used */
    HMODULE python = LoadLibraryExW(library, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (python == NULL)
        return fail(L"The Python in the folder \"python\" could not be loaded.");
    int (*run)(int, wchar_t **) = (int (*)(int, wchar_t **))(void *)GetProcAddress(python, "Py_Main");
    if (run == NULL)
        return fail(L"The Python in the folder \"python\" is damaged.");

    /* project8.exe a b   ->   python GUI-interface.py a b */
    wchar_t **words = calloc(__argc + 2, sizeof *words);
    if (words == NULL)
        return fail(L"Out of memory.");
    words[0] = program;
    words[1] = script;
    for (int i = 1; i < __argc; i++)
        words[i + 1] = __wargv[i];
    return run(__argc + 1, words);
}
