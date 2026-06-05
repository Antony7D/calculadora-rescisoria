import streamlit as st
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
import math

# pip install python-dateutil
try:
    from dateutil.relativedelta import relativedelta
except ImportError:
    import subprocess, sys
    subprocess.run([sys.executable, "-m", "pip", "install", "python-dateutil"], capture_output=True)
    from dateutil.relativedelta import relativedelta

# ─────────────────────────────────────────────
# Configuração da página
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="Calculadora Rescisória",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .rubrica-card {
        background: #f8f9fa;
        border-left: 4px solid #1976d2;
        border-radius: 6px;
        padding: 10px 16px;
        margin: 6px 0;
    }
    .rubrica-card.desconto {
        border-left-color: #d32f2f;
    }
    .rubrica-card.total {
        border-left-color: #388e3c;
        background: #e8f5e9;
        font-weight: bold;
        font-size: 1.1em;
    }
    .legal-basis {
        font-size: 0.75em;
        color: #555;
        font-style: italic;
    }
    .section-title {
        font-size: 1.1em;
        font-weight: 700;
        color: #1976d2;
        margin-top: 16px;
        margin-bottom: 4px;
    }
    .warn-box {
        background: #fff8e1;
        border-left: 4px solid #ffa000;
        padding: 8px 14px;
        border-radius: 4px;
        font-size: 0.85em;
    }
    .info-box {
        background: #e3f2fd;
        border-left: 4px solid #1976d2;
        padding: 8px 14px;
        border-radius: 4px;
        font-size: 0.85em;
    }
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Constantes legais
# ─────────────────────────────────────────────
ALIQ_FGTS = 0.08          # 8% — Art. 15 Lei 8.036/1990
TETO_INSS_2024 = 7786.02  # Portaria MPS vigente 2024/2025
FAIXAS_INSS = [
    (2259.20, 0.075),
    (2689.50, 0.09),
    (4050.00, 0.12),
    (7786.02, 0.14),
]
DEDUCAO_DEPENDENTE = 189.59  # Tabela IRRF 2024
FAIXAS_IRRF = [
    (2259.20, 0.0,   0.00),
    (2826.65, 0.075, 169.44),
    (3751.05, 0.15,  381.44),
    (4664.68, 0.225, 662.77),
    (float("inf"), 0.275, 896.00),
]


# ─────────────────────────────────────────────
# Funções auxiliares de cálculo
# ─────────────────────────────────────────────

def calcular_tempo_servico(admissao: date, demissao: date):
    """Retorna (anos, meses, dias) entre admissão e demissão."""
    rd = relativedelta(demissao, admissao)
    return rd.years, rd.months, rd.days


def aviso_previo_dias(anos_servico: int) -> int:
    """
    Lei 12.506/2011:
    30 dias + 3 dias por ano completado acima de 1 ano, máx 90 dias.
    """
    if anos_servico < 1:
        return 30
    extra = min((anos_servico) * 3, 60)
    return 30 + extra


def calcular_inss(base: float) -> float:
    """Tabela progressiva INSS 2024 (Lei 12.546/2011 + Portaria MPS)."""
    if base <= 0:
        return 0.0
    inss = 0.0
    anterior = 0.0
    for teto, aliq in FAIXAS_INSS:
        faixa = min(base, teto) - anterior
        if faixa <= 0:
            break
        inss += faixa * aliq
        anterior = teto
        if base <= teto:
            break
    return round(min(inss, TETO_INSS_2024 * 0.14), 2)


def calcular_irrf(base_bruta: float, num_dependentes: int, inss: float) -> float:
    """Tabela progressiva IRRF (RIR/2018 + IN RFB 2.141/2023)."""
    base = base_bruta - inss - (num_dependentes * DEDUCAO_DEPENDENTE)
    if base <= 0:
        return 0.0
    for limite, aliq, deducao in FAIXAS_IRRF:
        if base <= limite:
            irrf = base * aliq - deducao
            return max(round(irrf, 2), 0.0)
    return 0.0


def proporcional(valor_mensal: float, meses: int, dias: int, aviso_trabalhado_dias: int = 0) -> float:
    """
    Calcula valor proporcional considerando meses completos + dias.
    aviso_trabalhado_dias é somado ao período para 13° e férias.
    """
    total_meses = meses + (1 if (dias + aviso_trabalhado_dias) >= 15 else 0)
    return round(valor_mensal / 12 * total_meses, 2)


def arredondar_meses_ferias(meses: int, dias: int) -> int:
    """Férias proporcionais: período >= 15 dias conta como mês cheio (Art. 146 CLT)."""
    return meses + (1 if dias >= 15 else 0)


def calcular_saldo_salario(salario: float, dias_trabalhados: int, dias_no_mes: int) -> float:
    return round(salario / dias_no_mes * dias_trabalhados, 2)


def calcular_fgts_periodo(remuneracao_bruta_total: float, aliq: float = ALIQ_FGTS) -> float:
    return round(remuneracao_bruta_total * aliq, 2)


# ─────────────────────────────────────────────
# Interface – Sidebar (inputs)
# ─────────────────────────────────────────────

st.sidebar.title("⚖️ Calculadora Rescisória")
st.sidebar.caption("Legislação trabalhista brasileira — CLT e legislação extravagante")

st.sidebar.markdown("---")
st.sidebar.markdown("### 📋 Dados do Contrato")

tipo_rescisao = st.sidebar.selectbox(
    "Modalidade de rescisão",
    [
        "Dispensa sem justa causa",
        "Dispensa com justa causa",
        "Pedido de demissão",
        "Acordo mútuo (Art. 484-A CLT)",
        "Rescisão indireta (Art. 483 CLT)",
        "Culpa recíproca (Súmula 14 TST)",
        "Término de contrato por prazo determinado",
    ],
)

admissao = st.sidebar.date_input("Data de admissão", value=date(2020, 1, 1), format="DD/MM/YYYY")
demissao = st.sidebar.date_input("Data de demissão / último dia", value=date.today(), format="DD/MM/YYYY")

if demissao <= admissao:
    st.sidebar.error("A data de demissão deve ser posterior à admissão.")
    st.stop()

st.sidebar.markdown("---")
st.sidebar.markdown("### 💰 Remuneração")

salario_base = st.sidebar.number_input("Salário base mensal (R$)", min_value=0.0, value=3000.0, step=100.0, format="%.2f")
outras_verbas = st.sidebar.number_input("Médias (horas extras, comissões, gorjetas) (R$/mês)", min_value=0.0, value=0.0, step=50.0, format="%.2f",
    help="Valores habituais que integram a remuneração para fins de rescisão.")
insalubridade = st.sidebar.number_input("Adicional de insalubridade/periculosidade (R$/mês)", min_value=0.0, value=0.0, step=50.0, format="%.2f")

remuneracao = salario_base + outras_verbas + insalubridade

st.sidebar.markdown("---")
st.sidebar.markdown("### 📅 Férias")

ferias_vencidas_periodos = st.sidebar.number_input("Períodos de férias vencidas não gozadas", min_value=0, max_value=2, value=0, step=1,
    help="Máximo 2 períodos podem estar pendentes (Art. 134 CLT + OJ 386 SDI-1).")
ferias_em_dobro = st.sidebar.checkbox("Férias em dobro por concessão fora do prazo? (Art. 137 CLT)", value=False)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🔔 Aviso Prévio")

anos_servico, meses_servico, dias_servico = calcular_tempo_servico(admissao, demissao)
ap_dias_legal = aviso_previo_dias(anos_servico)

aviso_situacao = st.sidebar.selectbox(
    "Situação do aviso prévio",
    [
        f"Indenizado pelo empregador ({ap_dias_legal} dias)",
        "Trabalhado (cumprido pelo empregado)",
        "Dispensado pelo empregador (sem desconto)",
        "Indenizado pelo empregado (desconto em pedido de demissão)",
        "Não aplicável (justa causa / término de prazo determinado)",
    ],
)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🏦 FGTS")

saldo_fgts_atual = st.sidebar.number_input("Saldo FGTS acumulado na conta (R$)", min_value=0.0, value=0.0, step=100.0, format="%.2f",
    help="Informe o saldo do extrato FGTS para calcular a multa corretamente.")

st.sidebar.markdown("---")
st.sidebar.markdown("### 👪 IRRF")

num_dependentes = st.sidebar.number_input("Número de dependentes (IRRF)", min_value=0, max_value=20, value=0, step=1)
calcular_irrf_flag = st.sidebar.checkbox("Calcular IRRF sobre verbas tributáveis?", value=True)

st.sidebar.markdown("---")
st.sidebar.markdown("### 📆 Mês da rescisão")

dias_no_mes_rescisao = st.sidebar.number_input("Dias no mês da rescisão", min_value=28, max_value=31, value=30, step=1)
dias_trabalhados_mes = st.sidebar.number_input("Dias efetivamente trabalhados no mês", min_value=0, max_value=31, value=int(demissao.day), step=1)


# ─────────────────────────────────────────────
# Lógica de cálculo por modalidade
# ─────────────────────────────────────────────

def calcular_rescisao():
    resultado = []

    # ── Flags por modalidade ──────────────────
    sem_justa = tipo_rescisao in [
        "Dispensa sem justa causa",
        "Acordo mútuo (Art. 484-A CLT)",
        "Rescisão indireta (Art. 483 CLT)",
        "Culpa recíproca (Súmula 14 TST)",
    ]
    com_justa = tipo_rescisao == "Dispensa com justa causa"
    pedido_demissao = tipo_rescisao == "Pedido de demissão"
    acordo_mutuo = tipo_rescisao == "Acordo mútuo (Art. 484-A CLT)"
    rescisao_indireta = tipo_rescisao == "Rescisão indireta (Art. 483 CLT)"
    culpa_reciproca = tipo_rescisao == "Culpa recíproca (Súmula 14 TST)"
    prazo_determinado = tipo_rescisao == "Término de contrato por prazo determinado"

    multa_fgts_pct = 0.0
    if tipo_rescisao == "Dispensa sem justa causa":
        multa_fgts_pct = 0.40
    elif rescisao_indireta:
        multa_fgts_pct = 0.40
    elif acordo_mutuo:
        multa_fgts_pct = 0.20
    elif culpa_reciproca:
        multa_fgts_pct = 0.20
    elif prazo_determinado:
        multa_fgts_pct = 0.40

    # ── Aviso prévio ─────────────────────────
    ap_indenizado_empregador = "Indenizado pelo empregador" in aviso_situacao
    ap_trabalhado = "Trabalhado" in aviso_situacao
    ap_dispensado = "Dispensado pelo empregador" in aviso_situacao
    ap_indenizado_empregado = "Indenizado pelo empregado" in aviso_situacao
    ap_nao_aplicavel = "Não aplicável" in aviso_situacao

    ap_valor = round(remuneracao / 30 * ap_dias_legal, 2) if not ap_nao_aplicavel else 0.0

    # ── Período de contagem de tempo ─────────
    # Para 13° e férias: aviso trabalhado conta no período
    ap_dias_para_proporcional = ap_dias_legal if (ap_indenizado_empregador or ap_dispensado) else 0

    # ── 1. Saldo de salário ───────────────────
    saldo_sal = calcular_saldo_salario(remuneracao, dias_trabalhados_mes, dias_no_mes_rescisao)
    resultado.append({
        "rubrica": "Saldo de salário",
        "valor": saldo_sal,
        "tipo": "provento",
        "base_legal": "Art. 477 CLT",
        "tributavel_inss": True,
        "tributavel_irrf": True,
        "obs": f"{dias_trabalhados_mes}/{dias_no_mes_rescisao} dias × R$ {remuneracao:,.2f}",
    })

    # ── 2. Aviso prévio indenizado (empregador paga) ──
    if ap_indenizado_empregador or ap_dispensado:
        resultado.append({
            "rubrica": f"Aviso prévio indenizado ({ap_dias_legal} dias)",
            "valor": ap_valor,
            "tipo": "provento",
            "base_legal": "Arts. 487 e 488 CLT + Lei 12.506/2011",
            "tributavel_inss": True,
            "tributavel_irrf": True,
            "obs": f"{ap_dias_legal} dias",
        })
    elif ap_indenizado_empregado:
        # Desconto: empregado deve cumprir aviso e não cumpriu
        resultado.append({
            "rubrica": f"Desconto — aviso prévio indenizado pelo empregado ({ap_dias_legal} dias)",
            "valor": -ap_valor,
            "tipo": "desconto",
            "base_legal": "Art. 487, §2° CLT",
            "tributavel_inss": False,
            "tributavel_irrf": False,
            "obs": "Empregado pediu demissão sem cumprir aviso prévio",
        })

    # ── 3. 13° salário proporcional ───────────
    # Conta meses considerando aviso (Súmula 305 TST)
    meses_13 = meses_servico
    dias_13 = dias_servico + ap_dias_para_proporcional
    if dias_13 >= 15:
        meses_13 += 1
    # Meses do período completo de anos
    meses_13_total = anos_servico * 12 + meses_13
    meses_13_total = min(meses_13_total, 12)  # cap em 12 para proporcional anual

    # Meses no ano da rescisão
    meses_ano_rescisao = demissao.month + (1 if (dias_servico + ap_dias_para_proporcional) >= 15 else 0)
    meses_ano_rescisao = min(meses_ano_rescisao, 12)

    decimo_prop = round(remuneracao / 12 * meses_ano_rescisao, 2)

    if not com_justa:
        resultado.append({
            "rubrica": f"13° salário proporcional ({meses_ano_rescisao}/12 avos)",
            "valor": decimo_prop,
            "tipo": "provento",
            "base_legal": "Lei 4.090/1962 + Lei 4.749/1965 + Súmula 305 TST",
            "tributavel_inss": True,
            "tributavel_irrf": True,
            "obs": f"{meses_ano_rescisao} meses no ano da rescisão",
        })
        if pedido_demissao:
            # Em pedido de demissão: 13° proporcional é devido (STF RE 1072485 / OJ 270 SDI-1 TST revertida)
            pass  # já incluído acima

    # ── 4. Férias vencidas ────────────────────
    mult_dobro = 2 if ferias_em_dobro else 1
    for _ in range(ferias_vencidas_periodos):
        ferias_v = round(remuneracao * mult_dobro, 2)
        um_terco_v = round(ferias_v / 3, 2)
        resultado.append({
            "rubrica": f"Férias vencidas{' (em dobro)' if ferias_em_dobro else ''}",
            "valor": ferias_v,
            "tipo": "provento",
            "base_legal": "Art. 146 CLT" + (" + Art. 137 CLT" if ferias_em_dobro else ""),
            "tributavel_inss": True,
            "tributavel_irrf": True,
            "obs": "1 período completo",
        })
        resultado.append({
            "rubrica": "1/3 constitucional sobre férias vencidas",
            "valor": um_terco_v,
            "tipo": "provento",
            "base_legal": "Art. 7°, XVII CF/1988",
            "tributavel_inss": True,
            "tributavel_irrf": True,
            "obs": "",
        })

    # ── 5. Férias proporcionais ───────────────
    if not com_justa:
        # Inclui aviso indenizado no cômputo (Súmula 261 TST)
        dias_ferias = dias_servico + ap_dias_para_proporcional
        meses_ferias = meses_servico + (1 if dias_ferias >= 15 else 0)
        # Período completo já descontado se houver férias vencidas
        ferias_prop_meses = min(meses_ferias, 12)

        ferias_prop = round(remuneracao / 12 * ferias_prop_meses, 2)
        um_terco_prop = round(ferias_prop / 3, 2)

        if ferias_prop_meses > 0:
            resultado.append({
                "rubrica": f"Férias proporcionais ({ferias_prop_meses}/12 avos)",
                "valor": ferias_prop,
                "tipo": "provento",
                "base_legal": "Art. 147 CLT + Súmula 261 TST",
                "tributavel_inss": True,
                "tributavel_irrf": True,
                "obs": f"{ferias_prop_meses} meses (inclui aviso indenizado)",
            })
            resultado.append({
                "rubrica": "1/3 constitucional sobre férias proporcionais",
                "valor": um_terco_prop,
                "tipo": "provento",
                "base_legal": "Art. 7°, XVII CF/1988",
                "tributavel_inss": True,
                "tributavel_irrf": True,
                "obs": "",
            })
    else:
        # Com justa causa: só férias vencidas (sem proporcionais - Art. 146 CLT)
        if ferias_vencidas_periodos == 0:
            resultado.append({
                "rubrica": "Férias proporcionais",
                "valor": 0.0,
                "tipo": "info",
                "base_legal": "Art. 146, parágrafo único CLT — não devidas na dispensa por justa causa",
                "tributavel_inss": False,
                "tributavel_irrf": False,
                "obs": "Não devidas",
            })

    # ── 6. FGTS do mês da rescisão ───────────
    # Base do FGTS: remuneração bruta do período (saldo salário + AP indenizado + 13° + férias)
    base_fgts_mes = saldo_sal
    if ap_indenizado_empregador or ap_dispensado:
        base_fgts_mes += ap_valor
    if not com_justa:
        base_fgts_mes += decimo_prop

    fgts_mes = calcular_fgts_periodo(base_fgts_mes)
    resultado.append({
        "rubrica": "FGTS do período rescisório (8%)",
        "valor": fgts_mes,
        "tipo": "provento",
        "base_legal": "Art. 15 Lei 8.036/1990 + Art. 22 Dec. 99.684/1990",
        "tributavel_inss": False,
        "tributavel_irrf": False,
        "obs": f"8% s/ R$ {base_fgts_mes:,.2f}",
    })

    # ── 7. Multa do FGTS ─────────────────────
    fgts_total_base = saldo_fgts_atual + fgts_mes
    if multa_fgts_pct > 0:
        multa_fgts = round(fgts_total_base * multa_fgts_pct, 2)
        multa_label = {
            0.40: "40%",
            0.20: "20%",
        }[multa_fgts_pct]

        base_legal_multa = {
            "Dispensa sem justa causa": "Art. 18, §1° Lei 8.036/1990",
            "Rescisão indireta (Art. 483 CLT)": "Art. 18, §1° Lei 8.036/1990 c/c Art. 483 CLT",
            "Acordo mútuo (Art. 484-A CLT)": "Art. 484-A, §1°, II CLT",
            "Culpa recíproca (Súmula 14 TST)": "Súmula 14 TST + Art. 18 Lei 8.036/1990",
            "Término de contrato por prazo determinado": "Art. 18, §1° Lei 8.036/1990 + Art. 479 CLT",
        }.get(tipo_rescisao, "Art. 18 Lei 8.036/1990")

        resultado.append({
            "rubrica": f"Multa FGTS ({multa_label}) — {tipo_rescisao}",
            "valor": multa_fgts,
            "tipo": "provento",
            "base_legal": base_legal_multa,
            "tributavel_inss": False,
            "tributavel_irrf": False,
            "obs": f"{multa_label} s/ R$ {fgts_total_base:,.2f} (saldo + FGTS do período)",
        })
    else:
        motivo_sem_multa = {
            "Dispensa com justa causa": "Art. 18 Lei 8.036/1990 — justa causa exclui a multa",
            "Pedido de demissão": "Art. 18 Lei 8.036/1990 — pedido de demissão não gera multa",
        }.get(tipo_rescisao, "Não aplicável")
        resultado.append({
            "rubrica": "Multa FGTS",
            "valor": 0.0,
            "tipo": "info",
            "base_legal": motivo_sem_multa,
            "tributavel_inss": False,
            "tributavel_irrf": False,
            "obs": "Não devida",
        })

    # ── 8. Indenização adicional (Art. 9° Lei 7.238/1984) ──
    if tipo_rescisao == "Dispensa sem justa causa":
        # Indenização adicional se dispensado nos 30 dias anteriores à data-base
        data_base_mes = admissao.month
        if demissao.month == data_base_mes or (demissao + timedelta(days=30)).month == data_base_mes:
            inde_adicional = remuneracao
            resultado.append({
                "rubrica": "Indenização adicional (dispensa 30 dias antes da data-base)",
                "valor": inde_adicional,
                "tipo": "provento",
                "base_legal": "Art. 9° Lei 7.238/1984 + Súmula 314 TST",
                "tributavel_inss": False,
                "tributavel_irrf": False,
                "obs": "Verifique se a dispensa ocorre nos 30 dias anteriores à data-base da categoria",
            })

    # ── 9. Indenização Art. 479 CLT (contrato por prazo determinado) ──
    if prazo_determinado:
        # 50% dos salários a que teria direito até o fim do contrato
        resultado.append({
            "rubrica": "Indenização por rescisão antecipada — 50% dos salários restantes",
            "valor": 0.0,
            "tipo": "info",
            "base_legal": "Art. 479 CLT",
            "tributavel_inss": False,
            "tributavel_irrf": False,
            "obs": "Calcule manualmente: 50% × (meses restantes × salário)",
        })

    # ── 10. INSS e IRRF ──────────────────────
    base_inss = sum(r["valor"] for r in resultado if r["tributavel_inss"] and r["valor"] > 0)
    inss = calcular_inss(base_inss)

    base_irrf = sum(r["valor"] for r in resultado if r["tributavel_irrf"] and r["valor"] > 0)
    irrf = calcular_irrf(base_irrf, num_dependentes, inss) if calcular_irrf_flag else 0.0

    resultado.append({
        "rubrica": f"(-) INSS (tabela progressiva 2024)",
        "valor": -inss,
        "tipo": "desconto",
        "base_legal": "Art. 28 Lei 8.212/1991 + Portaria MPS 1.202/2023",
        "tributavel_inss": False,
        "tributavel_irrf": False,
        "obs": f"Base tributável: R$ {base_inss:,.2f}",
    })

    if calcular_irrf_flag:
        resultado.append({
            "rubrica": "(-) IRRF (tabela progressiva 2024)",
            "valor": -irrf,
            "tipo": "desconto",
            "base_legal": "Art. 7° Lei 7.713/1988 + RIR/2018 (Dec. 9.580/2018)",
            "tributavel_inss": False,
            "tributavel_irrf": False,
            "obs": f"Base: R$ {base_irrf:,.2f} − INSS R$ {inss:,.2f} − {num_dependentes} dep.",
        })

    return resultado


# ─────────────────────────────────────────────
# Renderização principal
# ─────────────────────────────────────────────

st.title("⚖️ Calculadora Rescisória Trabalhista")
st.caption("Legislação: CLT (Dec.-Lei 5.452/1943) e legislação extravagante — atualizada até 2025")

# ── Cabeçalho com info do contrato ───────────
anos_s, meses_s, dias_s = calcular_tempo_servico(admissao, demissao)
ap_dias = aviso_previo_dias(anos_s)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Tempo de serviço", f"{anos_s}a {meses_s}m {dias_s}d")
col2.metric("Remuneração", f"R$ {remuneracao:,.2f}")
col3.metric("Aviso prévio legal", f"{ap_dias} dias")
col4.metric("Modalidade", tipo_rescisao.split(" (")[0])

st.markdown("---")

# ── Cálculo ──────────────────────────────────
itens = calcular_rescisao()

proventos = [i for i in itens if i["tipo"] == "provento"]
descontos = [i for i in itens if i["tipo"] == "desconto"]
infos = [i for i in itens if i["tipo"] == "info"]

total_proventos = sum(i["valor"] for i in proventos)
total_descontos = sum(abs(i["valor"]) for i in descontos)
liquido = total_proventos - total_descontos

col_res, col_info = st.columns([3, 2])

with col_res:
    st.markdown("### 💼 Rubricas e bases legais")

    # Proventos
    st.markdown('<div class="section-title">✅ Proventos</div>', unsafe_allow_html=True)
    for item in proventos:
        obs_html = f"<br><small>{item['obs']}</small>" if item["obs"] else ""
        st.markdown(f"""
        <div class="rubrica-card">
            <div style="display:flex;justify-content:space-between;align-items:center">
                <span><b>{item['rubrica']}</b>{obs_html}</span>
                <span style="font-size:1.1em;color:#1a6629;white-space:nowrap;margin-left:12px"><b>R$ {item['valor']:,.2f}</b></span>
            </div>
            <div class="legal-basis">📜 {item['base_legal']}</div>
        </div>
        """, unsafe_allow_html=True)

    # Descontos
    if descontos:
        st.markdown('<div class="section-title">🔻 Descontos</div>', unsafe_allow_html=True)
        for item in descontos:
            obs_html = f"<br><small>{item['obs']}</small>" if item["obs"] else ""
            st.markdown(f"""
            <div class="rubrica-card desconto">
                <div style="display:flex;justify-content:space-between;align-items:center">
                    <span><b>{item['rubrica']}</b>{obs_html}</span>
                    <span style="font-size:1.1em;color:#b71c1c;white-space:nowrap;margin-left:12px"><b>R$ {abs(item['valor']):,.2f}</b></span>
                </div>
                <div class="legal-basis">📜 {item['base_legal']}</div>
            </div>
            """, unsafe_allow_html=True)

    # Informativos
    if infos:
        st.markdown('<div class="section-title">ℹ️ Informativos</div>', unsafe_allow_html=True)
        for item in infos:
            st.markdown(f"""
            <div class="rubrica-card" style="border-left-color:#888;">
                <span><b>{item['rubrica']}</b></span>
                <div class="legal-basis">📜 {item['base_legal']}</div>
                {"<small>" + item['obs'] + "</small>" if item['obs'] else ""}
            </div>
            """, unsafe_allow_html=True)

    # Total
    st.markdown(f"""
    <div class="rubrica-card total">
        <div style="display:flex;justify-content:space-between;align-items:center">
            <span>💰 TOTAL LÍQUIDO A RECEBER</span>
            <span style="font-size:1.3em;color:#1a6629">R$ {liquido:,.2f}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

with col_info:
    st.markdown("### 📊 Resumo")

    st.markdown(f"""
    <div class="info-box">
        <b>Total de proventos:</b> R$ {total_proventos:,.2f}<br>
        <b>Total de descontos:</b> R$ {total_descontos:,.2f}<br>
        <hr style="margin:6px 0">
        <b style="font-size:1.1em">Líquido: R$ {liquido:,.2f}</b>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### 📜 Sobre a modalidade")

    descricoes = {
        "Dispensa sem justa causa": "O empregador dispensa o empregado sem que este tenha cometido falta grave. Gera direito à multa de **40% do FGTS**, aviso prévio indenizado, 13° e férias proporcionais.\n\n**Base:** Arts. 477, 487 e 18 §1° Lei 8.036/1990.",
        "Dispensa com justa causa": "Empregado demitido por falta grave tipificada no **Art. 482 CLT** (desídia, improbidade, etc.). Perde férias proporcionais, 13° proporcional e multa do FGTS. Recebe apenas saldo de salário e férias vencidas.\n\n**Base:** Art. 482 CLT.",
        "Pedido de demissão": "Empregado solicita a rescisão. Não tem direito à multa do FGTS. Deve cumprir o aviso prévio ou sofrer desconto. Tem direito a 13° e férias proporcionais.\n\n**Base:** Art. 487, §2° CLT.",
        "Acordo mútuo (Art. 484-A CLT)": "Modalidade criada pela **Reforma Trabalhista (Lei 13.467/2017)**. Multa de 20% do FGTS (metade da normal). Aviso prévio de metade. Empregado pode sacar 80% do saldo do FGTS, mas não acessa seguro-desemprego.\n\n**Base:** Art. 484-A CLT.",
        "Rescisão indireta (Art. 483 CLT)": "Empregado considera o contrato rescindido por falta grave do **empregador** (não pagamento de salários, assédio, condições insalubres, etc.). Tem os mesmos direitos da dispensa sem justa causa, incluindo multa de 40%.\n\n**Base:** Art. 483 CLT.",
        "Culpa recíproca (Súmula 14 TST)": "Ambas as partes contribuíram para a rescisão. Direitos são reduzidos pela metade: multa de 20% FGTS, 13° e férias proporcionais na metade.\n\n**Base:** Súmula 14 TST + Art. 18 Lei 8.036/1990.",
        "Término de contrato por prazo determinado": "Contrato de experiência ou a termo que chega ao fim. Empregador tem direito à rescisão antecipada pagando 50% dos salários restantes (Art. 479). Se o empregado sair antes, indeniza o empregador (Art. 480).\n\n**Base:** Arts. 443, 479 e 480 CLT.",
    }

    st.info(descricoes.get(tipo_rescisao, ""))

    st.markdown("---")
    st.markdown("### ⚠️ Prazos e obrigações")
    prazos = {
        "Dispensa sem justa causa": "Homologação e pagamento: **até o 1° dia útil** após o término do aviso (Art. 477, §6°, 'a' CLT).",
        "Dispensa com justa causa": "Pagamento: **até o 10° dia** após a notificação (Art. 477, §6°, 'b' CLT).",
        "Pedido de demissão": "Pagamento: **até o 10° dia** após a notificação (Art. 477, §6°, 'b' CLT).",
        "Acordo mútuo (Art. 484-A CLT)": "Pagamento: **até o 10° dia** após a notificação. Recomendado homologar pelo sindicato.",
        "Rescisão indireta (Art. 483 CLT)": "Mesmos prazos da dispensa sem justa causa. Empregado deve comunicar formalmente.",
        "Culpa recíproca (Súmula 14 TST)": "Prazo de **10 dias** após a rescisão.",
        "Término de contrato por prazo determinado": "Pagamento: **até o 1° dia útil** após o vencimento do contrato.",
    }
    st.markdown(f"""<div class="warn-box">{prazos.get(tipo_rescisao, "")}</div>""", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### 📋 Checklist TRCT")
    checklist = [
        "Termo de Rescisão do Contrato de Trabalho (TRCT)",
        "Guia FGTS (GRFC) — depósito da multa",
        "Baixa na CTPS (Carteira de Trabalho)",
        "Comunicação de Dispensa (CD) para seguro-desemprego",
        "Extrato analítico do FGTS",
        "Certidão Negativa de Débitos Trabalhistas (se exigida)",
    ]
    for item in checklist:
        st.checkbox(item, key=item)

st.markdown("---")
st.caption("""
**Aviso legal:** Esta calculadora é uma ferramenta educativa e de apoio. Os valores são estimativas baseadas na legislação vigente.
Consulte sempre um advogado trabalhista ou contador para casos concretos. | Atualizada: junho/2025
""")
