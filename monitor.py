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
    url = "https://djea-con.tjce.jus.br/"
    try:
        resp = session.get(url, timeout=60, verify=False)
    except Exception as e:
        enviar_telegram(f"Erro ao acessar {url}:\n{e}")
        return

    html = resp.text
    # Procura links de PDF, API, downloads ou scripts
    links = sorted(set(re.findall(r'href="([^"]*(?:pdf|download|edicao|diario)[^"]*)"', html, flags=re.I)))
    scripts = sorted(set(re.findall(r'<script[^>]*src="([^"]+)"', html, flags=re.I)))
    urls_api = sorted(set(re.findall(r'https?://[^\s"\'<>]+tjce\.jus\.br[^\s"\'<>]*', html, flags=re.I)))

    # Extrai o texto visível inicial (caso não seja um app JS vazio)
    texto_limpo = " ".join(re.sub(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", " ", html, flags=re.S | re.I).split())[:350]

    msg = f"Diagnóstico {url}\n"
    msg += f"Status: {resp.status_code} | Tamanho HTML: {len(html)} bytes\n\n"
    msg += f"Texto inicial:\n{texto_limpo or '(página vazia / carregada via JavaScript)'}\n\n"
    msg += "Links encontrados:\n" + ("\n".join(links[:10]) if links else "(nenhum)") + "\n\n"
    msg += "Scripts (.js):\n" + ("\n".join(scripts[:8]) if scripts else "(nenhum)") + "\n\n"
    msg += "URLs TJCE no código:\n" + ("\n".join(urls_api[:8]) if urls_api else "(nenhuma)")

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
