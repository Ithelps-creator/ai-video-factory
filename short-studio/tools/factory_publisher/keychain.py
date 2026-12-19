"""Store secrets in the login Keychain without placing values in subprocess arguments."""
import ctypes as c
import json

SERVICE = b"AI Video Factory Publisher"
ITEM_NOT_FOUND = -25300


def _api():
    sec = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    p, u, cp = c.c_void_p, c.c_uint32, c.c_char_p
    signatures = {
        "SecKeychainFindGenericPassword": [p, u, cp, u, cp, c.POINTER(u), c.POINTER(p), c.POINTER(p)],
        "SecKeychainAddGenericPassword": [p, u, cp, u, cp, u, cp, c.POINTER(p)],
        "SecKeychainItemModifyAttributesAndData": [p, p, u, cp],
        "SecKeychainItemFreeContent": [p, p],
    }
    for name, args in signatures.items():
        f = getattr(sec, name)
        f.argtypes, f.restype = args, c.c_int32
    cf.CFRelease.argtypes, cf.CFRelease.restype = [p], None
    return sec, cf


def _key(account):
    name = account.encode()
    return None, len(SERVICE), SERVICE, len(name), name


def get(account):
    sec, cf = _api()
    length, data, item = c.c_uint32(), c.c_void_p(), c.c_void_p()
    result = sec.SecKeychainFindGenericPassword(*_key(account), c.byref(length), c.byref(data), c.byref(item))
    if result:
        raise ValueError(f"{account.capitalize()} Keychain credential unavailable. Reconnect in Terminal.")
    try:
        return json.loads(c.string_at(data, length.value))
    finally:
        sec.SecKeychainItemFreeContent(None, data)
        if item:
            cf.CFRelease(item)


def put(account, value):
    sec, cf = _api()
    payload = json.dumps(value).encode()
    item = c.c_void_p()
    result = sec.SecKeychainFindGenericPassword(*_key(account), None, None, c.byref(item))
    if result == ITEM_NOT_FOUND:
        result = sec.SecKeychainAddGenericPassword(*_key(account), len(payload), payload, None)
    elif result == 0:
        try:
            result = sec.SecKeychainItemModifyAttributesAndData(item, None, len(payload), payload)
        finally:
            cf.CFRelease(item)
    if result:
        raise ValueError("Could not write the login Keychain. Unlock it and try again.")
