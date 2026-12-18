"""Self-Service por Quilo - lê o peso da balança e imprime o ticket.

Teclas:
  ENTER ou F2  -> imprimir ticket
  F3           -> relatório do dia
  F9           -> configurações
"""

import csv
import json
import os
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import balanca as bal
import impressao

PASTA = os.path.dirname(os.path.abspath(sys.argv[0]))
ARQ_CONFIG = os.path.join(PASTA, "config.json")
PASTA_VENDAS = os.path.join(PASTA, "vendas")

PADRAO = {
    "nome_restaurante": "MEU RESTAURANTE",
    "preco_kg": 59.90,
    "tara_prato_kg": 0.0,
    "porta": "",
    "velocidade": 2400,
    "simulacao": False,
    "impressora": "",
    "modo_escpos": True,
    "largura_cupom": 32,
    "cortar_papel": True,
    "linhas_finais": 4,
    "mensagem_rodape": "Obrigado e volte sempre!",
    "peso_minimo_kg": 0.020,
}


def carregar_config():
    cfg = dict(PADRAO)
    if os.path.exists(ARQ_CONFIG):
        try:
            with open(ARQ_CONFIG, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    return cfg


def salvar_config(cfg):
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def arquivo_do_dia(dia=None):
    dia = dia or datetime.now()
    os.makedirs(PASTA_VENDAS, exist_ok=True)
    return os.path.join(PASTA_VENDAS, dia.strftime("%Y-%m-%d") + ".csv")


def vendas_do_dia():
    caminho = arquivo_do_dia()
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def registrar_venda(numero, peso, preco_kg, total):
    caminho = arquivo_do_dia()
    novo = not os.path.exists(caminho)
    with open(caminho, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["numero", "hora", "peso_kg", "preco_kg", "total"])
        w.writerow([numero, datetime.now().strftime("%H:%M:%S"),
                    f"{peso:.3f}", f"{preco_kg:.2f}", f"{total:.2f}"])


class App:
    def __init__(self, raiz):
        self.raiz = raiz
        self.cfg = carregar_config()
        self.balanca = None
        self.situacao = bal.SEM_RESPOSTA
        self.peso = 0.0
        self.trava = threading.Lock()
        self.rodando = True
        self.ultimo_impresso = None

        raiz.title("Self-Service por Quilo")
        raiz.geometry("720x480")
        raiz.configure(bg="#1e1e1e")
        raiz.minsize(600, 420)

        self.lbl_nome = tk.Label(raiz, font=("Segoe UI", 20, "bold"), fg="white", bg="#1e1e1e")
        self.lbl_nome.pack(pady=(14, 0))

        self.lbl_peso = tk.Label(raiz, text="--", font=("Consolas", 72, "bold"), fg="#7CFC00", bg="#1e1e1e")
        self.lbl_peso.pack(pady=(10, 0))

        self.lbl_preco = tk.Label(raiz, font=("Segoe UI", 16), fg="#cccccc", bg="#1e1e1e")
        self.lbl_preco.pack()

        self.lbl_total = tk.Label(raiz, text="R$ 0,00", font=("Segoe UI", 44, "bold"), fg="#FFD700", bg="#1e1e1e")
        self.lbl_total.pack(pady=(6, 6))

        botoes = tk.Frame(raiz, bg="#1e1e1e")
        botoes.pack(pady=6)
        estilo = dict(font=("Segoe UI", 14, "bold"), width=14, height=2, bd=0, cursor="hand2")
        tk.Button(botoes, text="IMPRIMIR\n(Enter)", bg="#2e8b57", fg="white",
                  command=self.imprimir, **estilo).grid(row=0, column=0, padx=6)
        tk.Button(botoes, text="Relatório\n(F3)", bg="#444", fg="white",
                  command=self.relatorio, **estilo).grid(row=0, column=1, padx=6)
        tk.Button(botoes, text="Configurar\n(F9)", bg="#444", fg="white",
                  command=self.configurar, **estilo).grid(row=0, column=2, padx=6)

        self.lbl_status = tk.Label(raiz, anchor="w", font=("Segoe UI", 10), fg="#aaaaaa", bg="#111111")
        self.lbl_status.pack(side="bottom", fill="x")

        raiz.bind("<Return>", lambda e: self.imprimir())
        raiz.bind("<KP_Enter>", lambda e: self.imprimir())
        raiz.bind("<F2>", lambda e: self.imprimir())
        raiz.bind("<F3>", lambda e: self.relatorio())
        raiz.bind("<F9>", lambda e: self.configurar())
        raiz.protocol("WM_DELETE_WINDOW", self.sair)

        self.texto_status = ""
        self.atualizar_textos()
        threading.Thread(target=self.conectar, daemon=True).start()
        threading.Thread(target=self.laco_leitura, daemon=True).start()
        self.atualizar_tela()

    # ---------- balança ----------
    def conectar(self):
        with self.trava:
            if self.balanca:
                self.balanca.fechar()
                self.balanca = None
            if self.cfg.get("simulacao"):
                self.balanca = bal.BalancaSimulada()
                self.status("Modo simulação (sem balança)")
                return
            porta = self.cfg.get("porta")
            vel = int(self.cfg.get("velocidade", 2400))
            if not porta:
                self.status("Procurando a balança...")
                porta, vel = bal.detectar_balanca()
                if not porta:
                    self.status("Balança não encontrada. Confira o cabo e abra Configurar (F9).")
                    return
                self.cfg["porta"], self.cfg["velocidade"] = porta, vel
                salvar_config(self.cfg)
            try:
                self.balanca = bal.BalancaSerial(porta, vel)
                self.status(f"Balança na {porta} ({vel} bps)")
            except Exception as e:
                self.status(f"Não consegui abrir a {porta}: {e}")

    def laco_leitura(self):
        falhas = 0
        while self.rodando:
            with self.trava:
                b = self.balanca
                if b is None:
                    situacao, peso = bal.SEM_RESPOSTA, 0.0
                else:
                    try:
                        situacao, peso = b.ler_peso()
                    except Exception:
                        situacao, peso = bal.SEM_RESPOSTA, 0.0
            falhas = falhas + 1 if situacao == bal.SEM_RESPOSTA else 0
            self.situacao, self.peso = situacao, peso
            if falhas == 10 and b is not None:
                self.status("A balança parou de responder. Confira o cabo.")
            time.sleep(0.3)

    # ---------- cálculo ----------
    def calcular(self, peso_bruto):
        tara = float(self.cfg.get("tara_prato_kg", 0) or 0)
        liquido = max(0.0, round(peso_bruto - tara, 3))
        total = round(liquido * float(self.cfg["preco_kg"]), 2)
        return tara, liquido, total

    def atualizar_tela(self):
        s, p = self.situacao, self.peso
        if s == bal.ESTAVEL:
            _tara, liquido, total = self.calcular(p)
            self.lbl_peso.config(text=impressao.quilos(liquido), fg="#7CFC00")
            self.lbl_total.config(text=impressao.moeda(total))
            if p < float(self.cfg.get("peso_minimo_kg", 0.02)):
                self.ultimo_impresso = None  # prato saiu da balança
        elif s == bal.INSTAVEL:
            self.lbl_peso.config(text="pesando...", fg="#FFA500")
        elif s == bal.NEGATIVO:
            self.lbl_peso.config(text="negativo", fg="#FF6347")
            self.lbl_total.config(text="R$ 0,00")
        elif s == bal.SOBRECARGA:
            self.lbl_peso.config(text="excesso", fg="#FF6347")
            self.lbl_total.config(text="R$ 0,00")
        else:
            self.lbl_peso.config(text="--", fg="#888888")
            self.lbl_total.config(text="R$ 0,00")
        self.lbl_status.config(text="  " + self.texto_status)
        if self.rodando:
            self.raiz.after(150, self.atualizar_tela)

    # ---------- ações ----------
    def imprimir(self):
        if self.situacao != bal.ESTAVEL:
            self.status("Espere o peso estabilizar para imprimir.")
            return
        peso_bruto = self.peso
        if peso_bruto < float(self.cfg.get("peso_minimo_kg", 0.02)):
            self.status("Coloque o prato na balança.")
            return
        tara, liquido, total = self.calcular(peso_bruto)
        if liquido <= 0:
            self.status("Peso menor que a tara do prato.")
            return
        if self.ultimo_impresso == peso_bruto:
            if not messagebox.askyesno("Imprimir de novo?", "Esse prato já foi impresso. Imprimir outra vez?"):
                return
        numero = len(vendas_do_dia()) + 1
        texto, dados = impressao.montar_ticket(self.cfg, numero, peso_bruto, tara, liquido, total)
        try:
            msg = impressao.imprimir(texto, dados, self.cfg)
        except Exception as e:
            messagebox.showerror("Erro na impressão", str(e))
            return
        registrar_venda(numero, liquido, float(self.cfg["preco_kg"]), total)
        self.ultimo_impresso = peso_bruto
        self.status(f"Ticket {numero:04d}: {impressao.quilos(liquido)} = {impressao.moeda(total)}. {msg}")

    def relatorio(self):
        vendas = vendas_do_dia()
        qtd = len(vendas)
        kg = sum(float(v["peso_kg"]) for v in vendas)
        total = sum(float(v["total"]) for v in vendas)
        medio = total / qtd if qtd else 0
        messagebox.showinfo(
            "Relatório de hoje",
            f"Pratos vendidos: {qtd}\n"
            f"Peso total: {impressao.quilos(kg)}\n"
            f"Faturamento: {impressao.moeda(total)}\n"
            f"Ticket médio: {impressao.moeda(medio)}\n\n"
            f"Arquivo: {arquivo_do_dia()}",
        )

    def configurar(self):
        JanelaConfig(self)

    def atualizar_textos(self):
        self.lbl_nome.config(text=self.cfg["nome_restaurante"])
        txt = f"Preço do kg: {impressao.moeda(float(self.cfg['preco_kg']))}"
        tara = float(self.cfg.get("tara_prato_kg", 0) or 0)
        if tara > 0:
            txt += f"   •   desconta prato: {impressao.quilos(tara)}"
        self.lbl_preco.config(text=txt)

    def status(self, texto):
        # pode ser chamado de outra thread; a tela aplica em atualizar_tela
        self.texto_status = texto

    def sair(self):
        self.rodando = False
        with self.trava:
            if self.balanca:
                self.balanca.fechar()
        self.raiz.destroy()


class JanelaConfig:
    def __init__(self, app):
        self.app = app
        cfg = app.cfg
        j = self.j = tk.Toplevel(app.raiz)
        j.title("Configurações")
        j.transient(app.raiz)
        j.grab_set()
        j.resizable(False, False)
        j.protocol("WM_DELETE_WINDOW", self.cancelar)

        def num(v):
            return str(v).replace(".", ",")

        self.campos = {}
        linhas = [
            ("Nome do restaurante", "nome_restaurante", cfg["nome_restaurante"]),
            ("Preço do kg (R$)", "preco_kg", num(cfg["preco_kg"])),
            ("Peso do prato a descontar (kg)", "tara_prato_kg", num(cfg["tara_prato_kg"])),
            ("Mensagem no fim do ticket", "mensagem_rodape", cfg["mensagem_rodape"]),
        ]
        r = 0
        for rotulo, chave, valor in linhas:
            ttk.Label(j, text=rotulo).grid(row=r, column=0, sticky="w", padx=10, pady=4)
            e = ttk.Entry(j, width=30)
            e.insert(0, valor)
            e.grid(row=r, column=1, padx=10, pady=4)
            self.campos[chave] = e
            r += 1

        ttk.Label(j, text="Porta da balança").grid(row=r, column=0, sticky="w", padx=10, pady=4)
        self.cb_porta = ttk.Combobox(j, width=27, values=[""] + bal.listar_portas())
        self.cb_porta.set(cfg.get("porta", ""))
        self.cb_porta.grid(row=r, column=1, padx=10, pady=4)
        r += 1
        ttk.Label(j, text="Velocidade (bps)").grid(row=r, column=0, sticky="w", padx=10, pady=4)
        self.cb_vel = ttk.Combobox(j, width=27, values=[str(v) for v in bal.VELOCIDADES], state="readonly")
        self.cb_vel.set(str(cfg.get("velocidade", 2400)))
        self.cb_vel.grid(row=r, column=1, padx=10, pady=4)
        r += 1
        ttk.Button(j, text="Procurar balança automaticamente", command=self.procurar).grid(
            row=r, column=0, columnspan=2, pady=4)
        r += 1

        ttk.Label(j, text="Impressora (vazio = padrão)").grid(row=r, column=0, sticky="w", padx=10, pady=4)
        self.cb_imp = ttk.Combobox(j, width=27, values=[""] + impressao.listar_impressoras())
        self.cb_imp.set(cfg.get("impressora", ""))
        self.cb_imp.grid(row=r, column=1, padx=10, pady=4)
        r += 1
        ttk.Label(j, text="Largura do papel").grid(row=r, column=0, sticky="w", padx=10, pady=4)
        self.cb_larg = ttk.Combobox(j, width=27, state="readonly",
                                    values=["32 (papel 58 mm)", "48 (papel 80 mm)"])
        self.cb_larg.set("48 (papel 80 mm)" if int(cfg.get("largura_cupom", 32)) == 48 else "32 (papel 58 mm)")
        self.cb_larg.grid(row=r, column=1, padx=10, pady=4)
        r += 1

        self.v_escpos = tk.BooleanVar(value=cfg.get("modo_escpos", True))
        self.v_corte = tk.BooleanVar(value=cfg.get("cortar_papel", True))
        self.v_sim = tk.BooleanVar(value=cfg.get("simulacao", False))
        ttk.Checkbutton(j, text="Impressora térmica de cupom (ESC/POS)", variable=self.v_escpos).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10); r += 1
        ttk.Checkbutton(j, text="Cortar o papel no fim", variable=self.v_corte).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10); r += 1
        ttk.Checkbutton(j, text="Modo simulação (testar sem balança)", variable=self.v_sim).grid(
            row=r, column=0, columnspan=2, sticky="w", padx=10); r += 1

        bt = ttk.Frame(j)
        bt.grid(row=r, column=0, columnspan=2, pady=10)
        ttk.Button(bt, text="Imprimir teste", command=self.teste).pack(side="left", padx=5)
        ttk.Button(bt, text="Salvar", command=self.salvar).pack(side="left", padx=5)
        ttk.Button(bt, text="Cancelar", command=self.cancelar).pack(side="left", padx=5)

    def procurar(self):
        self.j.config(cursor="watch")
        self.j.update()
        with self.app.trava:
            if self.app.balanca:
                self.app.balanca.fechar()
                self.app.balanca = None
        porta, vel = bal.detectar_balanca()
        self.j.config(cursor="")
        if porta:
            self.cb_porta.set(porta)
            self.cb_vel.set(str(vel))
            messagebox.showinfo("Achei!", f"Balança encontrada na {porta}, {vel} bps.", parent=self.j)
        else:
            messagebox.showwarning("Não encontrada",
                                   "Não achei a balança. Confira se está ligada e com o cabo encaixado.",
                                   parent=self.j)

    def cancelar(self):
        self.j.destroy()
        if self.app.balanca is None:  # foi fechada ao procurar
            threading.Thread(target=self.app.conectar, daemon=True).start()

    def coletar(self):
        cfg = dict(self.app.cfg)
        try:
            cfg["preco_kg"] = float(self.campos["preco_kg"].get().replace(",", "."))
            cfg["tara_prato_kg"] = float((self.campos["tara_prato_kg"].get() or "0").replace(",", "."))
        except ValueError:
            messagebox.showerror("Valor inválido", "Confira o preço do kg e o peso do prato.", parent=self.j)
            return None
        cfg["nome_restaurante"] = self.campos["nome_restaurante"].get().strip() or "SELF-SERVICE"
        cfg["mensagem_rodape"] = self.campos["mensagem_rodape"].get().strip()
        cfg["porta"] = self.cb_porta.get().strip()
        cfg["velocidade"] = int(self.cb_vel.get())
        cfg["impressora"] = self.cb_imp.get().strip()
        cfg["largura_cupom"] = 48 if self.cb_larg.get().startswith("48") else 32
        cfg["modo_escpos"] = self.v_escpos.get()
        cfg["cortar_papel"] = self.v_corte.get()
        cfg["simulacao"] = self.v_sim.get()
        return cfg

    def teste(self):
        cfg = self.coletar()
        if not cfg:
            return
        texto, dados = impressao.montar_ticket(cfg, 0, 0.5, 0.0, 0.5, round(0.5 * cfg["preco_kg"], 2))
        try:
            msg = impressao.imprimir(texto, dados, cfg)
            messagebox.showinfo("Teste", msg, parent=self.j)
        except Exception as e:
            messagebox.showerror("Erro na impressão", str(e), parent=self.j)

    def salvar(self):
        cfg = self.coletar()
        if not cfg:
            return
        self.app.cfg = cfg
        salvar_config(cfg)
        self.app.atualizar_textos()
        self.j.destroy()
        threading.Thread(target=self.app.conectar, daemon=True).start()


def main():
    raiz = tk.Tk()
    App(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
