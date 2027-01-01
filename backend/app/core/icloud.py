"""O que o Windows sabe dos arquivos do iCloud Drive: a mesma marca que o Explorador mostra ao lado do nome de cada um."""

import ctypes
from ctypes import wintypes
from functools import cache
from pathlib import Path

LER_ATRIBUTOS = 0x80
DIVIDIR_COM_TODOS = 0x7  # o iCloud pode mexer no arquivo enquanto isso
SO_SE_JA_EXISTE = 3
SEM_BAIXAR_NADA = 0x02200000  # olha a marca, não o conteúdo (e serve também para pastas)
NAO_ABRIU = ctypes.c_void_p(-1).value


@cache
def _windows() -> tuple[ctypes.WinDLL, ctypes.WinDLL]:
    sistema, nuvem = ctypes.WinDLL("kernel32"), ctypes.WinDLL("cldapi")
    sistema.CreateFileW.restype = wintypes.HANDLE
    sistema.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    sistema.CloseHandle.argtypes = [wintypes.HANDLE]
    nuvem.CfGetPlaceholderInfo.restype = ctypes.c_long
    nuvem.CfGetPlaceholderInfo.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    return sistema, nuvem


def subiu(caminho: Path) -> bool:
    """O iCloud já mandou este arquivo? Enquanto não manda, ele só existe neste computador."""
    sistema, nuvem = _windows()
    aberto = sistema.CreateFileW(str(caminho), LER_ATRIBUTOS, DIVIDIR_COM_TODOS, None, SO_SE_JA_EXISTE, SEM_BAIXAR_NADA, None)
    if aberto == NAO_ABRIU:
        return False
    try:
        # CF_PLACEHOLDER_BASIC_INFO: dois números (fica sempre no computador?, está em dia?) e o código do arquivo lá.
        marca = (ctypes.c_int * 2048)()
        falhou = nuvem.CfGetPlaceholderInfo(aberto, 0, marca, ctypes.sizeof(marca), ctypes.byref(wintypes.DWORD()))
        return not falhou and marca[1] == 1
    finally:
        sistema.CloseHandle(aberto)
