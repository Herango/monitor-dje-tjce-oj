import io
import os
import re
import ssl
from datetime import datetime
import requests
from requests.adapters import HTTPAdapter
import urllib3
from pypdf import PdfReader

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

class SSLAdapter(HTTPAdapter):
    """Permite conexão com servidores governamentais que usam TLS/ciphers antigos."""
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
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem, "parse_mode": "Markdown"},
        timeout=30,
    )

def baixar_pdf_dje(data_str: str) -> tuple[bytes | None, str]:
    session = criar_sessao()
    # 1) Acessa a página inicial do DJe para capturar cookies de sessão
    try:
        session.get("https://esaj.tjce.jus.br/cdje/index.do", timeout=30, verify=False)
    except Exception:
        pass

    # 2) Testa os códigos mais comuns do e-SAJ para o Caderno Administrativo
    cadernos_teste = ["1", "2", "3", "4", "11", "12"]
    ultimo_detalhe = ""

    for cd in cadernos_teste:
        url = (
            "https://esaj.tjce.jus.br/cdje/downloadCaderno.do"
            f"?dtDiario={data_str}&cdCaderno={cd}&tpDownload=D"
        )
        try:
            resp = session.get(
                url,
                timeout=60,
                verify=False,
                headers={"Referer": "https://esaj.tjce.jus.br/cdje/index.do"},
            )
            ctype = resp.headers.get("Content-Type", "")
            # Verifica tanto o Content-Type quanto os primeiros bytes do PDF (%PDF)
            if resp.status_code == 200 and (
                "pdf" in ctype.lower() or resp.content[:4] == b"%PDF"
            ):
                return resp.content, f"ok (caderno={cd})"

            trecho_html = " ".join(resp.text.split())[:160]
            ultimo_detalhe = f"cd={cd} | Status {resp.status_code} | {ctype} | {trecho_html}"
        except Exception as e:
            ultimo_detalhe = str(e)

    return None, ultimo_detalhe

def analisar_texto(texto: str):
    blocos = re.split(r"(?=PORTARIA\s+N[º°])", texto, flags=re.IGNORECASE)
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
    hoje = datetime.now().strftime("%d/%m/%Y")
    pdf_bytes, status = baixar_pdf_dje(hoje)

    if not pdf_bytes:
        print(f"Não foi possível baixar o PDF de {hoje}: {status}")
        enviar_telegram(
            f"*DJe/TJCE — {hoje}*\nNão encontrei o PDF hoje.\nDetalhe técnico: `{status}`"
        )
        return

    reader = PdfReader(io.BytesIO(pdf_bytes))
    texto_completo = "\n".join(page.extract_text() or "" for page in reader.pages)

    exoneracoes, aposentadorias = analisar_texto(texto_completo)

    msg = f"*DJe/TJCE — {hoje}*\n"
    msg += f"_Fonte: {status} | {len(reader.pages)} páginas_\n\n"
    msg += f"• *Exonerações de OJ:* {len(exoneracoes)}\n"
    msg += f"• *Aposentadorias de OJ:* {len(aposentadorias)}\n"

    if exoneracoes:
        msg += "\n*Detalhes (Exonerações):*\n" + "\n\n".join(f"- {t}..." for t in exoneracoes[:5])
    if aposentadorias:
        msg += "\n\n*Detalhes (Aposentadorias):*\n" + "\n\n".join(f"- {t}..." for t in aposentadorias[:5])

    enviar_telegram(msg)

if __name__ == "__main__":
    main()
