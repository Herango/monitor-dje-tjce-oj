import io
import os
import re
from datetime import datetime
import requests
from pypdf import PdfReader

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

def enviar_telegram(mensagem: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem, "parse_mode": "Markdown"},
        timeout=30,
    )

def baixar_pdf_dje(data_str: str) -> bytes | None:
    """
    Baixa o Caderno Administrativo do DJe/TJCE.
    cdCaderno=1 -> Administrativo (confira no portal esaj.tjce.jus.br se mudou).
    data_str no formato DD/MM/AAAA
    """
    url = (
        "https://esaj.tjce.jus.br/cdje/downloadCaderno.do"
        f"?dtDiario={data_str}&cdCaderno=1"
    )
    resp = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    if resp.status_code == 200 and resp.headers.get("Content-Type", "").startswith("application/pdf"):
        return resp.content
    return None

def analisar_texto(texto: str):
    # Quebra o texto em blocos/parágrafos próximos (por "PORTARIA")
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
    pdf_bytes = baixar_pdf_dje(hoje)

    if not pdf_bytes:
        # Fim de semana, feriado ou edição ainda não publicada
        return

    reader = PdfReader(io.BytesIO(pdf_bytes))
    texto_completo = "\n".join(page.extract_text() or "" for page in reader.pages)

    exoneracoes, aposentadorias = analisar_texto(texto_completo)

    msg = f"*DJe/TJCE — {hoje}*\n\n"
    msg += f"• *Exonerações de OJ:* {len(exoneracoes)}\n"
    msg += f"• *Aposentadorias de OJ:* {len(aposentadorias)}\n"

    if exoneracoes:
        msg += "\n*Detalhes (Exonerações):*\n" + "\n\n".join(f"- {t}..." for t in exoneracoes[:5])
    if aposentadorias:
        msg += "\n\n*Detalhes (Aposentadorias):*\n" + "\n\n".join(f"- {t}..." for t in aposentadorias[:5])

    enviar_telegram(msg)

if __name__ == "__main__":
    main()
