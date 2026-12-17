import io
import os
import re
import ssl
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import requests
from requests.adapters import HTTPAdapter
import urllib3
from pypdf import PdfReader

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
FUSO_CE = ZoneInfo("America/Fortaleza")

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

def enviar_telegram(mensagem: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem},
        timeout=30,
    )

def eh_pdf(resp: requests.Response) -> bool:
    ctype = resp.headers.get("Content-Type", "").lower()
    return resp.status_code == 200 and ("pdf" in ctype or resp.content[:4] == b"%PDF")

def baixar_pdf_dje(session: requests.Session, data_str: str) -> bytes | None:
    base_url = "https://esaj.tjce.jus.br/cdje/downloadCaderno.do"
    params_base = {"dtDiario": data_str, "cdCaderno": "1"}

    tentativas = [
        ("GET", {**params_base, "tpDownload": "D"}),
        ("GET", params_base),
        ("POST", {**params_base, "tpDownload": "D"}),
        ("POST", params_base),
    ]

    for metodo, dados in tentativas:
        try:
            if metodo == "GET":
                resp = session.get(base_url, params=dados, timeout=60, verify=False)
            else:
                resp = session.post(base_url, data=dados, timeout=60, verify=False)
            if eh_pdf(resp):
                return resp.content
        except Exception:
            continue

    return None

def analisar_texto(texto: str):
    # Divide por portarias ou blocos de atos administrativos
    blocos = re.split(r"(?=PORTARIA\s+N[º°]|ATO\s+N[º°])", texto, flags=re.IGNORECASE)
    exoneracoes = []
    aposentadorias = []

    for bloco in blocos:
        b_lower = bloco.lower()
        tem_oj = "oficial de justiça" in b_lower or "oficiais de justiça" in b_lower
        if not tem_oj:
            continue

        trecho = " ".join(bloco.split())[:350]
        if "exoner" in b_lower:
            exoneracoes.append(trecho)
        if "aposent" in b_lower:
            aposentadorias.append(trecho)

    return exoneracoes, aposentadorias

def main():
    session = criar_sessao()
    # Abre a página inicial para garantir os cookies de sessão
    try:
        session.get("https://esaj.tjce.jus.br/cdje/index.do", timeout=30, verify=False)
    except Exception:
        pass

    agora = datetime.now(FUSO_CE)
    pdf_bytes = None
    data_encontrada = None

    # Tenta hoje e, se não houver edição (ex: ainda não fechou/feriado), tenta até 4 dias anteriores
    for dias_atras in range(0, 5):
        data_teste = (agora - timedelta(days=dias_atras)).strftime("%d/%m/%Y")
        conteudo = baixar_pdf_dje(session, data_teste)
        if conteudo:
            pdf_bytes = conteudo
            data_encontrada = data_teste
            break

    if not pdf_bytes:
        enviar_telegram(
            f"DJe/TJCE — Não consegui baixar o Caderno 1 (Administrativo) dos últimos 5 dias "
            f"a partir de {agora.strftime('%d/%m/%Y')}."
        )
        return

    reader = PdfReader(io.BytesIO(pdf_bytes))
    texto_completo = "\n".join(page.extract_text() or "" for page in reader.pages)

    exoneracoes, aposentadorias = analisar_texto(texto_completo)

    msg = f"DJe/TJCE — {data_encontrada}\n"
    msg += f"Caderno 1 (Administrativo) | {len(reader.pages)} páginas\n\n"
    msg += f"• Exonerações de OJ: {len(exoneracoes)}\n"
    msg += f"• Aposentadorias de OJ: {len(aposentadorias)}\n"

    if exoneracoes:
        msg += "\nDetalhes (Exonerações):\n" + "\n\n".join(f"- {t}..." for t in exoneracoes[:5])
    if aposentadorias:
        msg += "\nDetalhes (Aposentadorias):\n" + "\n\n".join(f"- {t}..." for t in aposentadorias[:5])

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
