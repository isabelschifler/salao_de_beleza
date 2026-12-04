"""
interface_salao.py - Interface gráfica (Tkinter) do banco salao_beleza, em estilo elegante e moderno.
Tudo em um arquivo só.

Telas (menu lateral):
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
# Visual: rosa e branco. Menu lateral claro, cartões brancos e
# títulos em fonte serifada, para um ar delicado e sofisticado.
# ======================================================================
BG = "#FDF1F4"            # fundo (rosa clarinho)
CARD = "#FFFFFF"
INK = "#3B1F2B"           # texto (ameixa escuro)
LADO_BG = "#FFFFFF"       # menu lateral branco
LADO_HOVER = "#FDF1F4"
LADO_TXT = "#8A6F78"
ACENTO = "#D9577F"        # rosa (botões, destaques, página ativa)
ACENTO_ESC = "#C2406C"
ACENTO_SUAVE = "#FBE3EA"
OURO = "#E39AB2"          # rosa claro (detalhes)
MUDO = "#9A7C88"          # textos secundários
LINHA = "#F3D9E1"
CABECALHO_TAB = "#FFF8FA"

BADGES = {  # texto: (fundo, letra)
    "Pago": ("#E3F2E8", "#2F7A4D"), "Concluído": ("#E3F2E8", "#2F7A4D"),
    "Pendente": ("#FDE4EC", "#C2406C"), "Sem pagamento": ("#FDE4EC", "#C2406C"),
    "Agendado": ("#EEE9FA", "#5B4A9C"), "Cancelado": ("#F1ECEE", "#8A7580"),
}
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

F = {}  # fontes, definidas por definir_fontes()


def definir_fontes():
    from tkinter import font as tkfont
    disponiveis = set(tkfont.families())

    def escolher(opcoes, padrao):
        return next((o for o in opcoes if o in disponiveis), padrao)

    sans = escolher(["Segoe UI", "Calibri", "Helvetica", "DejaVu Sans"], "TkDefaultFont")
    serif = escolher(["Georgia", "Cambria", "Playfair Display", "DejaVu Serif"], "serif")
    F.update(
        sans=sans, serif=serif,
        txt=(sans, 10), neg=(sans, 10, "bold"), peq=(sans, 9), mini=(sans, 8, "bold"),
        marca=(serif, 26, "bold"), tit=(serif, 26, "bold"), sub=(serif, 14, "bold"),
        kpi=(serif, 22, "bold"), hora=(serif, 18, "bold"),
    )


def data_extenso(d):
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def retangulo_arredondado(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


class Botao(tk.Canvas):
    """Botão arredondado. Estilos: primario (grafite), acento (rosé), contorno."""
    ESTILOS = {  # (fundo, letra, fundo ao passar o mouse, borda)
        "primario": (ACENTO, "white", ACENTO_ESC, ACENTO),
        "acento": (ACENTO, "white", ACENTO_ESC, ACENTO),
        "contorno": (CARD, ACENTO_ESC, ACENTO_SUAVE, LINHA),
    }

    def __init__(self, pai, texto, comando, estilo="primario", largura=180, altura=40, fundo=BG):
        cor, fg, hover, borda = self.ESTILOS[estilo]
        super().__init__(pai, width=largura, height=altura, bg=fundo,
                         highlightthickness=0, cursor="hand2")
        self.forma = retangulo_arredondado(self, 1, 1, largura - 1, altura - 1, 10,
                                           fill=cor, outline=borda)
        self.create_text(largura / 2, altura / 2, text=texto, fill=fg, font=F["neg"])
        self.bind("<Enter>", lambda e: self.itemconfig(self.forma, fill=hover))
        self.bind("<Leave>", lambda e: self.itemconfig(self.forma, fill=cor))
        self.bind("<Button-1>", lambda e: comando())


def selo(pai, texto, fundo_pai=CARD):
    """Etiqueta arredondada de status (Pago, Pendente...)."""
    fundo, letra = BADGES.get(texto, ("#EFEAE5", MUDO))
    c = tk.Canvas(pai, width=112, height=24, bg=fundo_pai, highlightthickness=0)
    retangulo_arredondado(c, 1, 1, 111, 23, 11, fill=fundo, outline=fundo)
    c.create_text(56, 12, text=texto, fill=letra, font=F["mini"])
    return c


def aplicar_estilos(raiz):
    raiz.configure(bg=BG)
    e = ttk.Style()
    e.theme_use("clam")
    e.configure(".", background=BG, foreground=INK, font=F["txt"], bordercolor=LINHA,
                focuscolor=BG)
    e.configure("TFrame", background=BG)
    e.configure("TLabel", background=BG, foreground=INK)
    e.configure("Card.TLabel", background=CARD, foreground=INK)
    e.configure("Rotulo.TLabel", background=CARD, foreground=MUDO, font=F["mini"])
    e.configure("TEntry", fieldbackground=CARD, foreground=INK, padding=8,
                bordercolor=LINHA, lightcolor=LINHA, darkcolor=LINHA)
    e.map("TEntry", bordercolor=[("focus", ACENTO)], lightcolor=[("focus", ACENTO)],
          darkcolor=[("focus", ACENTO)])
    e.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=INK,
                padding=8, arrowcolor=ACENTO, bordercolor=LINHA, lightcolor=LINHA,
                darkcolor=LINHA)
    e.map("TCombobox", fieldbackground=[("readonly", CARD)],
          bordercolor=[("focus", ACENTO)])
    raiz.option_add("*TCombobox*Listbox.background", CARD)
    raiz.option_add("*TCombobox*Listbox.foreground", INK)
    raiz.option_add("*TCombobox*Listbox.selectBackground", ACENTO_SUAVE)
    raiz.option_add("*TCombobox*Listbox.selectForeground", INK)
    e.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # sem borda
    e.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK,
                rowheight=40, borderwidth=0, font=F["txt"])
    e.map("Treeview", background=[("selected", ACENTO_SUAVE)],
          foreground=[("selected", INK)])
    e.configure("Treeview.Heading", background=CABECALHO_TAB, foreground=MUDO,
                font=F["mini"], padding=(10, 12), relief="flat", borderwidth=0)
    e.map("Treeview.Heading", background=[("active", CABECALHO_TAB)])
    e.configure("Vertical.TScrollbar", background=LINHA, troughcolor=CARD,
                bordercolor=CARD, lightcolor=LINHA, darkcolor=LINHA,
                arrowcolor=MUDO, arrowsize=12)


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
        self.ativa = None

        raiz.title("Salão de Beleza")
        raiz.geometry("1320x740")
        raiz.minsize(1200, 680)
        aplicar_estilos(raiz)

        # ---- menu lateral ----
        lado = tk.Frame(raiz, bg=LADO_BG, width=250)
        lado.pack(side="left", fill="y")
        lado.pack_propagate(False)
        tk.Frame(raiz, bg=LINHA, width=1).pack(side="left", fill="y")
        tk.Label(lado, text="Salão", bg=LADO_BG, fg=ACENTO, font=F["marca"]).pack(
            anchor="w", padx=32, pady=(38, 0))
        tk.Label(lado, text="B E L E Z A   &   C U I D A D O", bg=LADO_BG, fg=OURO,
                 font=(F["sans"], 7)).pack(anchor="w", padx=32, pady=(2, 0))
        tk.Frame(lado, bg=LINHA, height=1).pack(fill="x", padx=32, pady=30)
        self.nav_itens = {}
        for chave, rotulo in self.PAGINAS:
            self.criar_item_menu(lado, chave, rotulo)
        tk.Label(lado, text="Projeto de Banco de Dados", bg=LADO_BG, fg=MUDO,
                 font=F["peq"]).pack(side="bottom", anchor="w", padx=32, pady=24)

        # ---- área das páginas ----
        self.area = tk.Frame(raiz, bg=BG)
        self.area.pack(side="right", fill="both", expand=True)
        self.paginas = {k: tk.Frame(self.area, bg=BG) for k, _ in self.PAGINAS}

        self.montar_inicio()
        self.montar_agenda()
        self.montar_novo()
        self.montar_clientes()
        self.montar_pendencias()
        self.recarregar()
        self.mostrar("inicio")

    # ---------- navegação ----------
    def criar_item_menu(self, lado, chave, rotulo):
        quadro = tk.Frame(lado, bg=LADO_BG, cursor="hand2")
        quadro.pack(fill="x", pady=1)
        barra = tk.Frame(quadro, bg=LADO_BG, width=3)
        barra.pack(side="left", fill="y")
        lbl = tk.Label(quadro, text=rotulo, bg=LADO_BG, fg=LADO_TXT, font=F["neg"],
                       anchor="w", padx=29, pady=13)
        lbl.pack(side="left", fill="x", expand=True)
        for w in (quadro, lbl):
            w.bind("<Button-1>", lambda e, k=chave: self.mostrar(k))
            w.bind("<Enter>", lambda e, k=chave: self.pintar_item(k, passando=True))
            w.bind("<Leave>", lambda e, k=chave: self.pintar_item(k, passando=False))
        self.nav_itens[chave] = (quadro, barra, lbl)

    def pintar_item(self, chave, passando=False):
        quadro, barra, lbl = self.nav_itens[chave]
        ativo = chave == self.ativa
        fundo = ACENTO_SUAVE if ativo else (LADO_HOVER if passando else LADO_BG)
        quadro.config(bg=fundo)
        lbl.config(bg=fundo, fg=ACENTO_ESC if ativo else LADO_TXT)
        barra.config(bg=ACENTO if ativo else fundo)

    def mostrar(self, chave):
        self.ativa = chave
        for quadro in self.paginas.values():
            quadro.pack_forget()
        self.paginas[chave].pack(fill="both", expand=True, padx=40)
        for k in self.nav_itens:
            self.pintar_item(k)
        if chave == "inicio":
            self.atualizar_inicio()

    # ---------- auxiliares de layout ----------
    def cabecalho(self, pai, titulo, subtitulo):
        """Título da página. Devolve o quadro da direita (para botões)."""
        topo = tk.Frame(pai, bg=BG)
        topo.pack(fill="x", pady=(30, 18))
        esq = tk.Frame(topo, bg=BG)
        esq.pack(side="left")
        tk.Label(esq, text=titulo, bg=BG, fg=INK, font=F["tit"]).pack(anchor="w")
        tk.Label(esq, text=subtitulo, bg=BG, fg=MUDO, font=F["txt"]).pack(anchor="w", pady=(2, 0))
        direita = tk.Frame(topo, bg=BG)
        direita.pack(side="right")
        return direita

    def cartao(self, pai, **pack):
        c = tk.Frame(pai, bg=CARD, highlightthickness=1, highlightbackground=LINHA)
        c.pack(**pack)
        return c

    def criar_tree(self, pai, colunas, altura=10):
        quadro = tk.Frame(pai, bg=CARD)
        quadro.pack(fill="both", expand=True, padx=6, pady=6)
        tree = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings",
                            height=altura, selectmode="browse")
        tree.tag_configure("impar", background="#FFFAFB")
        for ident, titulo, largura in colunas:
            tree.heading(ident, text=titulo.upper(), anchor="w")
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
    # Início
    # ==================================================================
    def montar_inicio(self):
        pg = self.paginas["inicio"]
        direita = self.cabecalho(pg, "Visão geral", data_extenso(date.today()))
        Botao(direita, "+  Novo atendimento", lambda: self.mostrar("novo"), "primario",
              largura=210, fundo=BG).pack()

        # indicadores
        faixa = tk.Frame(pg, bg=BG)
        faixa.pack(fill="x")
        self.kpis = {}
        itens = [("agendados", "AGENDADOS"), ("receber", "A RECEBER"),
                 ("clientes", "CLIENTES"), ("receita", "RECEITA")]
        for i, (chave, titulo) in enumerate(itens):
            faixa.columnconfigure(i, weight=1, uniform="kpi")
            c = tk.Frame(faixa, bg=CARD, highlightthickness=1, highlightbackground=LINHA)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0 if i == 3 else 8))
            tk.Label(c, text=titulo, bg=CARD, fg=MUDO, font=F["mini"]).pack(
                anchor="w", padx=20, pady=(18, 0))
            valor = tk.Label(c, text="", bg=CARD, fg=INK, font=F["kpi"])
            valor.pack(anchor="w", padx=20, pady=(2, 0))
            sub = tk.Label(c, text="", bg=CARD, fg=MUDO, font=F["peq"])
            sub.pack(anchor="w", padx=20, pady=(0, 16))
            self.kpis[chave] = (valor, sub)

        corpo = tk.Frame(pg, bg=BG)
        corpo.pack(fill="both", expand=True, pady=(18, 24))

        # próximos atendimentos
        esq = self.cartao(corpo, side="left", fill="both", expand=True)
        topo = tk.Frame(esq, bg=CARD)
        topo.pack(fill="x", padx=22, pady=(18, 8))
        tk.Label(topo, text="Próximos atendimentos", bg=CARD, fg=INK, font=F["sub"]).pack(side="left")
        ver = tk.Label(topo, text="Ver agenda  →", bg=CARD, fg=ACENTO, font=F["neg"], cursor="hand2")
        ver.pack(side="right")
        ver.bind("<Button-1>", lambda e: self.mostrar("agenda"))
        self.lista_prox = tk.Frame(esq, bg=CARD)
        self.lista_prox.pack(fill="both", expand=True)

        # receita por profissional
        dire = self.cartao(corpo, side="right", fill="y", padx=(16, 0))
        tk.Label(dire, text="Receita por profissional", bg=CARD, fg=INK, font=F["sub"]).pack(
            anchor="w", padx=22, pady=(18, 0))
        tk.Label(dire, text="Atendimentos concluídos", bg=CARD, fg=MUDO, font=F["peq"]).pack(
            anchor="w", padx=22, pady=(0, 6))
        self.barras = tk.Canvas(dire, width=300, height=120, bg=CARD, highlightthickness=0)
        self.barras.pack(padx=22, pady=(4, 18))

    def atualizar_inicio(self):
        agenda = self.banco.agenda()
        agendados = [a for a in agenda if a[7] == "Agendado"]
        pend = self.banco.pendencias()
        a_receber = sum(p[3] for p in pend)
        rec = self.banco.receita()
        receita = sum(r[2] for r in rec)
        dados = {
            "agendados": (str(len(agendados)), "atendimentos marcados"),
            "receber": (f"R$ {a_receber:.2f}", f"{len(pend)} pendências"),
            "clientes": (str(len(self.banco.clientes())), "cadastradas"),
            "receita": (f"R$ {receita:.2f}", "atendimentos concluídos"),
        }
        for chave, (valor, sub) in dados.items():
            self.kpis[chave][0].config(text=valor)
            self.kpis[chave][1].config(text=sub)

        for filho in self.lista_prox.winfo_children():
            filho.destroy()
        if not agendados:
            tk.Label(self.lista_prox, text="Nenhum atendimento agendado por enquanto.",
                     bg=CARD, fg=MUDO, font=F["txt"]).pack(pady=30)
        for ag in agendados[:4]:
            self.linha_atendimento(self.lista_prox, ag)
        self.desenhar_barras(rec)

    def linha_atendimento(self, pai, ag):
        cod, data, hora, cliente, prof, servicos, total, status, pag = ag
        tk.Frame(pai, bg=LINHA, height=1).pack(fill="x", padx=22)
        linha = tk.Frame(pai, bg=CARD)
        linha.pack(fill="x", padx=22, pady=11)
        quando = tk.Frame(linha, bg=CARD)
        quando.pack(side="left", padx=(0, 22))
        tk.Label(quando, text=fmt(hora), bg=CARD, fg=INK, font=F["hora"]).pack(anchor="w")
        tk.Label(quando, text=f"{fmt(data)[8:10]}/{fmt(data)[5:7]}", bg=CARD, fg=MUDO,
                 font=F["peq"]).pack(anchor="w")
        selo(linha, pag).pack(side="right")
        tk.Label(linha, text=f"R$ {fmt(total)}", bg=CARD, fg=INK, font=F["neg"]).pack(
            side="right", padx=18)
        meio = tk.Frame(linha, bg=CARD)
        meio.pack(side="left", fill="x", expand=True)
        tk.Label(meio, text=cliente, bg=CARD, fg=INK, font=F["neg"]).pack(anchor="w")
        tk.Label(meio, text=f"{servicos}  ·  {prof}", bg=CARD, fg=MUDO, font=F["peq"]).pack(anchor="w")

    def desenhar_barras(self, rec):
        c = self.barras
        c.delete("all")
        c.config(height=max(70, 58 * len(rec)))
        if not rec:
            c.create_text(0, 20, anchor="w", text="Sem receita ainda.", fill=MUDO, font=F["txt"])
            return
        maior = max(r[2] for r in rec) or 1
        for i, (nome, qtd, valor) in enumerate(rec):
            y = i * 58
            c.create_text(0, y + 12, anchor="w", text=nome, fill=INK, font=F["neg"])
            c.create_text(300, y + 12, anchor="e", text=f"R$ {fmt(valor)}", fill=INK, font=F["neg"])
            retangulo_arredondado(c, 0, y + 28, 300, y + 36, 4, fill=LINHA, outline=LINHA)
            largura = max(12, int(300 * float(valor) / float(maior)))
            retangulo_arredondado(c, 0, y + 28, largura, y + 36, 4, fill=ACENTO, outline=ACENTO)
            c.create_text(0, y + 48, anchor="w", text=f"{qtd} atendimento(s)", fill=MUDO, font=F["peq"])

    # ==================================================================
    # Agenda
    # ==================================================================
    def montar_agenda(self):
        pg = self.paginas["agenda"]
        direita = self.cabecalho(pg, "Agenda", "Todos os atendimentos do salão")
        Botao(direita, "Registrar pagamento", self.pagar, "primario", largura=200,
              fundo=BG).pack()

        filtro = tk.Frame(pg, bg=BG)
        filtro.pack(fill="x", pady=(0, 14))
        ttk.Label(filtro, text="Data (AAAA-MM-DD)").pack(side="left")
        self.v_data = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filtro, textvariable=self.v_data, width=13).pack(side="left", padx=12)
        Botao(filtro, "Buscar dia", self.buscar_dia, "contorno", largura=120, altura=36).pack(side="left")
        Botao(filtro, "Mostrar todos", self.mostrar_todos, "contorno", largura=140,
              altura=36).pack(side="left", padx=10)

        card = self.cartao(pg, fill="both", expand=True)
        colunas = [("cod", "Cód.", 48), ("data", "Data", 96), ("hora", "Horário", 76),
                   ("cliente", "Cliente", 120), ("prof", "Profissional", 120),
                   ("serv", "Serviços", 200), ("total", "Total", 74),
                   ("status", "Status", 88), ("pag", "Pagamento", 122)]
        self.tree_agenda = self.criar_tree(card, colunas, altura=9)
        self.tree_agenda.bind("<<TreeviewSelect>>", self.ao_selecionar_agendamento)

        self.lbl_total = tk.Label(pg, text="", bg=BG, fg=ACENTO_ESC, font=F["neg"])
        self.lbl_total.pack(anchor="w", pady=14)

    def listar_agenda(self, data=None):
        self.filtro_data = data
        self.preencher(self.tree_agenda, self.banco.agenda(data))
        self.lbl_total.config(text="Selecione um atendimento para ver o total.")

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
        janela.configure(bg=BG)
        janela.transient(self.raiz)
        janela.grab_set()
        escolha = tk.StringVar(value="Pix")
        resultado = {"valor": None}
        tk.Label(janela, text="Forma de pagamento", bg=BG, fg=INK, font=F["sub"]).pack(
            padx=36, pady=(24, 10))
        ttk.Combobox(janela, textvariable=escolha, values=["Pix", "Cartão", "Dinheiro"],
                     state="readonly", width=20).pack(padx=36)

        def confirmar():
            resultado["valor"] = escolha.get()
            janela.destroy()
        Botao(janela, "Confirmar", confirmar, "primario", largura=180).pack(pady=24)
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
        self.cabecalho(pg, "Novo atendimento", "Reserve um horário para a cliente")
        card = self.cartao(pg, anchor="nw")
        f = tk.Frame(card, bg=CARD)
        f.pack(padx=34, pady=28)
        self.mapa_clientes, self.mapa_profissionais, self.ids_servicos = {}, {}, []

        def campo(texto, linha):
            ttk.Label(f, text=texto.upper(), style="Rotulo.TLabel").grid(
                row=linha * 2, column=0, sticky="w", pady=(10, 4))

        campo("Cliente", 0)
        self.cb_cliente = ttk.Combobox(f, state="readonly", width=60)
        self.cb_cliente.grid(row=1, column=0, sticky="w", columnspan=2)
        campo("Profissional", 1)
        self.cb_prof = ttk.Combobox(f, state="readonly", width=60)
        self.cb_prof.grid(row=3, column=0, sticky="w", columnspan=2)

        ttk.Label(f, text="DATA (AAAA-MM-DD)", style="Rotulo.TLabel").grid(
            row=4, column=0, sticky="w", pady=(10, 4))
        ttk.Label(f, text="HORÁRIO (HH:MM)", style="Rotulo.TLabel").grid(
            row=4, column=1, sticky="w", pady=(10, 4), padx=(16, 0))
        self.v_nova_data = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(f, textvariable=self.v_nova_data, width=26).grid(row=5, column=0, sticky="w")
        self.v_hora = tk.StringVar(value="09:00")
        ttk.Entry(f, textvariable=self.v_hora, width=26).grid(row=5, column=1, sticky="w", padx=(16, 0))

        campo("Observações", 3)
        self.v_obs = tk.StringVar()
        ttk.Entry(f, textvariable=self.v_obs, width=65).grid(row=7, column=0, sticky="w", columnspan=2)

        campo("Serviços (selecione um ou mais)", 4)
        self.lista_serv = tk.Listbox(f, selectmode="multiple", exportselection=False, height=5,
                                     width=62, font=F["txt"], bg=CARD, fg=INK,
                                     selectbackground=ACENTO_SUAVE, selectforeground=INK,
                                     relief="flat", highlightthickness=1,
                                     highlightbackground=LINHA, highlightcolor=ACENTO,
                                     activestyle="none")
        self.lista_serv.grid(row=9, column=0, sticky="w", columnspan=2)
        Botao(f, "Marcar atendimento", self.marcar, "primario", largura=220, fundo=CARD).grid(
            row=10, column=0, sticky="w", pady=(22, 0), columnspan=2)

    def carregar_listas(self):
        self.mapa_clientes = {f"{c[0]} - {c[1]}": c[0] for c in self.banco.clientes()}
        self.mapa_profissionais = {
            f"{p[0]} - {p[1]} ({fmt(p[2])})": p[0] for p in self.banco.profissionais()}
        self.cb_cliente["values"] = list(self.mapa_clientes)
        self.cb_prof["values"] = list(self.mapa_profissionais)
        self.lista_serv.delete(0, "end")
        self.ids_servicos = []
        for cod, nome, valor in self.banco.servicos():
            self.lista_serv.insert("end", f"  {nome}   (R$ {valor:.2f})")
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
        self.cabecalho(pg, "Clientes", "Cadastro de quem passa pelo salão")
        corpo = tk.Frame(pg, bg=BG)
        corpo.pack(fill="both", expand=True, pady=(0, 24))

        form = self.cartao(corpo, side="right", fill="y", padx=(16, 0))
        card = tk.Frame(corpo, bg=CARD, highlightthickness=1, highlightbackground=LINHA)
        card.pack(side="left", fill="both", expand=True)
        colunas = [("cod", "Cód.", 44), ("nome", "Nome", 140), ("nasc", "Nascimento", 106),
                   ("email", "E-mail", 170), ("tel", "Telefone", 130)]
        self.tree_clientes = self.criar_tree(card, colunas, altura=12)
        self.tree_clientes.bind("<<TreeviewSelect>>", self.ao_selecionar_cliente)

        interno = tk.Frame(form, bg=CARD)
        interno.pack(padx=24, pady=20)
        self.v_nome, self.v_nasc = tk.StringVar(), tk.StringVar()
        self.v_email, self.v_tel = tk.StringVar(), tk.StringVar()
        campos = [("Nome", self.v_nome), ("Nascimento (AAAA-MM-DD)", self.v_nasc),
                  ("E-mail", self.v_email), ("Telefone", self.v_tel)]
        for i, (rotulo, var) in enumerate(campos):
            ttk.Label(interno, text=rotulo.upper(), style="Rotulo.TLabel").grid(
                row=i * 2, column=0, sticky="w", pady=(10, 4))
            ttk.Entry(interno, textvariable=var, width=30).grid(row=i * 2 + 1, column=0)
        Botao(interno, "Cadastrar nova", self.cadastrar_cliente, "primario", largura=250,
              fundo=CARD).grid(row=8, column=0, pady=(20, 6))
        Botao(interno, "Salvar alterações", self.salvar_cliente, "contorno", largura=250,
              fundo=CARD).grid(row=9, column=0, pady=4)
        Botao(interno, "Remover", self.remover_cliente, "contorno", largura=250,
              fundo=CARD).grid(row=10, column=0, pady=4)
        Botao(interno, "Limpar formulário", self.limpar_form, "contorno", largura=250,
              fundo=CARD).grid(row=11, column=0, pady=4)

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
        self.cabecalho(pg, "Pendências e receita", "Financeiro do salão")
        corpo = tk.Frame(pg, bg=BG)
        corpo.pack(fill="both", expand=True, pady=(0, 24))

        esq = tk.Frame(corpo, bg=BG)
        esq.pack(side="left", fill="both", expand=True, padx=(0, 8))
        tk.Label(esq, text="Quem ainda precisa pagar", bg=BG, fg=INK, font=F["sub"]).pack(
            anchor="w", pady=(0, 8))
        c1 = self.cartao(esq, fill="both", expand=True)
        self.tree_pend = self.criar_tree(c1, [
            ("cod", "Cód.", 46), ("data", "Data", 96), ("cliente", "Cliente", 140),
            ("total", "Total", 84), ("pag", "Pagamento", 122)], altura=10)

        dire = tk.Frame(corpo, bg=BG)
        dire.pack(side="right", fill="both", expand=True, padx=(8, 0))
        tk.Label(dire, text="Receita por profissional", bg=BG, fg=INK, font=F["sub"]).pack(
            anchor="w", pady=(0, 8))
        c2 = self.cartao(dire, fill="both", expand=True)
        self.tree_rec = self.criar_tree(c2, [
            ("prof", "Profissional", 160), ("qtd", "Atendimentos", 110),
            ("receita", "Receita (R$)", 110)], altura=10)
        tk.Label(dire, text="Só atendimentos concluídos entram na receita.", bg=BG,
                 fg=MUDO, font=F["peq"]).pack(anchor="w", pady=(8, 0))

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