import os
import re
import ssl
import time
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
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9",
        "Referer": "https://esaj.tjce.jus.br/cdje/index.do",
    })
    return session

def get_com_tentativas(session, url, **kwargs):
    ultimo_erro = None
    for tentativa in range(1, 4):
        try:
            return session.get(url, timeout=90, verify=False, **kwargs)
        except Exception as e:
            ultimo_erro = e
            print(f"Tentativa {tentativa} falhou: {e}")
            time.sleep(5)
    raise ultimo_erro

def enviar_telegram(mensagem: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem},
        timeout=30,
    )

def limpar_html(texto: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", texto).split())[:200]

def main():
    session = criar_sessao()
    try:
        r_idx = get_com_tentativas(session, "https://esaj.tjce.jus.br/cdje/index.do")
    except Exception as e:
        enviar_telegram(f"TJCE fora do ar ou bloqueando o IP do GitHub agora:\n{e}")
        return

    html = r_idx.text
    trechos = []
    for m in re.finditer(r"downloadCaderno\.do", html):
        ini = max(0, m.start() - 120)
        fim = min(len(html), m.end() + 260)
        trechos.append(" ".join(html[ini:fim].split()))

    r_dl = get_com_tentativas(
        session,
        "https://esaj.tjce.jus.br/cdje/downloadCaderno.do",
        params={"dtDiario": "16/12/2026", "cdCaderno": "1", "tpDownload": "D"},
        allow_redirects=False,
    )

    msg = "Diagnóstico do downloadCaderno.do:\n\n"
    msg += f"Status download (16/12/2026): {r_dl.status_code}\n"
    msg += f"Content-Type: {r_dl.headers.get('Content-Type')}\n"
    msg += f"Location (redirect): {r_dl.headers.get('Location')}\n"
    msg += f"Texto: {limpar_html(r_dl.text)}\n\n"
    msg += "Trechos no HTML do index.do:\n"
    msg += "\n---\n".join(trechos[:3]) if trechos else "(nenhum trecho encontrado)"

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
