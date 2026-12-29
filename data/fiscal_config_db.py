"""
PDV - Ponto de Venda
Configurações Fiscais NFC-e (Modelo 65) — SEFAZ-RJ / MEI (CRT = 4).

Separação de persistência:
- `data/fiscal_config.json`: parâmetros operacionais (IE, Razão Social, IBGE, série,
  próximo número, ambiente, CSC, padrões NCM/CFOP/CSOSN) — sincronizado na nuvem.
- `data/fiscal_cert_sync.json`: envelope criptografado com o certificado A1 (.pfx) e
  senha protegida para sincronização automática entre os PCs da loja (ignorado no Git).
- `data/fiscal_cert_local.json` + `data/fiscal_cert.pfx`: cópia/cache local protegido
  (Windows DPAPI quando disponível), materializado automaticamente após sincronizar.
"""

from __future__ import annotations

import base64
import copy
import datetime
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET

from config import get_data_dir

DATA_DIR = get_data_dir()
FISCAL_CFG_FILE = os.path.join(DATA_DIR, "fiscal_config.json")
CERT_LOCAL_FILE = os.path.join(DATA_DIR, "fiscal_cert_local.json")
CERT_SYNC_FILE = os.path.join(DATA_DIR, "fiscal_cert_sync.json")
CERT_DEFAULT_PFX = os.path.join(DATA_DIR, "fiscal_cert.pfx")
_SYNC_KEY_SEED = b"paes-carioca::nfce-a1-cloud-sync::v1"
_SYNC_KDF_SALT = b"pdv-nfce-rj-crt4-salt"

CRT_MEI = "4"
UF_RJ_CUF = "33"
DEFAULT_CMUN_RJ = "3304557"  # Rio de Janeiro (IBGE)

DEFAULT_FISCAL_CONFIG = {
    "ie": "",
    "razao_social": "",
    "crt": CRT_MEI,
    "codigo_municipio_ibge": DEFAULT_CMUN_RJ,
    "municipio_ibge_nome": "Rio de Janeiro",
    "ambiente": "homologacao",  # "homologacao" (tpAmb=2) | "producao" (tpAmb=1)
    "serie_nfce": 1,
    "proximo_numero_nfce": 1,
    "csc_id_homolog": "",
    "csc_homolog": "",
    "csc_id_prod": "",
    "csc_prod": "",
    "ncm_padrao": "19059090",   # Bolos, pães e confeitaria
    "cfop_padrao": "5102",      # Venda de mercadoria (MEI CRT=4)
    "csosn_padrao": "102",      # Tributada sem permissão de crédito (CRT=4)
    "cest_padrao": "",
    "origem_padrao": "0",       # 0 = Nacional
    "unidade_trib_padrao": "UN",
}

SEFAZ_RJ_ENDPOINTS = {
    "homologacao": {
        "tpAmb": "2",
        "NFeStatusServico4": "https://nfce-homologacao.svrs.rs.gov.br/ws/NfeStatusServico/NfeStatusServico4.asmx",
        "NFeAutorizacao4": "https://nfce-homologacao.svrs.rs.gov.br/ws/NfeAutorizacao/NFeAutorizacao4.asmx",
        "NFeRetAutorizacao4": "https://nfce-homologacao.svrs.rs.gov.br/ws/NfeRetAutorizacao/NFeRetAutorizacao4.asmx",
        "RecepcaoEvento4": "https://nfce-homologacao.svrs.rs.gov.br/ws/recepcaoevento/recepcaoevento4.asmx",
        "qrcode_url": "https://consultadfe.fazenda.rj.gov.br/consultaNFCe/QRCode",
        "consulta_url": "https://consultadfe.fazenda.rj.gov.br/consulta",
    },
    "producao": {
        "tpAmb": "1",
        "NFeStatusServico4": "https://nfce.svrs.rs.gov.br/ws/NfeStatusServico/NfeStatusServico4.asmx",
        "NFeAutorizacao4": "https://nfce.svrs.rs.gov.br/ws/NfeAutorizacao/NFeAutorizacao4.asmx",
        "NFeRetAutorizacao4": "https://nfce.svrs.rs.gov.br/ws/NfeRetAutorizacao/NFeRetAutorizacao4.asmx",
        "RecepcaoEvento4": "https://nfce.svrs.rs.gov.br/ws/recepcaoevento/recepcaoevento4.asmx",
        "qrcode_url": "https://consultadfe.fazenda.rj.gov.br/consultaNFCe/QRCode",
        "consulta_url": "https://consultadfe.fazenda.rj.gov.br/consulta",
    },
}


def _only_digits(val: str) -> str:
    return "".join(ch for ch in str(val or "") if ch.isdigit())


def _protect_secret(secret: str) -> tuple[str, str]:
    """Protege a senha do certificado A1 localmente via Windows DPAPI quando disponível."""
    raw = str(secret or "")
    if not raw:
        return "", "plain"
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class _DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

            raw_bytes = raw.encode("utf-8")
            in_buf = (ctypes.c_byte * len(raw_bytes))(*raw_bytes)
            blob_in = _DATA_BLOB(len(raw_bytes), in_buf)
            blob_out = _DATA_BLOB()
            if ctypes.windll.crypt32.CryptProtectData(
                ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
            ):
                try:
                    out_bytes = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                    return base64.b64encode(out_bytes).decode("ascii"), "dpapi"
                finally:
                    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        except Exception:
            pass
    obf = bytes((b ^ 0x5A) for b in raw.encode("utf-8"))
    return base64.b64encode(obf).decode("ascii"), "obf"


def _unprotect_secret(encoded: str, mode: str) -> str:
    enc = str(encoded or "").strip()
    if not enc:
        return ""
    try:
        raw_bytes = base64.b64decode(enc.encode("ascii"))
    except Exception:
        return ""
    if mode == "dpapi" and os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class _DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

            in_buf = (ctypes.c_byte * len(raw_bytes))(*raw_bytes)
            blob_in = _DATA_BLOB(len(raw_bytes), in_buf)
            blob_out = _DATA_BLOB()
            if ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
            ):
                try:
                    out_bytes = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                    return out_bytes.decode("utf-8")
                finally:
                    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        except Exception:
            return ""
    if mode == "obf":
        try:
            return bytes((b ^ 0x5A) for b in raw_bytes).decode("utf-8")
        except Exception:
            return ""
    return enc


def _derive_sync_keys() -> tuple[bytes, bytes]:
    dk = hashlib.pbkdf2_hmac("sha256", _SYNC_KEY_SEED, _SYNC_KDF_SALT, 20000, dklen=64)
    return dk[:32], dk[32:]


def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    pos = 0
    ctr = 0
    while pos < len(data):
        block = hashlib.sha256(enc_key + nonce + ctr.to_bytes(4, "big")).digest()
        take = min(32, len(data) - pos)
        for i in range(take):
            out[pos + i] = data[pos + i] ^ block[i]
        pos += take
        ctr += 1
    return bytes(out)


def _encrypt_cloud_bundle(bundle: dict) -> str:
    raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    enc_key, mac_key = _derive_sync_keys()
    nonce = os.urandom(16)
    ct = _xor_keystream(enc_key, nonce, raw)
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return "v1:" + base64.b64encode(nonce + tag + ct).decode("ascii")


def _decrypt_cloud_bundle(token: str) -> dict | None:
    tok = str(token or "").strip()
    if not tok.startswith("v1:"):
        return None
    try:
        blob = base64.b64decode(tok[3:].encode("ascii"))
    except Exception:
        return None
    if len(blob) <= 48:
        return None
    nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
    enc_key, mac_key = _derive_sync_keys()
    expected = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        return None
    try:
        plain = _xor_keystream(enc_key, nonce, ct)
        parsed = json.loads(plain.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def normalize_fiscal_config(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    out = copy.deepcopy(DEFAULT_FISCAL_CONFIG)

    out["ie"] = _only_digits(src.get("ie") or "")[:14]
    out["razao_social"] = " ".join(str(src.get("razao_social") or "").split())[:120]
    out["crt"] = CRT_MEI

    cmun = _only_digits(src.get("codigo_municipio_ibge") or out["codigo_municipio_ibge"])
    out["codigo_municipio_ibge"] = cmun[:7] if len(cmun) >= 7 else DEFAULT_CMUN_RJ
    mun_nome = " ".join(str(src.get("municipio_ibge_nome") or out["municipio_ibge_nome"]).split())
    out["municipio_ibge_nome"] = mun_nome or "Rio de Janeiro"

    amb = str(src.get("ambiente") or out["ambiente"]).strip().lower()
    out["ambiente"] = "producao" if amb in ("producao", "produção", "1", "prod") else "homologacao"

    try:
        serie = int(src.get("serie_nfce") or out["serie_nfce"])
    except Exception:
        serie = out["serie_nfce"]
    out["serie_nfce"] = max(1, min(999, serie))

    try:
        prox = int(src.get("proximo_numero_nfce") or out["proximo_numero_nfce"])
    except Exception:
        prox = out["proximo_numero_nfce"]
    out["proximo_numero_nfce"] = max(1, min(999999999, prox))

    for k in ("csc_id_homolog", "csc_id_prod"):
        digits = _only_digits(src.get(k) or "")
        out[k] = digits[:6]

    for k in ("csc_homolog", "csc_prod"):
        out[k] = "".join(str(src.get(k) or "").split())[:64]

    ncm = _only_digits(src.get("ncm_padrao") or out["ncm_padrao"])
    out["ncm_padrao"] = ncm[:8] if len(ncm) == 8 else DEFAULT_FISCAL_CONFIG["ncm_padrao"]

    cfop = _only_digits(src.get("cfop_padrao") or out["cfop_padrao"])
    out["cfop_padrao"] = cfop[:4] if len(cfop) == 4 else DEFAULT_FISCAL_CONFIG["cfop_padrao"]

    csosn = _only_digits(src.get("csosn_padrao") or out["csosn_padrao"])
    out["csosn_padrao"] = csosn if csosn in ("102", "300", "400", "900") else "102"

    cest = _only_digits(src.get("cest_padrao") or "")
    out["cest_padrao"] = cest[:7] if len(cest) == 7 else ""

    orig = _only_digits(src.get("origem_padrao") or "0")
    out["origem_padrao"] = orig[0] if orig else "0"

    unt = " ".join(str(src.get("unidade_trib_padrao") or "UN").upper().split())[:6]
    out["unidade_trib_padrao"] = unt or "UN"
    return out


def get_fiscal_config() -> dict:
    """Retorna as configurações fiscais NFC-e normalizadas."""
    cfg = copy.deepcopy(DEFAULT_FISCAL_CONFIG)
    if os.path.exists(FISCAL_CFG_FILE):
        try:
            with open(FISCAL_CFG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg = normalize_fiscal_config(loaded)
        except Exception:
            pass
    return cfg


def save_fiscal_config(data: dict) -> dict:
    """Persiste configurações fiscais em data/fiscal_config.json e marca sincronização."""
    os.makedirs(DATA_DIR, exist_ok=True)
    norm = normalize_fiscal_config(data)
    with open(FISCAL_CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(norm, f, ensure_ascii=False, indent=2)
    try:
        from data.cloud_sync import mark_collection_dirty
        mark_collection_dirty("fiscal_config")
    except Exception:
        pass
    return norm


def _read_local_cert_raw() -> dict:
    out = {
        "cert_path": "",
        "cert_password": "",
        "cert_subject": "",
        "cert_cnpj": "",
        "cert_valid_until": "",
        "updated_at": "",
        "sync_sha256": "",
        "sync_updated_at": "",
    }
    if not os.path.exists(CERT_LOCAL_FILE):
        return out
    try:
        with open(CERT_LOCAL_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return out
        out["cert_path"] = str(raw.get("cert_path") or "").strip()
        out["cert_password"] = _unprotect_secret(
            str(raw.get("cert_password_enc") or ""),
            str(raw.get("cert_password_mode") or "plain"),
        )
        out["cert_subject"] = str(raw.get("cert_subject") or "").strip()
        out["cert_cnpj"] = str(raw.get("cert_cnpj") or "").strip()
        out["cert_valid_until"] = str(raw.get("cert_valid_until") or "").strip()
        out["updated_at"] = str(raw.get("updated_at") or "").strip()
        out["sync_sha256"] = str(raw.get("sync_sha256") or "").strip()
        out["sync_updated_at"] = str(raw.get("sync_updated_at") or "").strip()
    except Exception:
        pass
    return out


def get_local_cert_config() -> dict:
    """Lê metadados locais do Certificado A1 (.pfx), materializando pacote sincronizado se necessário."""
    cur = _read_local_cert_raw()
    if os.path.exists(CERT_SYNC_FILE):
        try:
            with open(CERT_SYNC_FILE, "r", encoding="utf-8") as f:
                sync_meta = json.load(f)
        except Exception:
            sync_meta = None
        if isinstance(sync_meta, dict) and sync_meta.get("enc"):
            sync_ts = str(sync_meta.get("updated_at") or "")
            sync_sha = str(sync_meta.get("sha256") or "")
            cur_p = cur.get("cert_path") or ""
            needs_mat = (
                (not cur_p or not os.path.exists(cur_p))
                or (sync_sha and sync_sha != cur.get("sync_sha256"))
                or (sync_ts and sync_ts > cur.get("sync_updated_at", ""))
            )
            if needs_mat:
                materialize_synced_certificate()
                cur = _read_local_cert_raw()
    return cur


def save_local_cert_config(
    cert_path: str,
    cert_password: str,
    cert_subject: str = "",
    cert_cnpj: str = "",
    cert_valid_until: str = "",
    sync_sha256: str = "",
    sync_updated_at: str = "",
) -> dict:
    """Salva o caminho e a senha protegida localmente (Windows DPAPI) neste computador."""
    os.makedirs(DATA_DIR, exist_ok=True)
    enc, mode = _protect_secret(cert_password)
    payload = {
        "cert_path": str(cert_path or "").strip(),
        "cert_password_enc": enc,
        "cert_password_mode": mode,
        "cert_subject": str(cert_subject or "").strip(),
        "cert_cnpj": str(cert_cnpj or "").strip(),
        "cert_valid_until": str(cert_valid_until or "").strip(),
        "sync_sha256": str(sync_sha256 or "").strip(),
        "sync_updated_at": str(sync_updated_at or "").strip(),
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    with open(CERT_LOCAL_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return _read_local_cert_raw()


def materialize_synced_certificate(force: bool = False) -> dict:
    """Extrai o .pfx e senha do envelope criptografado sincronizado pela nuvem para uso local."""
    if not os.path.exists(CERT_SYNC_FILE):
        return {"ok": False, "updated": False}
    try:
        with open(CERT_SYNC_FILE, "r", encoding="utf-8") as f:
            sync_doc = json.load(f)
    except Exception:
        return {"ok": False, "updated": False}
    if not isinstance(sync_doc, dict) or not sync_doc.get("enc"):
        return {"ok": False, "updated": False}

    sync_ts = str(sync_doc.get("updated_at") or "")
    sync_sha = str(sync_doc.get("sha256") or "")
    cur = _read_local_cert_raw()
    cur_p = cur.get("cert_path") or ""
    if (
        not force
        and cur_p
        and os.path.exists(cur_p)
        and sync_sha
        and cur.get("sync_sha256") == sync_sha
        and cur.get("sync_updated_at") == sync_ts
    ):
        return {"ok": True, "updated": False, "cert_path": cur_p}

    bundle = _decrypt_cloud_bundle(str(sync_doc.get("enc") or ""))
    if not bundle or not bundle.get("pfx_b64"):
        return {"ok": False, "updated": False}
    try:
        pfx_bytes = base64.b64decode(str(bundle["pfx_b64"]).encode("ascii"))
    except Exception:
        return {"ok": False, "updated": False}

    real_sha = hashlib.sha256(pfx_bytes).hexdigest()
    expected_sha = str(bundle.get("sha256") or sync_sha or "")
    if expected_sha and real_sha != expected_sha:
        return {"ok": False, "updated": False}

    os.makedirs(DATA_DIR, exist_ok=True)
    tmp_pfx = CERT_DEFAULT_PFX + ".tmp"
    with open(tmp_pfx, "wb") as f:
        f.write(pfx_bytes)
    os.replace(tmp_pfx, CERT_DEFAULT_PFX)

    save_local_cert_config(
        cert_path=CERT_DEFAULT_PFX,
        cert_password=str(bundle.get("cert_password") or ""),
        cert_subject=str(bundle.get("cert_subject") or sync_doc.get("cert_subject") or ""),
        cert_cnpj=str(bundle.get("cert_cnpj") or sync_doc.get("cert_cnpj") or ""),
        cert_valid_until=str(bundle.get("cert_valid_until") or sync_doc.get("cert_valid_until") or ""),
        sync_sha256=real_sha,
        sync_updated_at=sync_ts or str(bundle.get("updated_at") or ""),
    )
    return {"ok": True, "updated": True, "cert_path": CERT_DEFAULT_PFX}


def _extract_cnpj_from_text(txt: str) -> str:
    m = re.search(r"(\d{14})", str(txt or ""))
    if not m:
        return ""
    d = m.group(1)
    return f"{d[0:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:14]}"


def _inspect_pfx_cryptography(pfx_path: str, password: str) -> dict | None:
    try:
        from cryptography.hazmat.primitives.serialization import pkcs12
        from cryptography import x509
    except Exception:
        return None

    with open(pfx_path, "rb") as f:
        pfx_bytes = f.read()
    pwd = password.encode("utf-8") if password else None
    key, cert, _chain = pkcs12.load_key_and_certificates(pfx_bytes, pwd)
    if cert is None or key is None:
        raise ValueError("Arquivo PFX não contém certificado/chave privada válidos.")

    subj = cert.subject.rfc4514_string()
    issuer = cert.issuer.rfc4514_string()
    not_after = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after
    if not_after.tzinfo is not None:
        now = datetime.datetime.now(datetime.timezone.utc)
    else:
        now = datetime.datetime.utcnow()
    days_left = (not_after - now).days

    cn_val = ""
    for attr in cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME):
        cn_val = str(attr.value)
        break
    cnpj = _extract_cnpj_from_text(cn_val) or _extract_cnpj_from_text(subj)

    return {
        "ok": True,
        "engine": "cryptography",
        "subject": cn_val or subj,
        "issuer": issuer,
        "cnpj": cnpj,
        "valid_until": not_after.strftime("%d/%m/%Y"),
        "days_remaining": int(days_left),
        "expired": days_left < 0,
        "expiring_soon": 0 <= days_left <= 30,
    }


def _inspect_pfx_windows(pfx_path: str, password: str) -> dict:
    """Inspeção nativa Windows (.NET X509Certificate2) quando cryptography não estiver instalado."""
    if os.name != "nt":
        raise RuntimeError("Biblioteca 'cryptography' não instalada para ler .pfx.")

    b64_path = base64.b64encode(os.path.abspath(pfx_path).encode("utf-8")).decode("ascii")
    b64_pwd = base64.b64encode(str(password or "").encode("utf-8")).decode("ascii")
    ps_script = (
        "$ErrorActionPreference='Stop';"
        f"$p=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_path}'));"
        f"$pw=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_pwd}'));"
        "$c=New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($p,$pw,[System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable);"
        "$o=@{subject=$c.Subject;issuer=$c.Issuer;notAfter=$c.NotAfter.ToString('yyyy-MM-ddTHH:mm:ss');hasPrivateKey=$c.HasPrivateKey};"
        "$o | ConvertTo-Json -Compress"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=12,
        creationflags=flags,
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        if "senha" in err.lower() or "password" in err.lower() or "incorrect" in err.lower():
            raise ValueError("Senha do certificado A1 incorreta.")
        raise ValueError(err or "Não foi possível abrir o arquivo .pfx.")

    info = json.loads((res.stdout or "{}").strip())
    if not info.get("hasPrivateKey"):
        raise ValueError("O arquivo informado não contém chave privada (certifique-se que é um e-CNPJ A1 .pfx).")

    subj = str(info.get("subject") or "")
    dt_na = datetime.datetime.fromisoformat(str(info.get("notAfter")))
    days_left = (dt_na - datetime.datetime.now()).days
    cn_match = re.search(r"CN=([^,]+)", subj)
    cn_val = cn_match.group(1).strip() if cn_match else subj
    cnpj = _extract_cnpj_from_text(cn_val) or _extract_cnpj_from_text(subj)

    return {
        "ok": True,
        "engine": "windows-x509",
        "subject": cn_val or subj,
        "issuer": str(info.get("issuer") or ""),
        "cnpj": cnpj,
        "valid_until": dt_na.strftime("%d/%m/%Y"),
        "days_remaining": int(days_left),
        "expired": days_left < 0,
        "expiring_soon": 0 <= days_left <= 30,
    }


def inspect_certificate(pfx_path: str, password: str) -> dict:
    """Lê e valida o arquivo .pfx com sua senha, retornando titular, CNPJ e validade."""
    p = str(pfx_path or "").strip()
    if not p or not os.path.exists(p):
        return {"ok": False, "error": "Arquivo do certificado (.pfx) não encontrado."}
    try:
        res = _inspect_pfx_cryptography(p, password)
        if res is not None:
            return res
        return _inspect_pfx_windows(p, password)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "mac" in low or "password" in low or "senha" in low or "pkcs12" in low or "invalid" in low:
            msg = "Não foi possível abrir o certificado. Verifique se a senha do .pfx está correta."
        return {"ok": False, "error": msg}


def install_certificate_pfx(
    source_path: str,
    password: str,
    copy_to_data_dir: bool = True,
    sync_cloud: bool = True,
) -> dict:
    """Valida o .pfx, grava cópia local protegida e gera envelope criptografado sincronizável."""
    src = os.path.abspath(str(source_path or "").strip())
    if not src or not os.path.exists(src):
        return {"ok": False, "error": "Selecione um arquivo .pfx ou .p12 válido."}
    info = inspect_certificate(src, password)
    if not info.get("ok"):
        return info

    with open(src, "rb") as f:
        pfx_bytes = f.read()
    sha256 = hashlib.sha256(pfx_bytes).hexdigest()
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    dest_path = src
    if copy_to_data_dir:
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.path.abspath(CERT_DEFAULT_PFX) != src:
            shutil.copy2(src, CERT_DEFAULT_PFX)
        dest_path = CERT_DEFAULT_PFX

    subj = str(info.get("subject") or "")
    cnpj = str(info.get("cnpj") or "")
    valid_until = str(info.get("valid_until") or "")

    sync_ts = ""
    sync_sha = ""
    if sync_cloud:
        os.makedirs(DATA_DIR, exist_ok=True)
        bundle = {
            "pfx_b64": base64.b64encode(pfx_bytes).decode("ascii"),
            "cert_password": str(password or ""),
            "cert_subject": subj,
            "cert_cnpj": cnpj,
            "cert_valid_until": valid_until,
            "sha256": sha256,
            "updated_at": now_iso,
        }
        sync_doc = {
            "version": 1,
            "enc": _encrypt_cloud_bundle(bundle),
            "cert_subject": subj,
            "cert_cnpj": cnpj,
            "cert_valid_until": valid_until,
            "sha256": sha256,
            "updated_at": now_iso,
        }
        with open(CERT_SYNC_FILE, "w", encoding="utf-8") as f:
            json.dump(sync_doc, f, ensure_ascii=False, indent=2)
        sync_sha = sha256
        sync_ts = now_iso
        try:
            from data.cloud_sync import mark_collection_dirty
            mark_collection_dirty("fiscal_cert")
        except Exception:
            pass

    save_local_cert_config(
        cert_path=dest_path,
        cert_password=password,
        cert_subject=subj,
        cert_cnpj=cnpj,
        cert_valid_until=valid_until,
        sync_sha256=sync_sha,
        sync_updated_at=sync_ts,
    )
    return {**info, "cert_path": dest_path, "synced": bool(sync_cloud)}


def _parse_status_servico_xml(xml_text: str) -> tuple[str, str]:
    try:
        root = ET.fromstring(xml_text)
        cstat = ""
        xmot = ""
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag == "cStat" and el.text and not cstat:
                cstat = el.text.strip()
            elif tag == "xMotivo" and el.text and not xmot:
                xmot = el.text.strip()
        return cstat, xmot
    except Exception:
        return "", ""


def _post_soap_with_pfx_windows(url: str, soap_xml: str, pfx_path: str, password: str) -> str:
    """Executa requisição SOAP mTLS nativa no Windows usando X509Certificate2."""
    b64_url = base64.b64encode(url.encode("utf-8")).decode("ascii")
    b64_xml = base64.b64encode(soap_xml.encode("utf-8")).decode("ascii")
    b64_path = base64.b64encode(os.path.abspath(pfx_path).encode("utf-8")).decode("ascii")
    b64_pwd = base64.b64encode(str(password or "").encode("utf-8")).decode("ascii")
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
        f"$u=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_url}'));"
        f"$xml=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_xml}'));"
        f"$p=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_path}'));"
        f"$pw=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64_pwd}'));"
        "$cert=New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($p,$pw);"
        "$req=[System.Net.HttpWebRequest]::Create($u);"
        "$req.Method='POST';"
        "$req.ContentType='application/soap+xml; charset=utf-8';"
        "$req.Timeout=15000;"
        "$req.ClientCertificates.Add($cert) | Out-Null;"
        "$bytes=[Text.Encoding]::UTF8.GetBytes($xml);"
        "$req.ContentLength=$bytes.Length;"
        "$s=$req.GetRequestStream();$s.Write($bytes,0,$bytes.Length);$s.Close();"
        "$resp=$req.GetResponse();"
        "$sr=New-Object System.IO.StreamReader($resp.GetResponseStream(),[Text.Encoding]::UTF8);"
        "$sr.ReadToEnd()"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=20,
        creationflags=flags,
    )
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or "Falha ao conectar na SEFAZ-RJ.").strip())
    return res.stdout or ""


def test_sefaz_rj_status(fiscal_cfg: dict | None = None, cert_path: str | None = None, cert_password: str | None = None) -> dict:
    """Testa o certificado A1 e consulta NFeStatusServico4 na SEFAZ-RJ (SVRS)."""
    cfg = normalize_fiscal_config(fiscal_cfg or get_fiscal_config())
    cert_local = get_local_cert_config()
    p_path = str(cert_path if cert_path is not None else cert_local.get("cert_path") or "").strip()
    p_pwd = str(cert_password if cert_password is not None else cert_local.get("cert_password") or "")

    if not p_path or not os.path.exists(p_path):
        return {
            "ok": False,
            "stage": "certificado",
            "message": "Certificado A1 (.pfx) ainda não selecionado. Assim que emitir seu e-CNPJ A1, selecione o arquivo .pfx aqui.",
        }

    cert_info = inspect_certificate(p_path, p_pwd)
    if not cert_info.get("ok"):
        return {
            "ok": False,
            "stage": "certificado",
            "message": cert_info.get("error") or "Falha ao ler o certificado A1.",
        }
    if cert_info.get("expired"):
        return {
            "ok": False,
            "stage": "certificado",
            "cert_info": cert_info,
            "message": f"Certificado vencido em {cert_info.get('valid_until')}.",
        }

    amb_key = cfg.get("ambiente") or "homologacao"
    ep = SEFAZ_RJ_ENDPOINTS.get(amb_key, SEFAZ_RJ_ENDPOINTS["homologacao"])
    tp_amb = ep["tpAmb"]
    soap_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap12:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
        'xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">'
        "<soap12:Body>"
        '<nfeDadosMsg xmlns="http://www.portalfiscal.inf.br/nfe/wsdl/NFeStatusServico4">'
        f'<consStatServ xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">'
        f"<tpAmb>{tp_amb}</tpAmb>"
        f"<cUF>{UF_RJ_CUF}</cUF>"
        "<xServ>STATUS</xServ>"
        "</consStatServ>"
        "</nfeDadosMsg>"
        "</soap12:Body>"
        "</soap12:Envelope>"
    )

    try:
        if os.name == "nt":
            resp_xml = _post_soap_with_pfx_windows(ep["NFeStatusServico4"], soap_xml, p_path, p_pwd)
        else:
            return {
                "ok": False,
                "stage": "rede",
                "cert_info": cert_info,
                "message": "Teste SOAP nativo requer Windows ou biblioteca cryptography/requests.",
            }
        cstat, xmot = _parse_status_servico_xml(resp_xml)
        amb_lbl = "Produção" if amb_key == "producao" else "Homologação (Testes)"
        ok_svc = cstat == "107"
        return {
            "ok": ok_svc,
            "stage": "sefaz",
            "cstat": cstat,
            "motivo": xmot,
            "ambiente": amb_lbl,
            "cert_info": cert_info,
            "message": (
                f"SEFAZ-RJ ({amb_lbl}): {cstat} - {xmot}"
                if cstat
                else "Conexão estabelecida, mas não foi possível interpretar o retorno da SEFAZ-RJ."
            ),
        }
    except Exception as exc:
        return {
            "ok": False,
            "stage": "rede",
            "cert_info": cert_info,
            "message": f"Certificado A1 válido (vence {cert_info.get('valid_until')}), mas a conexão com a SEFAZ-RJ falhou: {exc}",
        }


def get_fiscal_readiness_summary(empresa_cfg: dict | None = None, fiscal_cfg: dict | None = None, cert_cfg: dict | None = None) -> dict:
    """Resume o que já está configurado e o que falta para emitir NFC-e na SEFAZ-RJ."""
    from data.sistema_config_db import get_empresa_config

    emp = empresa_cfg if isinstance(empresa_cfg, dict) else get_empresa_config()
    fis = normalize_fiscal_config(fiscal_cfg if isinstance(fiscal_cfg, dict) else get_fiscal_config())
    crt = cert_cfg if isinstance(cert_cfg, dict) else get_local_cert_config()

    cnpj_d = _only_digits(emp.get("cnpj") or "")
    has_cnpj = len(cnpj_d) == 14 and cnpj_d != "00000000000000"
    has_ie = len(fis.get("ie") or "") >= 8
    has_end = bool(
        _only_digits(emp.get("cep") or "")
        and str(emp.get("logradouro") or "").strip()
        and str(emp.get("numero") or "").strip()
        and str(emp.get("bairro") or "").strip()
        and str(emp.get("cidade") or "").strip()
        and str(emp.get("uf") or "").strip()
    )
    cert_p = str(crt.get("cert_path") or "").strip()
    has_cert = bool(cert_p and os.path.exists(cert_p))

    amb = fis.get("ambiente") or "homologacao"
    if amb == "producao":
        has_csc = bool(fis.get("csc_id_prod") and fis.get("csc_prod"))
    else:
        has_csc = bool(fis.get("csc_id_homolog") and fis.get("csc_homolog"))

    missing: list[str] = []
    if not has_cnpj:
        missing.append("CNPJ real")
    if not has_ie:
        missing.append("Inscrição Estadual (IE)")
    if not has_end:
        missing.append("Endereço completo")
    if not has_cert:
        missing.append("Certificado A1 (.pfx)")
    if not has_csc:
        missing.append("Token CSC")

    if not missing:
        badge = "Produção pronta" if amb == "producao" else "Homologação pronta"
        kind = "ok"
    elif not has_ie and not has_cert:
        badge = "Aguardando IE e Certificado A1"
        kind = "warn"
    else:
        badge = "Falta: " + ", ".join(missing[:2]) + ("…" if len(missing) > 2 else "")
        kind = "warn"

    return {
        "has_cnpj": has_cnpj,
        "has_ie": has_ie,
        "has_end": has_end,
        "has_cert": has_cert,
        "has_csc": has_csc,
        "missing": missing,
        "ambiente": amb,
        "ready": len(missing) == 0,
        "badge_text": badge,
        "badge_kind": kind,
    }
