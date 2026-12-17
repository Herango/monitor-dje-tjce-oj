import os
import re
import ssl
import requests
from requests.adapters import HTTPAdapter
import urllib3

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
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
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
    resp = session.get("https://djea-con.tjce.jus.br/", timeout=60, verify=False)
    html = resp.text

    forms = re.findall(r"<form([^>]*)>(.*?)</form>", html, flags=re.S | re.I)
    msg = f"Formulários encontrados: {len(forms)}\n\n"

    for i, (attrs, corpo) in enumerate(forms[:2], start=1):
        action = re.search(r'action="([^"]*)"', attrs, flags=re.I)
        method = re.search(r'method="([^"]*)"', attrs, flags=re.I)
        msg += f"--- Form {i} ---\n"
        msg += f"action: {action.group(1) if action else '(vazio)'}\n"
        msg += f"method: {method.group(1) if method else '(vazio)'}\n"

        inputs = re.findall(r'<(?:input|select)[^>]*name="([^"]+)"[^>]*>', corpo, flags=re.I)
        # remove duplicados mantendo ordem
        unicos = list(dict.fromkeys(inputs))
        msg += "campos:\n" + "\n".join(unicos[:25]) + "\n\n"

    # Pega também os links do menu superior (ex.: edições/diários completos)
    nav_links = sorted(set(re.findall(r'href="(/[^"]*)"', html, flags=re.I)))
    nav_filtrados = [l for l in nav_links if not l.startswith(("/assets", "/packs"))]
    msg += "Links internos:\n" + ("\n".join(nav_filtrados[:15]) if nav_filtrados else "(nenhum)")

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
