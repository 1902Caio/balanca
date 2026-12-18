"""Leitura de peso da balança Toledo Prix 3 Fit pela porta serial.

Protocolo Toledo (Prt1): o computador envia ENQ (0x05) e a balança responde
STX + 5 caracteres + ETX.
  - 5 dígitos  -> peso estável, em gramas (ex.: "01250" = 1,250 kg)
  - "IIIII"    -> peso instável (ainda balançando)
  - "NNNNN"    -> peso negativo
  - "SSSSS"    -> sobrecarga
"""

import random
import time

ENQ = b"\x05"
STX = 0x02
ETX = 0x03

ESTAVEL = "estavel"
INSTAVEL = "instavel"
NEGATIVO = "negativo"
SOBRECARGA = "sobrecarga"
SEM_RESPOSTA = "sem_resposta"

VELOCIDADES = [2400, 4800, 9600]


def interpretar_resposta(dados: bytes):
    """Recebe os bytes lidos da balança e devolve (situacao, peso_kg)."""
    if not dados:
        return SEM_RESPOSTA, 0.0
    inicio = dados.rfind(bytes([STX]))
    if inicio < 0:
        return SEM_RESPOSTA, 0.0
    fim = dados.find(bytes([ETX]), inicio)
    if fim < 0:
        return SEM_RESPOSTA, 0.0
    corpo = dados[inicio + 1:fim].decode("ascii", errors="ignore").strip()
    if not corpo:
        return SEM_RESPOSTA, 0.0
    letra = corpo[0].upper()
    if letra == "I":
        return INSTAVEL, 0.0
    if letra == "N":
        return NEGATIVO, 0.0
    if letra == "S":
        return SOBRECARGA, 0.0
    corpo = corpo.replace(",", ".")
    try:
        if "." in corpo:
            return ESTAVEL, round(float(corpo), 3)
        return ESTAVEL, round(int(corpo) / 1000.0, 3)
    except ValueError:
        return SEM_RESPOSTA, 0.0


class BalancaSerial:
    def __init__(self, porta: str, velocidade: int = 2400, tempo_limite: float = 0.6):
        import serial  # pyserial

        self.porta = porta
        self.velocidade = velocidade
        self.conexao = serial.Serial(
            port=porta,
            baudrate=velocidade,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=tempo_limite,
        )

    def ler_peso(self):
        self.conexao.reset_input_buffer()
        self.conexao.write(ENQ)
        self.conexao.flush()
        dados = self.conexao.read_until(bytes([ETX]), size=32)
        return interpretar_resposta(dados)

    def fechar(self):
        try:
            self.conexao.close()
        except Exception:
            pass


class BalancaSimulada:
    """Finge ser uma balança, para testar o programa sem a balança ligada."""

    porta = "SIMULADA"
    velocidade = 0

    def __init__(self):
        self._alvo = 0.0
        self._troca = 0.0

    def ler_peso(self):
        agora = time.time()
        if agora > self._troca:
            self._alvo = random.choice([0.0, round(random.uniform(0.25, 1.2), 3)])
            self._troca = agora + 6
        if self._troca - agora > 5:
            return INSTAVEL, 0.0
        return ESTAVEL, self._alvo

    def fechar(self):
        pass


def listar_portas():
    try:
        from serial.tools import list_ports

        return [p.device for p in list_ports.comports()]
    except Exception:
        return []


def detectar_balanca(portas=None, velocidades=None):
    """Testa cada porta e velocidade até a balança responder.
    Devolve (porta, velocidade) ou (None, None)."""
    portas = portas or listar_portas()
    velocidades = velocidades or VELOCIDADES
    for porta in portas:
        for vel in velocidades:
            try:
                b = BalancaSerial(porta, vel, tempo_limite=0.4)
            except Exception:
                break  # porta ocupada ou inexistente: pula para a próxima
            try:
                for _ in range(2):
                    situacao, _peso = b.ler_peso()
                    if situacao != SEM_RESPOSTA:
                        return porta, vel
            except Exception:
                pass
            finally:
                b.fechar()
    return None, None
