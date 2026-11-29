"""
interface_salao.py - Interface gráfica (Tkinter) do banco salao_beleza, em tom rosa.
Tudo em um arquivo só.

Telas (menu no topo):
  Início               atalhos, números do salão e próximos atendimentos
  Agenda               lista os atendimentos (VIEW), mostra o total (FUNÇÃO) e
                       registra o pagamento (PROCEDURE)
  Novo atendimento     marca agendamento + serviços numa TRANSAÇÃO; o TRIGGER
                       barra conflito de horário
  Clientes             cadastrar, editar e remover
  Pendências           quem ainda precisa pagar e receita por profissional

Como rodar (terminal do VS Code, dentro da pasta do arquivo):
    pip install mysql-connector-python
    set DB_PORT=3307              (CMD; use a porta do seu MySQL)
    set DB_PASSWORD=sua_senha     (opcional: se faltar, o programa pergunta)
    python interface_salao.py

PowerShell: troque os 'set' por  $env:DB_PORT = "3307"  e  $env:DB_PASSWORD = "sua_senha"
Variáveis opcionais: DB_HOST (localhost), DB_USER (root), DB_NAME (salao_beleza).

Todas as consultas usam parâmetros (%s): o valor nunca é colado no texto SQL.
"""
import os
import tkinter as tk
from datetime import date, datetime, timedelta
from decimal import Decimal
from tkinter import messagebox, simpledialog, ttk

import mysql.connector


# ======================================================================
# Acesso ao banco
# ======================================================================
def conectar(raiz):
    senha = os.getenv("DB_PASSWORD")
    if senha is None:
        senha = simpledialog.askstring("MySQL", "Senha do MySQL:", show="*", parent=raiz)
        if senha is None:
            raise SystemExit
    # autocommit ligado: cada leitura enxerga os dados mais recentes.
    # A transação de "marcar atendimento" é aberta e fechada de forma explícita.
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3307")),
        user=os.getenv("DB_USER", "root"),
        password=senha,
        database=os.getenv("DB_NAME", "salao_beleza"),
        charset="utf8mb4",
        autocommit=True,
    )


class Banco:
    def __init__(self, conexao):
        self.c = conexao

    def ler(self, sql, params=()):
        cur = self.c.cursor()
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        finally:
            cur.close()

    def executar(self, sql, params=()):
        cur = self.c.cursor()
        try:
            cur.execute(sql, params)
            return cur.lastrowid
        finally:
            cur.close()

    # ---------- clientes ----------
    def clientes(self):
        return self.ler("SELECT codigo_cliente, nome, data_nascimento, email, telefone "
                        "FROM cliente ORDER BY nome")

    def inserir_cliente(self, nome, nascimento, email, telefone):
        return self.executar(
            "INSERT INTO cliente (nome, data_nascimento, email, telefone) "
            "VALUES (%s, %s, %s, %s)", (nome, nascimento, email, telefone))

    def atualizar_cliente(self, codigo, nome, nascimento, email, telefone):
        self.executar(
            "UPDATE cliente SET nome = %s, data_nascimento = %s, email = %s, telefone = %s "
            "WHERE codigo_cliente = %s", (nome, nascimento, email, telefone, codigo))

    def remover_cliente(self, codigo):
        self.executar("DELETE FROM cliente WHERE codigo_cliente = %s", (codigo,))

    # ---------- listas para os campos de escolha ----------
    def profissionais(self):
        return self.ler("SELECT codigo_profissional, nome, especialidade "
                        "FROM profissional ORDER BY nome")

    def servicos(self):
        return self.ler("SELECT codigo_servico, nome, valor FROM servico ORDER BY nome")

    # ---------- agenda (VIEW) ----------
    def agenda(self, data=None):
        sql = ("SELECT codigo_agendamento, data_agendamento, horario, cliente, profissional, "
               "servicos, total_atendimento, status_agendamento, status_pagamento "
               "FROM vw_agenda_recepcao")
        if data:
            return self.ler(sql + " WHERE data_agendamento = %s ORDER BY horario", (data,))
        return self.ler(sql + " ORDER BY data_agendamento, horario")

    # ---------- FUNÇÃO ----------
    def total(self, codigo_agendamento):
        return self.ler("SELECT fn_total_agendamento(%s)", (codigo_agendamento,))[0][0]

    # ---------- PROCEDURE ----------
    def pagar(self, codigo_agendamento, forma):
        cur = self.c.cursor()
        try:
            cur.callproc("sp_registrar_pagamento", (codigo_agendamento, forma))
            pagamento = None
            for resultado in cur.stored_results():
                colunas = [c[0] for c in resultado.description]
                linha = resultado.fetchone()
                if linha:
                    pagamento = dict(zip(colunas, linha))
            return pagamento
        finally:
            cur.close()

    # ---------- TRANSAÇÃO (o TRIGGER dispara no primeiro INSERT) ----------
    def marcar(self, data, horario, obs, profissional, cliente, servicos):
        marcadores = ", ".join(["%s"] * len(servicos))  # só a quantidade de %s
        cur = self.c.cursor()
        try:
            self.c.start_transaction()
            cur.execute(
                "INSERT INTO agendamento (data_agendamento, horario, status, observacoes, "
                "codigo_profissional, codigo_cliente) VALUES (%s, %s, 'Agendado', %s, %s, %s)",
                (data, horario, obs, profissional, cliente))
            novo = cur.lastrowid
            cur.execute(
                "INSERT INTO agendamento_servico (codigo_agendamento, codigo_servico, valor_cobrado) "
                f"SELECT %s, codigo_servico, valor FROM servico WHERE codigo_servico IN ({marcadores})",
                (novo, *servicos))
            self.c.commit()
            return novo
        except Exception:
            self.c.rollback()
            raise
        finally:
            cur.close()

    # ---------- consultas prontas ----------
    def pendencias(self):
        return self.ler(
            "SELECT codigo_agendamento, data_agendamento, cliente, total_atendimento, status_pagamento "
            "FROM vw_agenda_recepcao "
            "WHERE status_agendamento <> 'Cancelado' "
            "AND status_pagamento IN ('Pendente', 'Sem pagamento') "
            "ORDER BY data_agendamento")

    def receita(self):
        return self.ler(
            "SELECT p.nome, COUNT(DISTINCT a.codigo_agendamento), SUM(asv.valor_cobrado) "
            "FROM profissional p "
            "JOIN agendamento a ON a.codigo_profissional = p.codigo_profissional "
            "JOIN agendamento_servico asv ON asv.codigo_agendamento = a.codigo_agendamento "
            "WHERE a.status = 'Concluído' "
            "GROUP BY p.codigo_profissional, p.nome ORDER BY 3 DESC")


# ======================================================================
# Utilitários
# ======================================================================
def fmt(v):
    if v is None:
        return ""
    if isinstance(v, timedelta):  # horário vindo do MySQL (TIME)
        segundos = int(v.total_seconds())
        return f"{segundos // 3600:02d}:{segundos % 3600 // 60:02d}"
    if isinstance(v, Decimal):
        return f"{v:.2f}"
    return str(v)


def ler_data(texto):
    try:
        return datetime.strptime(texto.strip(), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Data inválida. Use o formato AAAA-MM-DD (ex.: 2026-10-20).")


def ler_hora(texto):
    try:
        return datetime.strptime(texto.strip(), "%H:%M").strftime("%H:%M:00")
    except ValueError:
        raise ValueError("Horário inválido. Use o formato HH:MM (ex.: 14:30).")


def tratar(funcao):
    """Mostra mensagens amigáveis em vez de deixar o programa quebrar."""
    def interno(*args, **kwargs):
        try:
            return funcao(*args, **kwargs)
        except mysql.connector.Error as erro:
            if erro.errno == 1451:
                msg = "Este registro está em uso (ex.: a cliente já tem agendamentos) e não pode ser removido."
            elif erro.errno == 1062:
                msg = "Já existe um cadastro com este e-mail."
            else:
                msg = erro.msg
            messagebox.showerror("Erro do banco", msg)
        except ValueError as erro:
            messagebox.showwarning("Confira os dados", str(erro))
    return interno


# ======================================================================
# Visual (paleta e fontes inspiradas no layout "Glowly": rosa antigo,
# rosa bem clarinho, framboesa nos detalhes e títulos em fonte serifada)
# ======================================================================
PAGINA = "#FDF7F7"       # fundo das telas
BLUSH = "#F7E4E7"        # faixas rosadas
BLUSH2 = "#F0CFD6"       # círculos, topo dos cartões, cabeçalho das tabelas
FRAMBOESA = "#C0587A"    # botões, textos de destaque, aba ativa
FRAMBOESA_ESC = "#A94768"
BARRA = "#B9808F"        # barra do topo e rodapé
TEXTO = "#2B1B22"
CINZA = "#7A6169"
BORDA = "#EBD3D8"
ZEBRA = "#FEF7F8"

F = {}  # fontes, definidas por definir_fontes()


def definir_fontes():
    from tkinter import font as tkfont
    disponiveis = set(tkfont.families())

    def escolher(opcoes, padrao):
        return next((o for o in opcoes if o in disponiveis), padrao)

    sans = escolher(["Segoe UI", "Calibri", "Helvetica", "DejaVu Sans"], "TkDefaultFont")
    serif = escolher(["Georgia", "Playfair Display", "Times New Roman", "DejaVu Serif"], "serif")
    script = escolher(["Segoe Script", "Brush Script MT", "Lucida Handwriting",
                       "Monotype Corsiva", "URW Chancery L", "Z003"], serif)
    F.update(
        sans=sans, serif=serif, script=script,
        txt=(sans, 11), neg=(sans, 11, "bold"), peq=(sans, 9), peq_neg=(sans, 9, "bold"),
        tit=(serif, 28, "bold"), sub=(serif, 15, "bold"), card=(serif, 22, "bold"),
        scr=(script, 16), scr_g=(script, 30), serif_g=(serif, 30, "bold"),
    )


def retangulo_arredondado(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


class Pilula(tk.Canvas):
    """Botão arredondado (formato de pílula)."""

    def __init__(self, pai, texto, comando, largura=190, altura=42, fundo=PAGINA,
                 cor=FRAMBOESA, cor_hover=FRAMBOESA_ESC, fg="white"):
        super().__init__(pai, width=largura, height=altura, bg=fundo,
                         highlightthickness=0, cursor="hand2")
        self.forma = retangulo_arredondado(self, 1, 1, largura - 1, altura - 1, altura // 2,
                                           fill=cor, outline=cor)
        self.create_text(largura / 2, altura / 2, text=texto, fill=fg, font=F["neg"])
        self.bind("<Enter>", lambda e: self.itemconfig(self.forma, fill=cor_hover, outline=cor_hover))
        self.bind("<Leave>", lambda e: self.itemconfig(self.forma, fill=cor, outline=cor))
        self.bind("<Button-1>", lambda e: comando())


def pilula_suave(pai, texto, comando, largura=150, altura=38, fundo=PAGINA):
    """Versão clarinha do botão (ação secundária)."""
    return Pilula(pai, texto, comando, largura, altura, fundo, cor=BLUSH2,
                  cor_hover="#E8B9C4", fg=TEXTO)


def aplicar_estilos(raiz):
    raiz.configure(bg=PAGINA)
    e = ttk.Style()
    e.theme_use("clam")
    e.configure(".", background=PAGINA, foreground=TEXTO, font=F["txt"],
                bordercolor=BORDA, focuscolor=PAGINA)
    e.configure("TFrame", background=PAGINA)
    e.configure("Card.TFrame", background="white")
    e.configure("TLabel", background=PAGINA, foreground=TEXTO)
    e.configure("Card.TLabel", background="white", foreground=TEXTO)
    e.configure("Neg.Card.TLabel", background="white", foreground=TEXTO, font=F["neg"])
    e.configure("TEntry", fieldbackground="white", foreground=TEXTO, padding=6,
                bordercolor=BORDA, lightcolor=BORDA, darkcolor=BORDA)
    e.configure("TCombobox", fieldbackground="white", background=BLUSH2, foreground=TEXTO,
                padding=6, arrowcolor=FRAMBOESA, bordercolor=BORDA, lightcolor=BORDA,
                darkcolor=BORDA)
    e.map("TCombobox", fieldbackground=[("readonly", "white")])
    raiz.option_add("*TCombobox*Listbox.background", "white")
    raiz.option_add("*TCombobox*Listbox.foreground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.selectBackground", BLUSH2)
    raiz.option_add("*TCombobox*Listbox.selectForeground", TEXTO)
    e.configure("Treeview", background="white", fieldbackground="white", foreground=TEXTO,
                rowheight=32, borderwidth=0, font=F["txt"])
    e.map("Treeview", background=[("selected", BLUSH)], foreground=[("selected", TEXTO)])
    e.configure("Treeview.Heading", background=BLUSH2, foreground=TEXTO, font=F["neg"],
                padding=(8, 9), relief="flat", borderwidth=0)
    e.map("Treeview.Heading", background=[("active", "#E8B9C4")])
    e.configure("Vertical.TScrollbar", background=BLUSH2, troughcolor=BLUSH,
                bordercolor=BLUSH, lightcolor=BLUSH2, darkcolor=BLUSH2, arrowcolor=FRAMBOESA)


# ======================================================================
# Interface
# ======================================================================
class App:
    PAGINAS = [("inicio", "Início"), ("agenda", "Agenda"), ("novo", "Novo atendimento"),
               ("clientes", "Clientes"), ("pendencias", "Pendências")]

    def __init__(self, raiz, banco):
        self.raiz, self.banco = raiz, banco
        self.filtro_data = None
        self.cliente_sel = None

        raiz.title("Salão de Beleza")
        raiz.geometry("1240x790")
        raiz.minsize(1180, 740)
        aplicar_estilos(raiz)

        # barra do topo (aviso)
        self.aviso = tk.Label(raiz, text="", bg=BARRA, fg="white", font=F["peq_neg"], pady=7)
        self.aviso.pack(fill="x")

        # barra de navegação branca
        nav = tk.Frame(raiz, bg="white", height=66,
                       highlightthickness=1, highlightbackground=BORDA)
        nav.pack(fill="x")
        nav.pack_propagate(False)
        marca = tk.Frame(nav, bg="white")
        marca.pack(side="left", padx=40)
        tk.Label(marca, text="Salão ♡", bg="white", fg=TEXTO,
                 font=(F["serif"], 22, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(marca, text="B E L E Z A   &   C U I D A D O", bg="white", fg=CINZA,
                 font=(F["sans"], 7)).pack(anchor="w")
        centro = tk.Frame(nav, bg="white")
        centro.place(relx=0.5, rely=0.5, anchor="center")
        self.nav_itens = {}
        for chave, rotulo in self.PAGINAS:
            quadro = tk.Frame(centro, bg="white")
            quadro.pack(side="left", padx=10)
            lbl = tk.Label(quadro, text=rotulo, bg="white", fg=TEXTO, font=F["neg"],
                           cursor="hand2", padx=6, pady=8)
            lbl.pack()
            sublinhado = tk.Frame(quadro, bg="white", height=2)
            sublinhado.pack(fill="x", padx=6)
            lbl.bind("<Button-1>", lambda e, k=chave: self.mostrar(k))
            self.nav_itens[chave] = (lbl, sublinhado)

        # rodapé
        rodape = tk.Label(raiz, text="♡  Salão de Beleza  ·  projeto de Banco de Dados  ♡",
                          bg=BARRA, fg="white", font=F["peq"], pady=8)
        rodape.pack(side="bottom", fill="x")

        # área das páginas
        self.area = tk.Frame(raiz, bg=PAGINA)
        self.area.pack(fill="both", expand=True)
        self.paginas = {k: tk.Frame(self.area, bg=PAGINA) for k, _ in self.PAGINAS}

        self.montar_inicio()
        self.montar_agenda()
        self.montar_novo()
        self.montar_clientes()
        self.montar_pendencias()
        self.recarregar()
        self.mostrar("inicio")

    # ---------- navegação ----------
    def mostrar(self, chave):
        for k, quadro in self.paginas.items():
            quadro.pack_forget()
        self.paginas[chave].pack(fill="both", expand=True)
        for k, (lbl, sub) in self.nav_itens.items():
            ativo = k == chave
            lbl.config(fg=FRAMBOESA if ativo else TEXTO)
            sub.config(bg=FRAMBOESA if ativo else "white")
        if chave == "inicio":
            self.atualizar_inicio()

    # ---------- auxiliares de layout ----------
    def cabecalho(self, pai, script, titulo):
        quadro = tk.Frame(pai, bg=PAGINA)
        quadro.pack(fill="x", padx=48, pady=(22, 10))
        tk.Label(quadro, text=script, bg=PAGINA, fg=FRAMBOESA, font=F["scr"]).pack(anchor="w")
        tk.Label(quadro, text=titulo, bg=PAGINA, fg=TEXTO, font=F["tit"]).pack(anchor="w")

    def cartao(self, pai, **pack):
        c = tk.Frame(pai, bg="white", highlightthickness=1, highlightbackground=BORDA)
        c.pack(**pack)
        return c

    def criar_tree(self, pai, colunas, altura=12):
        quadro = tk.Frame(pai, bg="white")
        quadro.pack(fill="both", expand=True, padx=10, pady=10)
        tree = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings",
                            height=altura, selectmode="browse")
        tree.tag_configure("impar", background=ZEBRA)
        for ident, titulo, largura in colunas:
            tree.heading(ident, text=titulo, anchor="w")
            tree.column(ident, width=largura, anchor="w")
        barra = ttk.Scrollbar(quadro, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=barra.set)
        tree.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        return tree

    def preencher(self, tree, linhas):
        tree.delete(*tree.get_children())
        for i, linha in enumerate(linhas):
            tree.insert("", "end", values=[fmt(v) for v in linha],
                        tags=("impar",) if i % 2 else ())

    def recarregar(self):
        self.listar_agenda(self.filtro_data)
        self.carregar_listas()
        self.listar_clientes()
        self.atualizar_pendencias()
        self.atualizar_inicio()

    # ==================================================================
    # Início (hero, atalhos, números e próximos atendimentos)
    # ==================================================================
    def montar_inicio(self):
        pg = self.paginas["inicio"]

        self.hero = tk.Canvas(pg, height=200, bg=BLUSH, highlightthickness=0)
        self.hero.pack(fill="x")
        self.hero_botao = Pilula(self.hero, "Novo atendimento  →", lambda: self.mostrar("novo"),
                                 largura=220, altura=38, fundo=BLUSH)
        self.hero.bind("<Configure>", self.desenhar_hero)

        # atalhos em círculos
        linha = tk.Frame(pg, bg=PAGINA)
        linha.pack(pady=(10, 2))
        for texto, simbolo, destino in [("Agenda", "✂", "agenda"), ("Novo atendimento", "✦", "novo"),
                                        ("Clientes", "♡", "clientes"), ("Pagamentos", "$", "pendencias")]:
            self.criar_atalho(linha, texto, simbolo, destino).pack(side="left", padx=28)

        # faixa de números
        faixa = tk.Frame(pg, bg=BLUSH)
        faixa.pack(fill="x", pady=(6, 0))
        self.numeros = {}
        itens = [("agendados", "✦", "Agendados"), ("receber", "$", "A receber"),
                 ("clientes", "♡", "Clientes"), ("receita", "✿", "Receita")]
        for i, (chave, simbolo, titulo) in enumerate(itens):
            if i:
                tk.Frame(faixa, bg="#E3BFC8", width=1).pack(side="left", fill="y", pady=10)
            cel = tk.Frame(faixa, bg=BLUSH)
            cel.pack(side="left", expand=True, pady=8)
            tk.Label(cel, text=simbolo, bg=BLUSH, fg=FRAMBOESA,
                     font=(F["sans"], 20)).pack(side="left", padx=(0, 10))
            textos = tk.Frame(cel, bg=BLUSH)
            textos.pack(side="left")
            tk.Label(textos, text=titulo, bg=BLUSH, fg=TEXTO, font=F["neg"]).pack(anchor="w")
            valor = tk.Label(textos, text="", bg=BLUSH, fg=CINZA, font=F["peq"])
            valor.pack(anchor="w")
            self.numeros[chave] = valor

        # próximos atendimentos
        topo = tk.Frame(pg, bg=PAGINA)
        topo.pack(fill="x", padx=48, pady=(10, 4))
        bloco = tk.Frame(topo, bg=PAGINA)
        bloco.pack(side="left")
        tk.Label(bloco, text="Em destaque", bg=PAGINA, fg=FRAMBOESA, font=F["scr"]).pack(anchor="w")
        tk.Label(bloco, text="Próximos atendimentos", bg=PAGINA, fg=TEXTO,
                 font=(F["serif"], 22, "bold")).pack(anchor="w")
        ver = tk.Label(topo, text="Ver agenda  →", bg=PAGINA, fg=FRAMBOESA, font=F["neg"],
                       cursor="hand2")
        ver.pack(side="right", pady=(14, 0))
        ver.bind("<Button-1>", lambda e: self.mostrar("agenda"))
        self.cartoes = tk.Frame(pg, bg=PAGINA)
        self.cartoes.pack(fill="x", padx=48)

    def criar_atalho(self, pai, texto, simbolo, destino):
        c = tk.Canvas(pai, width=170, height=104, bg=PAGINA, highlightthickness=0, cursor="hand2")
        circulo = c.create_oval(57, 2, 113, 58, fill=BLUSH2, outline=BLUSH2)
        c.create_text(85, 30, text=simbolo, font=(F["sans"], 20), fill=FRAMBOESA)
        c.create_text(85, 72, text=texto, font=F["neg"], fill=TEXTO)
        c.create_text(85, 90, text="Abrir  →", font=F["peq"], fill=FRAMBOESA)
        c.bind("<Enter>", lambda e: c.itemconfig(circulo, fill="#E8B9C4", outline="#E8B9C4"))
        c.bind("<Leave>", lambda e: c.itemconfig(circulo, fill=BLUSH2, outline=BLUSH2))
        c.bind("<Button-1>", lambda e: self.mostrar(destino))
        return c

    def desenhar_hero(self, _evento=None):
        c = self.hero
        c.delete("all")
        w, h = max(c.winfo_width(), 900), 200
        c.create_rectangle(0, 0, w, h, fill=BLUSH, outline="")
        c.create_polygon(w * 0.56, 0, w, 0, w, h, w * 0.44, h, fill="#F2D6DC", outline="")
        c.create_oval(w - 330, -50, w - 40, 240, fill="#F8E6EA", outline="")
        c.create_text(w - 190, 104, text="✿", font=(F["sans"], 110), fill="#E9B8C6")
        c.create_text(w - 90, 46, text="♡", font=(F["sans"], 28), fill=FRAMBOESA)
        c.create_text(w - 320, 176, text="✦", font=(F["sans"], 20), fill="#D98EA5")
        c.create_text(60, 26, anchor="w", fill=CINZA, font=(F["sans"], 9),
                      text="B E L E Z A     ·     C U I D A D O     ·     C O N F I A N Ç A")
        c.create_text(58, 40, anchor="nw", text="Seu momento,", fill=TEXTO, font=F["serif_g"])
        c.create_text(58, 84, anchor="nw", text="nossa prioridade ♡", fill=FRAMBOESA, font=F["scr_g"])
        c.create_text(60, 132, anchor="nw", fill=TEXTO, font=F["txt"],
                      text="Agende, acompanhe e receba tudo em um só lugar.")
        c.create_window(60, 158, window=self.hero_botao, anchor="nw")

    def atualizar_inicio(self):
        agenda = self.banco.agenda()
        agendados = [a for a in agenda if a[7] == "Agendado"]
        pend = self.banco.pendencias()
        a_receber = sum(p[3] for p in pend)
        receita = sum(r[2] for r in self.banco.receita())
        self.numeros["agendados"].config(text=f"{len(agendados)} atendimentos")
        self.numeros["receber"].config(text=f"R$ {a_receber:.2f} em {len(pend)} pendências")
        self.numeros["clientes"].config(text=f"{len(self.banco.clientes())} cadastradas")
        self.numeros["receita"].config(text=f"R$ {receita:.2f} concluídos")
        self.aviso.config(text=f"✦   {len(agendados)} atendimentos agendados   ·   "
                               f"{len(pend)} pagamentos pendentes   ✦")

        for filho in self.cartoes.winfo_children():
            filho.destroy()
        if not agendados:
            tk.Label(self.cartoes, text="Nenhum atendimento agendado por enquanto ♡",
                     bg=PAGINA, fg=CINZA, font=F["txt"]).pack(pady=24)
        for ag in agendados[:4]:
            card = tk.Canvas(self.cartoes, width=276, height=150, bg=PAGINA, highlightthickness=0)
            card.pack(side="left", padx=(0, 16))
            self.desenhar_cartao(card, ag)

    def desenhar_cartao(self, c, ag):
        cod, data, hora, cliente, prof, servicos, total, status, pag = ag
        retangulo_arredondado(c, 3, 3, 273, 147, 16, fill="white", outline=BORDA)
        retangulo_arredondado(c, 11, 11, 265, 58, 12, fill=BLUSH2, outline=BLUSH2)
        c.create_text(26, 35, anchor="w", text=fmt(hora), fill=TEXTO, font=F["card"])
        c.create_text(252, 35, anchor="e", fill=TEXTO, font=F["neg"],
                      text=f"{fmt(data)[8:10]}/{fmt(data)[5:7]}")
        c.create_text(20, 68, anchor="nw", text=cliente, fill=TEXTO, font=F["neg"], width=240)
        c.create_text(20, 88, anchor="nw", text=servicos, fill=CINZA, font=F["peq"], width=240)
        c.create_text(20, 128, anchor="w", text=f"R$ {fmt(total)}", fill=FRAMBOESA, font=F["neg"])
        pago = pag == "Pago"
        cor_fundo, cor_texto = ("#E1F1E6", "#2F6B45") if pago else (BLUSH, FRAMBOESA)
        retangulo_arredondado(c, 150, 117, 258, 139, 10, fill=cor_fundo, outline=cor_fundo)
        c.create_text(204, 128, text=pag, fill=cor_texto, font=F["peq_neg"])

    # ==================================================================
    # Agenda
    # ==================================================================
    def montar_agenda(self):
        pg = self.paginas["agenda"]
        self.cabecalho(pg, "Seu dia a dia", "Agenda")
        filtro = tk.Frame(pg, bg=PAGINA)
        filtro.pack(fill="x", padx=48, pady=(0, 10))
        ttk.Label(filtro, text="Data (AAAA-MM-DD):").pack(side="left")
        self.v_data = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filtro, textvariable=self.v_data, width=13).pack(side="left", padx=10)
        pilula_suave(filtro, "Buscar dia", self.buscar_dia).pack(side="left")
        pilula_suave(filtro, "Mostrar todos", self.mostrar_todos, largura=160).pack(side="left", padx=10)

        card = self.cartao(pg, fill="both", expand=True, padx=48)
        colunas = [("cod", "Cód.", 50), ("data", "Data", 100), ("hora", "Horário", 85),
                   ("cliente", "Cliente", 140), ("prof", "Profissional", 140),
                   ("serv", "Serviços", 220), ("total", "Total (R$)", 100),
                   ("status", "Status", 100), ("pag", "Pagamento", 130)]
        self.tree_agenda = self.criar_tree(card, colunas, altura=10)
        self.tree_agenda.bind("<<TreeviewSelect>>", self.ao_selecionar_agendamento)

        base = tk.Frame(pg, bg=PAGINA)
        base.pack(fill="x", padx=48, pady=12)
        self.lbl_total = tk.Label(base, text="", bg=PAGINA, fg=FRAMBOESA, font=F["neg"])
        self.lbl_total.pack(side="left")
        Pilula(base, "Registrar pagamento", self.pagar, largura=220).pack(side="right")

    def listar_agenda(self, data=None):
        self.filtro_data = data
        self.preencher(self.tree_agenda, self.banco.agenda(data))
        self.lbl_total.config(text="Clique em um atendimento para ver o total ♡")

    @tratar
    def buscar_dia(self):
        self.listar_agenda(ler_data(self.v_data.get()))

    @tratar
    def mostrar_todos(self):
        self.listar_agenda(None)

    def agendamento_selecionado(self):
        sel = self.tree_agenda.selection()
        if not sel:
            raise ValueError("Selecione um atendimento na lista.")
        return int(self.tree_agenda.item(sel[0])["values"][0])

    @tratar
    def ao_selecionar_agendamento(self, _evento=None):
        sel = self.tree_agenda.selection()
        if sel:
            cod = int(self.tree_agenda.item(sel[0])["values"][0])
            self.lbl_total.config(
                text=f"Total do atendimento {cod} (função do banco): R$ {self.banco.total(cod):.2f}")

    def escolher_forma(self):
        janela = tk.Toplevel(self.raiz)
        janela.title("Forma de pagamento")
        janela.configure(bg=PAGINA)
        janela.transient(self.raiz)
        janela.grab_set()
        escolha = tk.StringVar(value="Pix")
        resultado = {"valor": None}
        tk.Label(janela, text="Forma de pagamento", bg=PAGINA, fg=TEXTO,
                 font=F["sub"]).pack(padx=30, pady=(20, 8))
        ttk.Combobox(janela, textvariable=escolha, values=["Pix", "Cartão", "Dinheiro"],
                     state="readonly", width=18).pack(padx=30)

        def confirmar():
            resultado["valor"] = escolha.get()
            janela.destroy()
        Pilula(janela, "Confirmar", confirmar, largura=170).pack(pady=20)
        self.raiz.wait_window(janela)
        return resultado["valor"]

    @tratar
    def pagar(self):
        cod = self.agendamento_selecionado()
        forma = self.escolher_forma()
        if forma is None:
            return
        pagamento = self.banco.pagar(cod, forma)
        messagebox.showinfo("Pagamento registrado",
                            f"Atendimento {cod} pago: R$ {fmt(pagamento['valor'])} ({forma}).")
        self.recarregar()

    # ==================================================================
    # Novo atendimento
    # ==================================================================
    def montar_novo(self):
        pg = self.paginas["novo"]
        self.cabecalho(pg, "Reserve um horário", "Novo atendimento")
        card = self.cartao(pg, anchor="nw", padx=48)
        f = tk.Frame(card, bg="white")
        f.pack(padx=32, pady=26)
        self.mapa_clientes, self.mapa_profissionais, self.ids_servicos = {}, {}, []

        def rotulo(texto, linha, **grade):
            ttk.Label(f, text=texto, style="Neg.Card.TLabel").grid(
                row=linha, column=0, sticky="nw", pady=9, padx=(0, 22), **grade)

        rotulo("Cliente", 0)
        self.cb_cliente = ttk.Combobox(f, state="readonly", width=46)
        self.cb_cliente.grid(row=0, column=1, sticky="w")
        rotulo("Profissional", 1)
        self.cb_prof = ttk.Combobox(f, state="readonly", width=46)
        self.cb_prof.grid(row=1, column=1, sticky="w")
        rotulo("Data (AAAA-MM-DD)", 2)
        self.v_nova_data = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(f, textvariable=self.v_nova_data, width=18).grid(row=2, column=1, sticky="w")
        rotulo("Horário (HH:MM)", 3)
        self.v_hora = tk.StringVar(value="09:00")
        ttk.Entry(f, textvariable=self.v_hora, width=18).grid(row=3, column=1, sticky="w")
        rotulo("Observações", 4)
        self.v_obs = tk.StringVar()
        ttk.Entry(f, textvariable=self.v_obs, width=49).grid(row=4, column=1, sticky="w")
        rotulo("Serviços", 5)
        self.lista_serv = tk.Listbox(f, selectmode="multiple", exportselection=False, height=6,
                                     width=52, font=F["txt"], bg="white", fg=TEXTO,
                                     selectbackground=BLUSH2, selectforeground=TEXTO,
                                     relief="flat", highlightthickness=1,
                                     highlightbackground=BORDA, activestyle="none")
        self.lista_serv.grid(row=5, column=1, sticky="w")
        tk.Label(f, text="Selecione um ou mais serviços", bg="white", fg=CINZA,
                 font=F["peq"]).grid(row=6, column=1, sticky="w", pady=(2, 0))
        Pilula(f, "Marcar atendimento", self.marcar, largura=230, fundo="white").grid(
            row=7, column=1, sticky="w", pady=(18, 0))

    def carregar_listas(self):
        self.mapa_clientes = {f"{c[0]} - {c[1]}": c[0] for c in self.banco.clientes()}
        self.mapa_profissionais = {
            f"{p[0]} - {p[1]} ({fmt(p[2])})": p[0] for p in self.banco.profissionais()}
        self.cb_cliente["values"] = list(self.mapa_clientes)
        self.cb_prof["values"] = list(self.mapa_profissionais)
        self.lista_serv.delete(0, "end")
        self.ids_servicos = []
        for cod, nome, valor in self.banco.servicos():
            self.lista_serv.insert("end", f"{nome}  (R$ {valor:.2f})")
            self.ids_servicos.append(cod)

    @tratar
    def marcar(self):
        cliente = self.mapa_clientes.get(self.cb_cliente.get())
        prof = self.mapa_profissionais.get(self.cb_prof.get())
        if cliente is None:
            raise ValueError("Escolha a cliente.")
        if prof is None:
            raise ValueError("Escolha a profissional.")
        data = ler_data(self.v_nova_data.get())
        hora = ler_hora(self.v_hora.get())
        sel = self.lista_serv.curselection()
        if not sel:
            raise ValueError("Escolha ao menos um serviço.")
        servicos = [self.ids_servicos[i] for i in sel]

        novo = self.banco.marcar(data, hora, self.v_obs.get().strip() or None,
                                 prof, cliente, servicos)
        messagebox.showinfo("Atendimento marcado",
                            f"Atendimento {novo} marcado. Total: R$ {self.banco.total(novo):.2f}")
        self.lista_serv.selection_clear(0, "end")
        self.v_obs.set("")
        self.recarregar()

    # ==================================================================
    # Clientes
    # ==================================================================
    def montar_clientes(self):
        pg = self.paginas["clientes"]
        self.cabecalho(pg, "Quem a gente cuida", "Clientes")
        corpo = tk.Frame(pg, bg=PAGINA)
        corpo.pack(fill="both", expand=True, padx=48, pady=(0, 14))

        form = self.cartao(corpo, side="right", fill="y", padx=(16, 0))
        card = tk.Frame(corpo, bg="white", highlightthickness=1, highlightbackground=BORDA)
        card.pack(side="left", fill="both", expand=True)
        colunas = [("cod", "Cód.", 50), ("nome", "Nome", 190), ("nasc", "Nascimento", 110),
                   ("email", "E-mail", 200), ("tel", "Telefone", 130)]
        self.tree_clientes = self.criar_tree(card, colunas, altura=14)
        self.tree_clientes.bind("<<TreeviewSelect>>", self.ao_selecionar_cliente)

        interno = tk.Frame(form, bg="white")
        interno.pack(padx=22, pady=18)
        self.v_nome, self.v_nasc = tk.StringVar(), tk.StringVar()
        self.v_email, self.v_tel = tk.StringVar(), tk.StringVar()
        campos = [("Nome", self.v_nome), ("Nascimento (AAAA-MM-DD)", self.v_nasc),
                  ("E-mail", self.v_email), ("Telefone", self.v_tel)]
        for i, (rotulo, var) in enumerate(campos):
            ttk.Label(interno, text=rotulo, style="Neg.Card.TLabel").grid(
                row=i * 2, column=0, sticky="w", pady=(8, 2))
            ttk.Entry(interno, textvariable=var, width=30).grid(row=i * 2 + 1, column=0)
        Pilula(interno, "Cadastrar nova", self.cadastrar_cliente, largura=250, fundo="white").grid(
            row=8, column=0, pady=(18, 6))
        pilula_suave(interno, "Salvar alterações", self.salvar_cliente, largura=250,
                     fundo="white").grid(row=9, column=0, pady=4)
        pilula_suave(interno, "Remover", self.remover_cliente, largura=250,
                     fundo="white").grid(row=10, column=0, pady=4)
        pilula_suave(interno, "Limpar formulário", self.limpar_form, largura=250,
                     fundo="white").grid(row=11, column=0, pady=4)

    def listar_clientes(self):
        self.preencher(self.tree_clientes, self.banco.clientes())

    def limpar_form(self):
        self.cliente_sel = None
        for var in (self.v_nome, self.v_nasc, self.v_email, self.v_tel):
            var.set("")
        self.tree_clientes.selection_remove(self.tree_clientes.selection())

    def ao_selecionar_cliente(self, _evento=None):
        sel = self.tree_clientes.selection()
        if not sel:
            return
        v = self.tree_clientes.item(sel[0])["values"]
        self.cliente_sel = int(v[0])
        for var, valor in zip((self.v_nome, self.v_nasc, self.v_email, self.v_tel), v[1:]):
            var.set("" if valor is None else str(valor))

    def dados_form(self):
        nome = self.v_nome.get().strip()
        if not nome:
            raise ValueError("Informe o nome da cliente.")
        nasc = self.v_nasc.get().strip()
        nasc = ler_data(nasc) if nasc else None
        return nome, nasc, self.v_email.get().strip() or None, self.v_tel.get().strip() or None

    @tratar
    def cadastrar_cliente(self):
        self.banco.inserir_cliente(*self.dados_form())
        self.limpar_form()
        self.recarregar()

    @tratar
    def salvar_cliente(self):
        if self.cliente_sel is None:
            raise ValueError("Selecione uma cliente na lista para alterar.")
        self.banco.atualizar_cliente(self.cliente_sel, *self.dados_form())
        self.limpar_form()
        self.recarregar()

    @tratar
    def remover_cliente(self):
        if self.cliente_sel is None:
            raise ValueError("Selecione uma cliente na lista para remover.")
        if messagebox.askyesno("Remover", "Remover esta cliente?"):
            self.banco.remover_cliente(self.cliente_sel)
            self.limpar_form()
            self.recarregar()

    # ==================================================================
    # Pendências e receita
    # ==================================================================
    def montar_pendencias(self):
        pg = self.paginas["pendencias"]
        self.cabecalho(pg, "Financeiro", "Pendências e receita")
        corpo = tk.Frame(pg, bg=PAGINA)
        corpo.pack(fill="both", expand=True, padx=48, pady=(0, 14))

        esq = tk.Frame(corpo, bg=PAGINA)
        esq.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(esq, text="Quem ainda precisa pagar", bg=PAGINA, fg=TEXTO,
                 font=F["sub"]).pack(anchor="w", pady=(0, 6))
        c1 = self.cartao(esq, fill="both", expand=True)
        self.tree_pend = self.criar_tree(c1, [
            ("cod", "Cód.", 50), ("data", "Data", 100), ("cliente", "Cliente", 160),
            ("total", "Total (R$)", 100), ("pag", "Pagamento", 135)], altura=11)

        dire = tk.Frame(corpo, bg=PAGINA)
        dire.pack(side="right", fill="both", expand=True, padx=(10, 0))
        tk.Label(dire, text="Receita por profissional", bg=PAGINA, fg=TEXTO,
                 font=F["sub"]).pack(anchor="w", pady=(0, 6))
        c2 = self.cartao(dire, fill="both", expand=True)
        self.tree_rec = self.criar_tree(c2, [
            ("prof", "Profissional", 170), ("qtd", "Atendimentos", 125),
            ("receita", "Receita (R$)", 115)], altura=11)
        tk.Label(dire, text="Só atendimentos concluídos entram na receita.", bg=PAGINA,
                 fg=CINZA, font=F["peq"]).pack(anchor="w", pady=(6, 0))

    def atualizar_pendencias(self):
        self.preencher(self.tree_pend, self.banco.pendencias())
        self.preencher(self.tree_rec, self.banco.receita())


def main():
    raiz = tk.Tk()
    raiz.withdraw()
    definir_fontes()
    try:
        conexao = conectar(raiz)
    except mysql.connector.Error as erro:
        messagebox.showerror("Não foi possível conectar",
                             f"{erro.msg}\n\nConfira a senha, o usuário e a porta (DB_PORT).")
        return
    raiz.deiconify()
    App(raiz, Banco(conexao))
    raiz.mainloop()
    conexao.close()


if __name__ == "__main__":
    main()