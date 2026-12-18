import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import balanca as bal  # noqa: E402
import impressao  # noqa: E402


class TestProtocolo(unittest.TestCase):
    def test_estavel(self):
        self.assertEqual(bal.interpretar_resposta(b"\x0201250\x03"), (bal.ESTAVEL, 1.25))

    def test_estavel_com_lixo_antes(self):
        self.assertEqual(bal.interpretar_resposta(b"xx\x0200485\x03"), (bal.ESTAVEL, 0.485))

    def test_estavel_com_ponto(self):
        self.assertEqual(bal.interpretar_resposta(b"\x020.735\x03"), (bal.ESTAVEL, 0.735))

    def test_instavel(self):
        self.assertEqual(bal.interpretar_resposta(b"\x02IIIII\x03")[0], bal.INSTAVEL)

    def test_negativo(self):
        self.assertEqual(bal.interpretar_resposta(b"\x02NNNNN\x03")[0], bal.NEGATIVO)

    def test_sobrecarga(self):
        self.assertEqual(bal.interpretar_resposta(b"\x02SSSSS\x03")[0], bal.SOBRECARGA)

    def test_vazio(self):
        self.assertEqual(bal.interpretar_resposta(b"")[0], bal.SEM_RESPOSTA)
        self.assertEqual(bal.interpretar_resposta(b"\x0201250")[0], bal.SEM_RESPOSTA)


class TestTicket(unittest.TestCase):
    def test_moeda(self):
        self.assertEqual(impressao.moeda(1234.5), "R$ 1.234,50")

    def test_ticket(self):
        cfg = {"nome_restaurante": "TESTE", "preco_kg": 59.9, "largura_cupom": 32}
        texto, dados = impressao.montar_ticket(cfg, 7, 0.7, 0.2, 0.5, 29.95)
        self.assertIn("R$ 29,95", texto)
        self.assertIn("0,500 kg", texto)
        self.assertIn("No 0007", texto)
        self.assertTrue(all(len(l) <= 32 for l in texto.splitlines()))
        self.assertTrue(dados.startswith(b"\x1b@"))


@unittest.skipUnless(hasattr(os, "openpty"), "precisa de pty")
class TestSerialDeVerdade(unittest.TestCase):
    """Cria uma porta serial falsa que responde como a Prix 3 Fit."""

    def test_le_peso_pela_porta(self):
        import tty

        mestre, escravo = os.openpty()
        tty.setraw(escravo)
        nome = os.ttyname(escravo)

        def balanca_falsa():
            pedido = os.read(mestre, 1)
            if pedido == b"\x05":
                os.write(mestre, b"\x0200832\x03")

        t = threading.Thread(target=balanca_falsa, daemon=True)
        t.start()
        b = bal.BalancaSerial(nome, 2400, tempo_limite=1)
        try:
            self.assertEqual(b.ler_peso(), (bal.ESTAVEL, 0.832))
        finally:
            b.fechar()
            os.close(mestre)
            os.close(escravo)


if __name__ == "__main__":
    unittest.main()
