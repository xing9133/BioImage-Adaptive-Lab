"""Optional Windows Credential Manager storage. No plaintext fallback."""
import sys,hashlib,ctypes
from ctypes import wintypes
from ai_service import validate_config
from urllib.parse import urlsplit

MAX_KEY_BYTES=2560
def available():return sys.platform=="win32"
def target(config):
    c=validate_config(config)
    # Bind to exact service URL and credential alias, not model. No cross-endpoint reuse.
    raw="\n".join((c["provider"],c["base_url"],c["key_env"])).encode("utf-8")
    return "BioImage-Adaptive-Lab/API/"+hashlib.sha256(raw).hexdigest()

class CREDENTIAL(ctypes.Structure):
    _fields_=[("Flags",wintypes.DWORD),("Type",wintypes.DWORD),("TargetName",wintypes.LPWSTR),
        ("Comment",wintypes.LPWSTR),("LastWritten",wintypes.FILETIME),
        ("CredentialBlobSize",wintypes.DWORD),("CredentialBlob",ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist",wintypes.DWORD),("AttributeCount",wintypes.DWORD),("Attributes",ctypes.c_void_p),
        ("TargetAlias",wintypes.LPWSTR),("UserName",wintypes.LPWSTR)]
P=ctypes.POINTER(CREDENTIAL)
def api():
    if not available():raise RuntimeError("仅Windows支持系统凭据存储；无明文替代")
    d=ctypes.WinDLL("Advapi32.dll",use_last_error=True)
    d.CredWriteW.argtypes=[P,wintypes.DWORD];d.CredWriteW.restype=wintypes.BOOL
    d.CredReadW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(P)];d.CredReadW.restype=wintypes.BOOL
    d.CredDeleteW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD];d.CredDeleteW.restype=wintypes.BOOL
    d.CredFree.argtypes=[ctypes.c_void_p];d.CredFree.restype=None
    return d

def key_bytes(key):
    if not isinstance(key,str) or not 0<len(key)<=MAX_KEY_BYTES or any(not 33<=ord(ch)<=126 for ch in key):
        raise ValueError("密钥为空、含无效字符或超过系统凭据长度")
    return key.encode("ascii")

def remember(config,key):
    name=target(config);raw=key_bytes(key);d=api()
    blob=(ctypes.c_ubyte*len(raw)).from_buffer_copy(raw)
    c=CREDENTIAL();c.Type=1;c.TargetName=name;c.Comment="BioImage API key; user-approved endpoint";c.CredentialBlobSize=len(raw);c.CredentialBlob=blob;c.Persist=2;c.UserName="BioImage API"
    try:
        if not d.CredWriteW(ctypes.byref(c),0):raise ctypes.WinError(ctypes.get_last_error())
    finally:ctypes.memset(ctypes.addressof(blob),0,len(raw))

def retrieve(config):
    name=target(config);d=api();p=P()
    if not d.CredReadW(name,1,0,ctypes.byref(p)):
        err=ctypes.get_last_error()
        if err==1168:return None
        raise ctypes.WinError(err)
    try:
        c=p.contents
        if not 0<c.CredentialBlobSize<=MAX_KEY_BYTES:raise ValueError("系统凭据长度异常")
        key=ctypes.string_at(c.CredentialBlob,c.CredentialBlobSize).decode("ascii");key_bytes(key)
        return key
    finally:d.CredFree(p)

def forget(config):
    name=target(config);d=api()
    if d.CredDeleteW(name,1,0):return True
    err=ctypes.get_last_error()
    if err==1168:return False
    raise ctypes.WinError(err)
