import streamlit as st
import psycopg2
import pandas as pd
import plotly.express as px
from datetime import date

# Configuração da página
st.set_page_config(page_title="FinFam", page_icon="💰", layout="centered")

# Conexão com o banco de dados Supabase
def get_connection():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

# Função para validar login com PIN
def autenticar_usuario(pin_digitado):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM usuarios WHERE pin = %s", (pin_digitado,))
    usuario = cur.fetchone()
    cur.close()
    conn.close()
    return usuario

# Função para formatar valores no padrão moeda brasileiro (R$)
def formatar_moeda(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

# Controle de sessão
if "usuario" not in st.session_state:
    st.session_state.usuario = None

# TELA DE LOGIN
if st.session_state.usuario is None:
    st.title("💰 Finanças da Família")
    st.write("Digite seu PIN de acesso para entrar:")
    pin = st.text_input("PIN", type="password", max_chars=10)
    if st.button("Entrar", use_container_width=True):
        user = autenticar_usuario(pin)
        if user:
            st.session_state.usuario = {"id": user[0], "nome": user[1]}
            st.rerun()
        else:
            st.error("PIN incorreto. Tente novamente.")
    st.stop()

# USUÁRIO LOGADO
usuario_id = st.session_state.usuario["id"]
usuario_nome = st.session_state.usuario["nome"]

col_topo1, col_topo2 = st.columns([8, 2])
col_topo1.title(f"Olá, {usuario_nome} 👋")
if col_topo2.button("Sair"):
    st.session_state.usuario = None
    st.rerun()

# ABAS DO APLICATIVO
aba_lancar, aba_resumo, aba_historico, aba_registros = st.tabs(
    ["➕ Lançar", "📊 Resumo", "📋 Histórico", "📑 Todos os Registros"]
)

# ABA 1: NOVO LANÇAMENTO
with aba_lancar:
    st.subheader("Novo Registro")
    # Tipo e Natureza fora do formulário para atualizar as categorias instantaneamente
    col_r1, col_r2 = st.columns(2)
    tipo = col_r1.radio("Tipo", ["Despesa", "Receita"], horizontal=True)
    natureza = col_r2.radio("Natureza", ["Variável", "Fixo"], horizontal=True)

    categorias_despesa = [
        "Alimentação",
        "Cartão de Crédito",
        "Moradia",
        "Transporte",
        "Saúde",
        "Lazer",
        "Contas",
        "Compras",
        "Educação",
        "Outros",
    ]
    categorias_receita = ["Salário", "Renda Extra", "Investimentos", "Outros"]
    categorias = categorias_despesa if tipo == "Despesa" else categorias_receita

    with st.form("form_transacao", clear_on_submit=True):
        valor = st.number_input("Valor (R$)", min_value=0.01, format="%.2f", step=10.0)
        categoria = st.selectbox("Categoria", categorias)
        descricao = st.text_input(
            "Descrição (opcional)", placeholder="Ex: Supermercado, Conta de luz..."
        )
        data_lancamento = st.date_input("Data", value=date.today())
        submitted = st.form_submit_button(
            "Salvar Lançamento", use_container_width=True, type="primary"
        )

        if submitted:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO transacoes (data, tipo, natureza, categoria, descricao, valor, usuario_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (data_lancamento, tipo, natureza, categoria, descricao, valor, usuario_id),
            )
            conn.commit()
            cur.close()
            conn.close()
            st.success(f"{tipo} ({natureza}) de R$ {valor:.2f} salva com sucesso!")

# Carrega dados do banco para as abas de Resumo, Histórico e Registros
conn = get_connection()
query = """
    SELECT t.id, t.data, t.tipo, COALESCE(t.natureza, 'Variável') as natureza, t.categoria, t.descricao, t.valor, u.nome as responsavel
    FROM transacoes t
    JOIN usuarios u ON t.usuario_id = u.id
    ORDER BY t.data DESC, t.id DESC
"""
df = pd.read_sql(query, conn)
conn.close()

# ABA 2: RESUMO E GRÁFICOS
with aba_resumo:
    if df.empty:
        st.info("Nenhum lançamento registrado ainda.")
    else:
        df["data"] = pd.to_datetime(df["data"])
        hoje = date.today()
        col_m, col_a = st.columns(2)
        mes_sel = col_m.selectbox("Mês", range(1, 13), index=hoje.month - 1)
        ano_sel = col_a.number_input("Ano", value=hoje.year, step=1, format="%d")

        # Data limite do mês anterior ao selecionado (ex.: se mês = 12/2026 -> até 2026-12-01 exclusivo)
        inicio_mes_atual = pd.Timestamp(year=int(ano_sel), month=int(mes_sel), day=1)

        # Transações anteriores ao mês selecionado (ex.: até o final de novembro)
        df_anteriores = df[df["data"] < inicio_mes_atual]
        rec_ant = df_anteriores[df_anteriores["tipo"] == "Receita"]["valor"].sum()
        desp_ant = df_anteriores[df_anteriores["tipo"] == "Despesa"]["valor"].sum()
        saldo_anterior = rec_ant - desp_ant

        # Transações apenas do mês selecionado (ex.: dezembro)
        df_mes = df[(df["data"].dt.month == mes_sel) & (df["data"].dt.year == ano_sel)]
        receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
        despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()

        # Saldo final do mês = saldo anterior + resultado do mês atual
        saldo_final = saldo_anterior + (receitas - despesas)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Saldo Anterior", f"R$ {saldo_anterior:,.2f}")
        c2.metric("Receitas", f"R$ {receitas:,.2f}")
        c3.metric("Despesas", f"R$ {despesas:,.2f}")
        c4.metric("Saldo Final", f"R$ {saldo_final:,.2f}", delta=f"R$ {(receitas - despesas):,.2f} no mês")

        st.divider()
        df_despesas = df_mes[df_mes["tipo"] == "Despesa"]
        if not df_despesas.empty:
            st.subheader("Despesas por Categoria")
            fig = px.pie(df_despesas, values="valor", names="categoria", hole=0.4)
            fig.update_layout(margin=dict(t=20, b=20, l=20, r=20))
            st.plotly_chart(fig, use_container_width=True)

# ABA 3: HISTÓRICO E EXCLUSÃO
with aba_historico:
    if df.empty:
        st.info("Nenhum lançamento registrado ainda.")
    else:
        st.subheader("Últimos Lançamentos")
        for _, row in df.head(30).iterrows():
            icone = "🔴" if row["tipo"] == "Despesa" else "🟢"
            data_fmt = pd.to_datetime(row["data"]).strftime("%d/%m/%Y")
            desc = f" - {row['descricao']}" if row["descricao"] else ""

            col_info, col_del = st.columns([8, 2])
            col_info.markdown(
                f"{icone} **{row['categoria']}** `[{row['natureza']}]`{desc}  \n"
                f"R$ {row['valor']:.2f} • *{data_fmt} ({row['responsavel']})*"
            )
            if col_del.button("🗑️", key=f"del_{row['id']}", help="Excluir registro"):
                conn = get_connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM transacoes WHERE id = %s", (int(row["id"]),))
                conn.commit()
                cur.close()
                conn.close()
                st.rerun()
            st.divider()

# ABA 4: TODOS OS REGISTROS COM FILTRO POR DATA E CATEGORIA
with aba_registros:
    st.subheader("📑 Todos os Registros com Filtro")
    if df.empty:
        st.info("Nenhum lançamento registrado ainda.")
    else:
        df["data"] = pd.to_datetime(df["data"])
        hoje = date.today()

        # Filtro de Mês e Ano
        col_m_reg, col_a_reg = st.columns(2)
        mes_reg = col_m_reg.selectbox("Mês", range(1, 13), index=hoje.month - 1, key="mes_reg")
        ano_reg = col_a_reg.number_input("Ano", value=hoje.year, step=1, key="ano_reg")

        # Filtra primeiramente pelo mês e ano selecionados
        df_periodo = df[(df["data"].dt.month == mes_reg) & (df["data"].dt.year == ano_reg)]

        # Extrai categorias únicas presentes no período selecionado
        categorias_disponiveis = sorted(df_periodo["categoria"].dropna().unique().tolist())

        # Filtro de seleção múltipla por categoria
        categorias_selecionadas = st.multiselect(
            "Filtrar por Categoria:",
            options=categorias_disponiveis,
            default=categorias_disponiveis,
        )

        # Filtra o DataFrame pelas categorias escolhidas
        df_filtrado = df_periodo[df_periodo["categoria"].isin(categorias_selecionadas)]
        st.caption(f"Exibindo **{len(df_filtrado)}** de **{len(df_periodo)}** registros no período.")

        if df_filtrado.empty:
            st.info("Nenhum lançamento encontrado para os filtros selecionados.")
        else:
            # Calcula a soma total antes de formatar como texto
            total_valor = df_filtrado["valor"].sum()

            # Prepara a tabela apenas com as colunas desejadas
            df_display = df_filtrado[["data", "tipo", "categoria", "descricao", "valor"]].copy()
            df_display["data"] = df_display["data"].dt.strftime("%d/%m/%Y")
            df_display["valor"] = df_display["valor"].apply(formatar_moeda)

            # Cria e adiciona a última linha com o TOTAL
            linha_total = pd.DataFrame([{
                "data": "TOTAL",
                "tipo": "",
                "categoria": "",
                "descricao": "",
                "valor": formatar_moeda(total_valor),
            }])
            df_display = pd.concat([df_display, linha_total], ignore_index=True)

            # Exibe a tabela final
            st.dataframe(
                df_display,
                use_container_width=True,
                hide_index=True,
            )
