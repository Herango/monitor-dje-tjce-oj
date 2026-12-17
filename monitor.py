import io
import os
import re
import ssl
from datetime import datetime, timedelta
import requests
from requests.adapters import HTTPAdapter
import urllib3
from pypdf import PdfReader

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

class SSLAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)

def criar_sessao():
    session = requests.Session()
    session.mount("https://", SSLAdapter())
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9",
    })
    return session

def enviar_telegram(mensagem: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem},
        timeout=30,
    )

def main():
    session = criar_sessao()
    resp = session.get("https://esaj.tjce.jus.br/cdje/index.do", timeout=30, verify=False)
    html = resp.text

    # Procura todas as opções de caderno (<option value="...">...</option>)
    opcoes = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', html, flags=re.S | re.I)
    opcoes_limpas = [f"{v} = {' '.join(t.split())}" for v, t in opcoes if v.strip()]

    # Procura links/endpoints que mencionem "download" ou "caderno"
    endpoints = sorted(set(re.findall(r'[\w/]*?(?:download|Caderno|caderno)[\w.?=&-]*', html)))

    msg = "Diagnóstico da página do DJe/TJCE:\n\n"
    msg += f"Status: {resp.status_code}\n\n"
    msg += "Opções encontradas no menu:\n"
    msg += "\n".join(opcoes_limpas[:15]) if opcoes_limpas else "(nenhuma option encontrada)"
    msg += "\n\nLinks/endpoints encontrados:\n"
    msg += "\n".join(endpoints[:20]) if endpoints else "(nenhum endpoint encontrado)"

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
