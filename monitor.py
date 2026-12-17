import os
import re
import subprocess
from datetime import datetime, timedelta
from html import unescape
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
FUSO_CE = ZoneInfo("America/Fortaleza")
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

def baixar_via_curl(url: str) -> str:
    comando = [
        "curl", "-sS", "-k", "-L",
        "--max-time", "35",
        "--retry", "2",
        "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "-H", "Accept-Language: pt-BR,pt;q=0.9",
        "-e", f"{BASE_URL}/",
        url,
    ]
    res = subprocess.run(comando, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"curl saiu com código {res.returncode}")
    return res.stdout

def buscar_materias(data_ddmmyyyy: str) -> tuple[list[str], int]:
    params = urlencode({
        "q[termo_materia]": "Oficial de Justiça",
        "onde_pesquisar_termo": "materia",
        "tipo_pesquisa_termo": "sequencia_palavras",
        "q[mate_dat_data_disponibilizacao_gteq]": "",
        "q[sorts]": "desc",
        "q[mate_id_unidade_in]": "",
        "q[rl_lopu_tima_tlopu_local_publicacao_id_eq]": "",
        "q[rl_lopu_tima_ttima_tipo_materia_tima_dsc_nome_in][]": "",
        "q[scope_numero_ato]": "",
        "q[mate_dsc_numero_ano_ato_end]": "",
        "data_diario": data_ddmmyyyy,
    })
    url = f"{BASE_URL}/materias?{params}"
    html = baixar_via_curl(url)

    # Separa pelos blocos de resultado (cards/linhas de tabela)
    blocos = re.split(
        r'(?=<div[^>]+class="[^"]*(?:card|materia|resultado|item|panel)[^"]*"|<tr[^>]*>)',
        html,
        flags=re.I,
    )
    if len(blocos) <= 1:
        blocos = [html]

    resultados = []
    vistas = set()
    for bloco in blocos:
        texto = limpar_html(bloco)
        t_lower = texto.lower()
        if "oficial de justiça" in t_lower or "oficiais de justiça" in t_lower:
            # Ignora o cabeçalho/formulário da própria página
            if "onde pesquisar o termo" in t_lower:
                continue
            chave = texto[:120]
            if chave not in vistas:
                vistas.add(chave)
                resultados.append(texto)

    return resultados, len(html)

def classificar_materias(materias: list[str]):
    exoneracoes = []
    aposentadorias = []
    for texto in materias:
        t_lower = texto.lower()
        trecho = texto[:350]
        if "exoner" in t_lower:
            exoneracoes.append(trecho)
        if "aposent" in t_lower:
            aposentadorias.append(trecho)
    return exoneracoes, aposentadorias

def main():
    agora = datetime.now(FUSO_CE)
    hoje_str = agora.strftime("%d/%m/%Y")
    ontem_str = (agora - timedelta(days=1)).strftime("%d/%m/%Y")

    try:
        data_buscada = hoje_str
        materias, tamanho_html = buscar_materias(hoje_str)

        if not materias:
            data_buscada = ontem_str
            materias, tamanho_html = buscar_materias(ontem_str)
    except Exception as e:
        enviar_telegram(f"DJEA/TJCE — Erro ao consultar o portal:\n{e}")
        return

    exoneracoes, aposentadorias = classificar_materias(materias)

    msg = f"DJEA/TJCE — Diário de {data_buscada}\n"
    msg += f"(HTML lido: {tamanho_html} bytes)\n\n"
    msg += f"• Matérias citando OJ: {len(materias)}\n"
    msg += f"• Exonerações de OJ: {len(exoneracoes)}\n"
    msg += f"• Aposentadorias de OJ: {len(aposentadorias)}\n"

    if exoneracoes:
        msg += "\nDetalhes (Exonerações):\n" + "\n\n".join(f"- {t}..." for t in exoneracoes[:4])
    if aposentadorias:
        msg += "\n\nDetalhes (Aposentadorias):\n" + "\n\n".join(f"- {t}..." for t in aposentadorias[:4])

    if not materias:
        msg += "\nNenhuma matéria com 'Oficial de Justiça' encontrada nessa data."

    enviar_telegram(msg[:3800])

if __name__ == "__main__":
    main()
