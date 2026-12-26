"""
PDV - Ponto de Venda
Módulo de atualização automática via GitHub Releases
"""

import os
import re
import sys
import json
import threading
import subprocess
import tempfile
import urllib.request
import urllib.error
import ssl
from config import APP_VERSION, GITHUB_USER, GITHUB_REPO

_LAST_UPDATE_ERROR = ""


def get_last_update_error() -> str:
    """Retorna a última falha de rede/SSL ao consultar atualização, ou '' se ok."""
    return _LAST_UPDATE_ERROR


def _urlopen_with_ssl_fallback(req: urllib.request.Request, timeout: int = 15):
    """Abre URL HTTPS tentando store padrão do Windows e fallback com certifi."""
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), ssl.SSLError) or "CERTIFICATE" in str(e).upper():
            try:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
                return urllib.request.urlopen(req, timeout=timeout, context=ctx)
            except Exception:
                pass
        raise


def _get_latest_release() -> dict | None:
    """Consulta a API do GitHub e, em caso de bloqueio/rate-limit, usa fallback via redirect web."""
    global _LAST_UPDATE_ERROR
    _LAST_UPDATE_ERROR = ""

    api_url = f"https://api.github.com/repos/{GITHUB_USER}/{GITHUB_REPO}/releases/latest"
    api_err = ""
    try:
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": "PDV-Updater",
                "Accept": "application/vnd.github+json",
            },
        )
        with _urlopen_with_ssl_fallback(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        api_err = str(e)

    # Fallback sem limite de API: https://github.com/<user>/<repo>/releases/latest redireciona para .../tag/vX.Y.Z
    web_url = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}/releases/latest"
    try:
        req_w = urllib.request.Request(web_url, headers={"User-Agent": "PDV-Updater"})
        with _urlopen_with_ssl_fallback(req_w, timeout=15) as resp:
            final_url = str(resp.geturl() or "")
        m = re.search(r"/releases/tag/v?([^/?#]+)", final_url)
        if m:
            tag_ver = m.group(1).strip()
            tag_full = f"v{tag_ver.lstrip('v')}"
            setup_name = f"PDV_Setup_v{tag_ver.lstrip('v')}.exe"
            dl_url = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}/releases/download/{tag_full}/{setup_name}"
            return {
                "tag_name": tag_full,
                "body": "",
                "assets": [
                    {"name": setup_name, "browser_download_url": dl_url},
                ],
            }
        _LAST_UPDATE_ERROR = api_err or "Resposta inesperada ao verificar release no GitHub."
    except Exception as e2:
        _LAST_UPDATE_ERROR = f"{api_err} | {e2}" if api_err else str(e2)
    return None


def _version_tuple(v: str):
    """Converte '1.2.3' em (1, 2, 3) para comparação."""
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    return tuple(nums) if nums else (0,)


def _is_onedir_install() -> bool:
    """Retorna True quando o app compilado roda no modo --onedir (sem descompressão a cada abertura)."""
    if not getattr(sys, "frozen", False):
        return False
    return os.path.isdir(os.path.join(os.path.dirname(sys.executable), "_internal"))


def check_for_update() -> dict | None:
    """
    Verifica se há uma versão mais nova disponível.
    Retorna dict com {'version', 'download_url'} ou None se não houver update.
    """
    release = _get_latest_release()
    if not release:
        return None

    latest_version = release.get("tag_name", "").lstrip("v")
    if not latest_version:
        return None

    try:
        if _version_tuple(latest_version) > _version_tuple(APP_VERSION):
            assets = release.get("assets", [])
            if _is_onedir_install():
                for asset in assets:
                    nm = asset["name"].lower()
                    if nm.startswith("pdv_setup") and nm.endswith(".exe"):
                        return {
                            "version": latest_version,
                            "download_url": asset["browser_download_url"],
                            "notes": release.get("body", ""),
                        }
            # Fallback / modo --onefile: procura PDV.exe ou instalador setup
            for asset in assets:
                if asset["name"].lower() == "pdv.exe":
                    return {
                        "version": latest_version,
                        "download_url": asset["browser_download_url"],
                        "notes": release.get("body", ""),
                    }
            for asset in assets:
                nm = asset["name"].lower()
                if nm.endswith(".exe") and nm.startswith("pdv_setup"):
                    return {
                        "version": latest_version,
                        "download_url": asset["browser_download_url"],
                        "notes": release.get("body", ""),
                    }
            for asset in assets:
                if asset["name"].lower().endswith(".exe"):
                    return {
                        "version": latest_version,
                        "download_url": asset["browser_download_url"],
                        "notes": release.get("body", ""),
                    }
    except Exception as e:
        global _LAST_UPDATE_ERROR
        _LAST_UPDATE_ERROR = str(e)

    return None


def _ps_quote(s: str) -> str:
    return "'" + str(s or "").replace("'", "''") + "'"


def download_and_install(download_url: str, on_progress=None):
    """
    Baixa a atualização (instalador silencioso para --onedir ou .exe único) e reinicia o app.
    Usa PowerShell UTF-8 BOM para preservar caminhos com acentos/espaços (ex.: Área de Trabalho).
    """
    try:
        tmp_dir = tempfile.mkdtemp(prefix="pdv_upd_")
        is_setup = "pdv_setup" in os.path.basename(download_url.split("?")[0]).lower()
        target_name = "PDV_Setup_update.exe" if is_setup else "PDV_new.exe"
        new_exe_path = os.path.join(tmp_dir, target_name)

        req = urllib.request.Request(download_url, headers={"User-Agent": "PDV-Updater"})
        with _urlopen_with_ssl_fallback(req, timeout=120) as resp:
            total_size = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            with open(new_exe_path, "wb") as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if on_progress and total_size > 0:
                        pct = min(int(downloaded * 100 / total_size), 100)
                        if pct != last_pct:
                            last_pct = pct
                            on_progress(pct)
        if on_progress:
            on_progress(100)

        current_exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
        app_dir = os.path.dirname(current_exe)
        cur_pid = os.getpid()
        ps1_path = os.path.join(tmp_dir, "update.ps1")
        log_path = os.path.join(tempfile.gettempdir(), "pdv_last_update.log")

        ps_setup_val = "1" if is_setup else "0"
        ps_script = f"""$ErrorActionPreference = 'SilentlyContinue'
$oldPid = {cur_pid}
$newPkg = {_ps_quote(new_exe_path)}
$curExe = {_ps_quote(current_exe)}
$appDir = {_ps_quote(app_dir)}
$tmpDir = {_ps_quote(tmp_dir)}
$logFile = {_ps_quote(log_path)}
$isSetup = ({ps_setup_val} -eq 1)

"[$(Get-Date -Format 's')] Inicio update oldPid=$oldPid appDir=$appDir isSetup=$isSetup" | Out-File -LiteralPath $logFile -Encoding utf8

for ($i = 0; $i -lt 16; $i++) {{
    if (-not (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 350
}}
Stop-Process -Id $oldPid -Force -ErrorAction SilentlyContinue
Get-Process -Name 'PDV' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 700

if ($isSetup) {{
    $innoLog = Join-Path $env:TEMP 'pdv_inno_update.log'
    $dirArg = '/DIR="' + $appDir + '"'
    $logArg = '/LOG="' + $innoLog + '"'
    $proc = Start-Process -FilePath $newPkg -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', '/MERGETASKS=!desktopicon,!startmenuicon', $logArg, $dirArg) -Wait -PassThru
    $rc = if ($proc) {{ $proc.ExitCode }} else {{ -1 }}
    "[$(Get-Date -Format 's')] VERYSILENT rc=$rc" | Out-File -LiteralPath $logFile -Append -Encoding utf8
    if ($rc -ne 0) {{
        Start-Sleep -Milliseconds 1200
        $proc = Start-Process -FilePath $newPkg -ArgumentList @('/SILENT', '/NORESTART', '/CLOSEAPPLICATIONS', $logArg, $dirArg) -Wait -PassThru
        $rc2 = if ($proc) {{ $proc.ExitCode }} else {{ -1 }}
        "[$(Get-Date -Format 's')] SILENT rc=$rc2" | Out-File -LiteralPath $logFile -Append -Encoding utf8
    }}
}} else {{
    for ($r = 0; $r -lt 12; $r++) {{
        try {{
            Copy-Item -LiteralPath $newPkg -Destination $curExe -Force -ErrorAction Stop
            break
        }} catch {{
            Start-Sleep -Milliseconds 600
        }}
    }}
}}

if (Test-Path -LiteralPath $curExe) {{
    "[$(Get-Date -Format 's')] Relancando $curExe" | Out-File -LiteralPath $logFile -Append -Encoding utf8
    Start-Process -FilePath $curExe -WorkingDirectory $appDir
}} else {{
    "[$(Get-Date -Format 's')] ERRO curExe nao encontrado: $curExe" | Out-File -LiteralPath $logFile -Append -Encoding utf8
}}

Start-Sleep -Seconds 2
Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
"""
        with open(ps1_path, "w", encoding="utf-8-sig") as f:
            f.write(ps_script)

        # IMPORTANTE: nunca usar DETACHED_PROCESS com powershell.exe no Windows 10/11,
        # pois PowerShell 5.1 encerra imediatamente com exit code 0 sem executar o script.
        CREATE_NO_WINDOW = 0x08000000
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                ps1_path,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
        os._exit(0)

    except Exception as e:
        raise RuntimeError(f"Falha no download: {e}")


def check_update_async(callback):
    """
    Verifica atualização em background (não trava a UI).
    Chama callback(update_info) se houver update, ou callback(None) se não houver.
    """
    def _run():
        update = check_for_update()
        callback(update)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
