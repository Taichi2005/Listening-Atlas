"""Passive, local Windows spotify: association detection; never execute a handler.

This is a point-in-time hint, not a signature check or a guarantee that the
browser will allow external protocols. Never serialize registry or path data.
"""

import ntpath
import os
import re
import stat
import sys

_SCHEME = "spotify"
_FAMILY = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0"
_AUMID = _FAMILY + "!Spotify"
_CHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\spotify\UserChoice"
_MISSING = object()
_CLASSIC = {"spotify", "spotify.url", "spotifyurl", "spotify.protocol", "spotify.protocolhandler",
            "spotify.exe", r"applications\spotify.exe"}
_APPX = re.compile(r"AppX[a-z0-9]{8,64}", re.I | re.ASCII)
# Only a Spotify.exe invocation taking the URI itself, optionally with the
# official client's URI switch. No shell, environment expansion or execution.
_CMD = re.compile(
    r'(?:"([^"\r\n]+)"|([^"\s]+))[ \t]+'
    r'(?:(?:--uri|/uri|-uri)(?:[ \t]+|=))?(?:"%1"|%1)',
    re.I | re.ASCII,
)


def _result(status):
    return {"registered": {"registered": True, "unregistered": False, "unknown": None}[status],
            "status": status}


def _value(reg, root, key, name=None):
    try:
        with reg.OpenKey(root, key, 0, reg.KEY_READ) as opened:
            item, kind = reg.QueryValueEx(opened, name)
    except FileNotFoundError:
        return _MISSING
    if kind not in (reg.REG_SZ, reg.REG_EXPAND_SZ) or not isinstance(item, str):
        raise ValueError("unexpected registry type")
    return item


def _key(reg, root, key):
    try:
        with reg.OpenKey(root, key, 0, reg.KEY_READ):
            return True
    except FileNotFoundError:
        return False


def _expected_exe(command, env):
    if not isinstance(command, str) or len(command) > 32768:
        return None
    match = _CMD.fullmatch(command.strip(" \t"))
    if not match:
        return None
    path = match[1] or match[2]
    for key in ("APPDATA", "LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        root = env.get(key)
        if not root or '/' in root or not re.fullmatch(r"[a-zA-Z]:\\[^\x00-\x1f<>\"|?*:]+", root):
            continue  # Never touch UNC, devices, drive-relative or alternate streams.
        if any(part in (".", "..", "") or part.endswith((" ", ".")) for part in root[3:].split("\\")):
            continue
        expected = ntpath.join(root, "Spotify", "Spotify.exe")
        if path.casefold() in (expected.casefold(), ("%"+key+r"%\Spotify\Spotify.exe").casefold()):
            return expected
    return None


def _local_program(path):
    # Only stat an exact, expected installation path on a fixed local drive;
    # do not follow junctions/symlinks/cloud placeholders into another location.
    import ctypes
    kernel = ctypes.WinDLL("kernel32.dll", winmode=0x800)
    drive = path[:3]
    if kernel.GetDriveTypeW(ctypes.c_wchar_p(drive)) != 3:  # DRIVE_FIXED
        return False
    current = drive
    for part in path[3:].split("\\"):
        current = ntpath.join(current, part)
        entry = os.lstat(current)
        if entry.st_file_attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE):
            return False
    return stat.S_ISREG(entry.st_mode)


def _association(code):
    # Ask the Windows shell which handler is effective for this *fixed* scheme.
    # No activation, COM handler invocation or process launch.
    import ctypes
    lib = ctypes.WinDLL("shlwapi.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    query = lib.AssocQueryStringW
    query.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_wchar_p,
                      ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
    query.restype = ctypes.c_long
    size = ctypes.c_uint32(32768)
    buf = ctypes.create_unicode_buffer(size.value)
    hr = query(0x1000, code, _SCHEME, None, buf, ctypes.byref(size)) & 0xffffffff
    if hr == 0 and buf.value:
        return buf.value
    if hr in (0, 0x80070483, 0x80070002, 0x80070490):  # no association/value
        return _MISSING
    raise OSError("association query unavailable")


def _package_present():
    # Query only the named publisher-bound package family for the active user.
    import ctypes
    kernel = ctypes.WinDLL("kernel32.dll", winmode=0x800)
    count = ctypes.c_uint32()
    length = ctypes.c_uint32()
    result = kernel.GetPackagesByPackageFamily(ctypes.c_wchar_p(_FAMILY), ctypes.byref(count),
                                               None, ctypes.byref(length), None)
    return result == 122 and count.value > 0 and length.value > 0


def _check(reg, association, package_present, local_program, env):
    classes = reg.HKEY_CLASSES_ROOT  # Windows' effective user + machine class view
    user = reg.HKEY_CURRENT_USER
    choice = _value(reg, user, _CHOICE, "ProgId")
    prog = association(20)  # ASSOCSTR_PROGID
    if prog is _MISSING:
        if choice is not _MISSING:
            return "unknown"  # stale, indeterminate or overridden; no guessing
        if not _key(reg, classes, _SCHEME):
            return "unregistered"
        prog = _SCHEME
    elif choice is not _MISSING and choice.casefold() != prog.casefold():
        return "unknown"

    if _APPX.fullmatch(prog):
        # Only trust Windows' effective packaged association, an exact official
        # app ID and a registered Spotify package; not a friendly display name.
        shell = prog + r"\shell"
        verb = _value(reg, classes, shell)
        if verb is not _MISSING and verb.casefold() not in ("", "open"):
            return "unknown"
        opened = shell + r"\open"
        command = opened + r"\command"
        delegate = _value(reg, classes, command, "DelegateExecute")
        if (_value(reg, classes, command) not in (_MISSING, "")
                or (delegate is not _MISSING and delegate.casefold() != "{4ed3a719-cea8-4bd9-910d-e252f997afc2}")
                or _value(reg, classes, opened, "ExplorerCommandHandler") is not _MISSING
                or any(_key(reg, classes, opened + s) for s in (r"\ddeexec", r"\DropTarget"))):
            return "unknown"
        app = _value(reg, classes, prog + r"\Application", "AppUserModelID")
        if app is _MISSING or delegate is _MISSING:
            effective = association(21)  # ASSOCSTR_APPID
            if effective is _MISSING or effective.casefold() != _AUMID.casefold():
                return "unknown"
        if app is not _MISSING and app.casefold() != _AUMID.casefold():
            return "unknown"
        return "registered" if package_present() else "unknown"

    if prog.casefold() not in _CLASSIC or _value(reg, classes, _SCHEME, "URL Protocol") != "":
        return "unknown"
    shell = prog + r"\shell"
    verb = _value(reg, classes, shell)
    if verb is not _MISSING and verb.casefold() not in ("", "open"):
        return "unknown"
    open_key = shell + r"\open"
    command_key = open_key + r"\command"
    if (any(_key(reg, classes, open_key + suffix) for suffix in (r"\ddeexec", r"\DropTarget"))
            or _value(reg, classes, command_key, "DelegateExecute") is not _MISSING
            or _value(reg, classes, open_key, "ExplorerCommandHandler") is not _MISSING):
        return "unknown"
    registry_path = _expected_exe(_value(reg, classes, command_key), env)
    if not registry_path:
        return "unknown"
    effective_path = _expected_exe(association(1), env)  # ASSOCSTR_COMMAND
    if effective_path != registry_path or not local_program(registry_path):
        return "unknown"
    return "registered"


def detect():
    """Return only registered (True), unregistered (False), or unknown (None)."""
    if sys.platform != "win32":
        return _result("unknown")
    try:
        import winreg
        status = _check(winreg, _association, _package_present, _local_program, os.environ)
    except (OSError, ValueError, ImportError, AttributeError, OverflowError):
        status = "unknown"
    return _result(status)
