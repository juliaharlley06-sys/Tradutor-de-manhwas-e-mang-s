"""Os programas que o app liga escondidos: o tradutor (pipeline/ia_local.py) e o Suwayomi (pipeline/suwayomi.py)."""

import ctypes
import logging
import socket
import subprocess
from ctypes import wintypes

_log = logging.getLogger(__name__)


class _Basico(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _Estendido(ctypes.Structure):
    _fields_ = [
        ("Basico", _Basico), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def prender_ao_app(processo: subprocess.Popen) -> int | None:
    """Windows: o programa fecha junto com o app, mesmo se o app cair (senão ele ficaria escondido, segurando a memória).
    Devolve o "job", que precisa ficar vivo até `soltar`."""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = k.CreateJobObjectW(None, None)
        limites = _Estendido()
        limites.Basico.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(job, 9, ctypes.byref(limites), ctypes.sizeof(limites))
        k.AssignProcessToJobObject(job, wintypes.HANDLE(int(processo._handle)))
        return job
    except Exception:  # noqa: BLE001 — é só uma garantia a mais: quem ligou o programa também o fecha
        _log.exception("Não consegui prender um programa ao app")
        return None


def soltar(job: int | None) -> None:
    if job:
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(job))


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
