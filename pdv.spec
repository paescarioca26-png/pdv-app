# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# Coleta apenas os arquivos essenciais do CustomTkinter (temas e ícones)
ctk_datas = collect_data_files("customtkinter")
app_datas = ctk_datas + [
    ("icon.ico", "."),
    ("assets", "assets"),
]

# Exclui bibliotecas científicas/dev pesadas que não são usadas pelo PDV
# (evita extrair +25 MB de numpy/openblas/scipy e reduz o tempo de abertura do .exe)
EXCLUDES = [
    "numpy",
    "scipy",
    "pandas",
    "matplotlib",
    "torch",
    "sklearn",
    "scikit-learn",
    "sympy",
    "hmmlearn",
    "gymnasium",
    "stable_baselines3",
    "networkx",
    "joblib",
    "openpyxl",
    "pytest",
    "IPython",
    "unittest",
    "pydoc",
    "doctest",
    "lib2to3",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=app_datas,
    hiddenimports=(
        collect_submodules("customtkinter")
        + collect_submodules("pages")
        + collect_submodules("components")
        + collect_submodules("data")
        + ["fonts", "database", "updater", "PIL._tkinter_finder"]
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

# Remove centenas de arquivos de fuso/idiomas do Tcl/Tk não usados pela interface
# para reduzir drasticamente o número de arquivos extraídos na inicialização
def _keep_data_entry(entry) -> bool:
    dest = str(entry[0] or "").replace("/", "\\").lower()
    if "\\tzdata\\" in dest or dest.startswith("tzdata\\"):
        return False
    if "\\msgs\\" in dest:
        base = dest.rsplit("\\", 1)[-1]
        if base not in ("pt.msg", "pt_br.msg", "en.msg", "en_us.msg", "root.msg"):
            return False
    return True

a.datas = [d for d in a.datas if _keep_data_entry(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PDV",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,              # Evita descompressão UPX e varredura extra na abertura
    console=False,          # Sem janela de terminal
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="icon.ico",        # Ícone do aplicativo
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PDV",
)
