"""Montagem e impressão do ticket.

No Windows, manda o texto direto para a impressora (modo RAW, comandos ESC/POS,
que as impressoras térmicas de cupom entendem). Se isso falhar, imprime pelo
Bloco de Notas na impressora padrão.
"""

import os
import sys
import tempfile
from datetime import datetime

ESC_INICIAR = b"\x1b@"
ESC_CENTRO = b"\x1ba\x01"
ESC_ESQUERDA = b"\x1ba\x00"
ESC_NEGRITO_ON = b"\x1bE\x01"
ESC_NEGRITO_OFF = b"\x1bE\x00"
ESC_DUPLO_ON = b"\x1d!\x11"
ESC_DUPLO_OFF = b"\x1d!\x00"
ESC_CORTE = b"\x1dV\x42\x00"


def moeda(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def quilos(peso: float) -> str:
    return f"{peso:.3f}".replace(".", ",") + " kg"


def linha(esq: str, dir: str, largura: int) -> str:
    espaco = max(1, largura - len(esq) - len(dir))
    return esq + " " * espaco + dir


def montar_ticket(cfg: dict, numero: int, peso_bruto: float, tara: float,
                  peso_liquido: float, total: float, quando: datetime = None):
    """Devolve (texto_simples, bytes_escpos)."""
    quando = quando or datetime.now()
    larg = int(cfg.get("largura_cupom", 32))
    sep = "-" * larg
    nome = cfg.get("nome_restaurante", "SELF-SERVICE")
    rodape = cfg.get("mensagem_rodape", "Obrigado e volte sempre!")

    corpo = [
        sep,
        linha("Ticket", f"No {numero:04d}", larg),
        linha("Data", quando.strftime("%d/%m/%Y %H:%M"), larg),
        sep,
    ]
    if tara > 0:
        corpo.append(linha("Peso bruto", quilos(peso_bruto), larg))
        corpo.append(linha("Prato (tara)", "-" + quilos(tara), larg))
    corpo.append(linha("Peso", quilos(peso_liquido), larg))
    corpo.append(linha("Preco do kg", moeda(float(cfg["preco_kg"])), larg))
    corpo.append(sep)
    total_txt = linha("TOTAL", moeda(total), larg)

    texto = "\n".join([nome.center(larg)] + corpo + [total_txt, sep, rodape.center(larg), ""])

    def enc(s):
        return s.encode("cp850", errors="replace")

    b = bytearray()
    b += ESC_INICIAR + ESC_CENTRO + ESC_NEGRITO_ON + enc(nome + "\n") + ESC_NEGRITO_OFF
    b += ESC_ESQUERDA + enc("\n".join(corpo) + "\n")
    b += ESC_CENTRO + ESC_NEGRITO_ON + ESC_DUPLO_ON + enc(moeda(total) + "\n")
    b += ESC_DUPLO_OFF + ESC_NEGRITO_OFF + enc(sep + "\n" + rodape + "\n")
    b += b"\n" * int(cfg.get("linhas_finais", 4))
    if cfg.get("cortar_papel", True):
        b += ESC_CORTE
    return texto, bytes(b)


def listar_impressoras():
    if sys.platform != "win32":
        return []
    try:
        import win32print

        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        return [p[2] for p in win32print.EnumPrinters(flags)]
    except Exception:
        return []


def imprimir(texto: str, dados_escpos: bytes, cfg: dict):
    """Imprime o ticket. Devolve uma mensagem curta dizendo o que aconteceu."""
    nome_impressora = (cfg.get("impressora") or "").strip()

    if sys.platform == "win32":
        if cfg.get("modo_escpos", True):
            try:
                import win32print

                alvo = nome_impressora or win32print.GetDefaultPrinter()
                h = win32print.OpenPrinter(alvo)
                try:
                    win32print.StartDocPrinter(h, 1, ("Ticket", None, "RAW"))
                    win32print.StartPagePrinter(h)
                    win32print.WritePrinter(h, dados_escpos)
                    win32print.EndPagePrinter(h)
                    win32print.EndDocPrinter(h)
                finally:
                    win32print.ClosePrinter(h)
                return f"Impresso em {alvo}"
            except Exception:
                pass  # tenta o jeito simples abaixo
        caminho = _salvar_temp(texto)
        os.startfile(caminho, "print")
        return "Enviado para a impressora padrão"

    # Fora do Windows (para testes): usa o lp se existir, senão só salva.
    caminho = _salvar_temp(texto)
    if os.system(f'lp "{caminho}" >/dev/null 2>&1') == 0:
        return "Enviado para a impressora"
    return f"Sem impressora; ticket salvo em {caminho}"


def _salvar_temp(texto: str) -> str:
    fd, caminho = tempfile.mkstemp(prefix="ticket_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)
    return caminho
