import os
import re
import subprocess
from html import unescape
from urllib.parse import urlencode
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
BASE_URL = "https://djea-con.tjce.jus.br"

def enviar_telegram(mensagem: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem},
        timeout=30,
    )

def limpar_html(html: str) -> str:
    texto = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    texto = re.sub(r"<[^>]+>", " ", texto)
    return " ".join(unescape(texto).split())

def testar_formato(rotulo: str, data_ini: str, data_fim: str) -> str:
    params = urlencode({
        "q[termo_materia]": "oficial de justiça",
        "q[mate_dat_data_disponibilizacao_gteq]": data_ini,
        "q[mate_dat_data_disponibilizacao_lteq]": data_fim,
        "q[sorts]": "mate_dat_data_disponibilizacao desc",
    })
    url = f"{BASE_URL}/materias?{params}"
    comando = [
        "curl", "-sS", "-k", "-L",
        "--max-time", "35",
        "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "-H", "Accept-Language: pt-BR,pt;q=0.9",
        "-e", f"{BASE_URL}/",
        url,
    ]
    res = subprocess.run(comando, capture_output=True, text=True)
    if res.returncode != 0:
        return f"[{rotulo}] ERRO curl: {res.stderr.strip()}"

    texto = limpar_html(res.stdout)
    qtd = len(re.findall(r"oficial de justi[çc]a", texto, flags=re.I))
    # Pega um trecho mais ao final da página, onde ficam os resultados
    pos = texto.lower().find("resultado")
    if pos == -1:
        pos = texto.lower().find("nenhum")
    trecho = texto[pos:pos + 250] if pos != -1 else texto[-250:]

    return (
        f"[{rotulo}] ({data_ini} a {data_fim})\n"
        f"Tamanho HTML: {len(res.stdout)} bytes\n"
        f"Menções a 'oficial de justiça': {qtd}\n"
        f"Trecho: {trecho}"
    )

def main():
    r1 = testar_formato("BR", "10/12/2026", "17/12/2026")
    r2 = testar_formato("ISO", "2026-12-10", "2026-12-17")
    enviar_telegram(f"Teste de busca DJEA:\n\n{r1}\n\n---\n\n{r2}"[:3800])

if __name__ == "__main__":
    main()
