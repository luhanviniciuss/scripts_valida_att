import os, re
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from datetime import datetime
from dateutil.relativedelta import relativedelta
from decimal import Decimal, InvalidOperation

# === CONFIG ===
caminho_base = r"C:\Users\rhandel.falcao\grupojb.log.br\tc - DATABASE PAINEL\BASE - ENTREGAS COMPLETA"
tabela_destino = "entregas"
quantidade_meses = 4  # quantos meses para trás considerar (inclui mês atual)

db_config = {
    "host": "192.168.10.4",
    "port": 5432,
    "database": "banco_prod",
    "user": "postgres",
    "password": "Acesso@123"
}

# De > Para (inclui novas colunas)
de_para = {
    "CD": "cd",
    "Roteiro": "roteiro",
    "Rot. Ciente": "rot_ciente",
    "Emissão Roteiro": "emissao_roteiro",
    "Saída Roteiro": "saida_roteiro",
    "Status Roteiro": "status_roteiro",
    "Tipo de Motorista": "tipo_motorista",
    "Motorista": "motorista",
    "Placa": "placa",
    "Seq. Des.": "seq_des",
    "Seq. Rota": "seq_rota",
    "Nome Destinatário": "nome_destinatario",
    "Endereço": "endereco",
    "Número": "numero",
    "Bairro": "bairro",
    "Cidade": "cidade",
    "UF": "uf",
    "CEP": "cep",
    "Telefone": "telefone",
    "Série Nfe": "serie_nfe",
    "Número Nfe": "numero_nfe",
    "Chave Eletrônica Nfe": "chave_eletronica_nfe",
    "Pedido": "pedido",
    "Remessa": "remessa",
    "CNPJ/CPF": "cnpj_cpf",
    "Agrup. da Importação": "agrup_importacao",
    "Tipo Destino": "tipo_destino",
    "Status Entrega": "status_entrega",
    "Data Status": "data_status",
    "Motivo de Retorno": "motivo_retorno",
    "Tipo da Entrega": "tipo_entrega",
    "Dist. Ent.": "dist_ent",
    "Entrega no Local": "entrega_no_local",
    "Latitude Entrega": "latitude_entrega",
    "Longitude Entrega": "longitude_entrega",
    "Tipo de Recebedor": "tipo_recebedor",
    "Nome do Recebedor": "nome_recebedor",
    "Documento do Recebedor": "documento_recebedor",
    "Pontos Pesquisa": "pontos_pesquisa",
    "Tempo Auto Cliente": "tempo_auto_cliente",
    "Qtd. Assinaturas": "qtd_assinaturas",
    "Qtd. POD": "qtd_pod",
    "Qtd. Etiquetas": "qtd_etiquetas",
    "Etiquetas": "etiquetas",
    "Transportadora": "transportadora",
    "Check In Auto": "checkin_auto",
    "Check Out Auto": "checkout_auto",
    "Check-In Manual": "checkin_manual",
    "Filial": "filial",
    "Produto": "produto",
    "Qtd. Produto": "qtd_produto",
    "Peso Produto": "peso_produto",
    "Vol. Produto": "vol_produto",
    "Valor Produto": "valor_produto",
    "ID Tracking 360": "id_tracking_360",
    "Tipo Entrega/Coleta": "tipo_entrega_coleta",
    "Qtd Volumes": "qtd_volumes",
    "Reversão": "reversao",
    "Registro": "registro",
    "CPF Motorista": "cpf_motorista",

    # Novas:
    "Grau de Risco": "grau_de_risco",
    "Checklist Respondido": "checklist_respondido",
    "Nome Completo Motorista": "nome_completo_motorista",
    "Valor Nfe": "valor_nfe",
    "Data Prev. Entrega (Original)": "data_prev_entrega_original",
    "Data Chegada Roteiro (Fim)": "data_fim_roteiro",
}

# === Funções auxiliares ===
def formatar_data_ou_datahora_brasil(serie: pd.Series) -> pd.Series:
    s = serie.astype("string").fillna("").str.strip()
    s = s.str.replace(r'\s+', ' ', regex=True).str.replace('T', ' ')
    s = s.str.replace(r'(\.\d+)$', '', regex=True)

    out = pd.Series("", index=s.index, dtype="string")

    mask_iso_dt = s.str.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$').fillna(False)
    if mask_iso_dt.any():
        dt = pd.to_datetime(s[mask_iso_dt], format='%Y-%m-%d %H:%M:%S', errors='coerce')
        out.loc[mask_iso_dt] = dt.dt.strftime('%Y-%m-%d %H:%M:%S')

    mask_iso_d = s.str.match(r'^\d{4}-\d{2}-\d{2}$').fillna(False)
    if mask_iso_d.any():
        dt = pd.to_datetime(s[mask_iso_d], format='%Y-%m-%d', errors='coerce')
        out.loc[mask_iso_d] = dt.dt.strftime('%Y-%m-%d')

    # BR com segundos
    mask_br_dt = s.str.match(r'^\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}:\d{2}$').fillna(False)
    if mask_br_dt.any():
        dt = pd.to_datetime(s[mask_br_dt], format='%d/%m/%Y %H:%M:%S', errors='coerce')
        out.loc[mask_br_dt] = dt.dt.strftime('%Y-%m-%d %H:%M:%S')

    # ✅ NOVO: BR sem segundos (HH:MM)
    mask_br_dt_sem_seg = s.str.match(r'^\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}$').fillna(False)
    if mask_br_dt_sem_seg.any():
        dt = pd.to_datetime(s[mask_br_dt_sem_seg], format='%d/%m/%Y %H:%M', errors='coerce')
        out.loc[mask_br_dt_sem_seg] = dt.dt.strftime('%Y-%m-%d %H:%M:%S')

    mask_br_d = s.str.match(r'^\d{1,2}/\d{1,2}/\d{4}$').fillna(False)
    if mask_br_d.any():
        dt = pd.to_datetime(s[mask_br_d], format='%d/%m/%Y', errors='coerce')
        out.loc[mask_br_d] = dt.dt.strftime('%Y-%m-%d')

    mask_rest = ((out == "") & (s != ""))
    if mask_rest.any():
        dt = pd.to_datetime(s[mask_rest], dayfirst=True, errors='coerce')
        tem_hora = s[mask_rest].str.contains(r'\d{1,2}:\d{2}', regex=True).fillna(False)

        idx_time = tem_hora[tem_hora].index
        idx_date = tem_hora[~tem_hora].index

        out.loc[idx_time] = dt.loc[idx_time].dt.strftime('%Y-%m-%d %H:%M:%S')
        out.loc[idx_date] = dt.loc[idx_date].dt.strftime('%Y-%m-%d')

    return out.fillna("").astype("string")

_re_num_zerado = re.compile(r'^\s*([0-9]+)(?:[.,]0+)?\s*$')
def limpar_chave(v: str) -> str:
    s = str(v).strip()
    m = _re_num_zerado.match(s)
    if m:
        return m.group(1)
    return re.sub(r'\.0$', '', s)

def parse_monetario(v):
    """'1.234,56' ou '1234.56' -> Decimal('1234.56'); vazio -> None."""
    if v is None:
        return None
    s = str(v).strip()
    if s == "" or s.lower() in {"nan", "none"}:
        return None
    s = re.sub(r'[^\d,.-]', '', s)
    if ',' in s and '.' in s and s.rfind(',') > s.rfind('.'):
        s = s.replace('.', '').replace(',', '.')
    elif ',' in s and '.' not in s:
        s = s.replace(',', '.')
    try:
        return Decimal(s)
    except InvalidOperation:
        return None

def to_float_str_pt(series: pd.Series) -> pd.Series:
    """Converte '12,34' -> 12.34 float; vazio -> NaN."""
    s = series.astype("string").fillna("").str.strip()
    s = s.str.replace(',', '.', regex=False)
    return pd.to_numeric(s, errors='coerce')

def carregar_e_upsert():
    print("🚀 Rodando...\n")

    hoje = datetime.today()
    meses_validos = [(hoje - relativedelta(months=i)).strftime("%y.%m") for i in range(quantidade_meses)]
    print(f"📆 Meses considerados: {meses_validos}\n")

    # Limpa range no banco
    try:
        conn = psycopg2.connect(**db_config)
        cur = conn.cursor()
        for mes in meses_validos:
            cur.execute(f"DELETE FROM {tabela_destino} WHERE nome_arquivo LIKE %s;", (f"{mes}%",))
            print(f"🗑️ Removidos antigos: {mes}")
        conn.commit()
        cur.close(); conn.close()
    except Exception as e:
        print(f"❌ ERRO ao deletar: {e}")
        return

    # Coleta arquivos do range
    arquivos_csv = []
    for raiz, _, arquivos in os.walk(caminho_base):
        for nome_arquivo in arquivos:
            if nome_arquivo.lower().endswith(".csv") and nome_arquivo[:5] in meses_validos:
                arquivos_csv.append(os.path.join(raiz, nome_arquivo))

    if not arquivos_csv:
        print("❌ Nenhum CSV no range.")
        return

    print(f"📂 Arquivos: {len(arquivos_csv)}")
    dados = []

    for i, caminho_arquivo in enumerate(arquivos_csv, 1):
        nome = os.path.basename(caminho_arquivo)
        print(f"[{i}/{len(arquivos_csv)}] {nome}")
        try:
            df = pd.read_csv(
                caminho_arquivo,
                encoding="ISO-8859-1",
                sep=",",
                low_memory=False,
                dtype=str
            ).rename(columns=lambda x: x.strip()).rename(columns=de_para)

            # mantém só colunas mapeadas que existem
            df = df[[v for v in de_para.values() if v in df.columns]]
            df["nome_arquivo"] = nome

            # chaves
            for col in ["pedido", "numero_nfe", "roteiro"]:
                if col in df.columns:
                    df[col] = df[col].map(limpar_chave)

            # datas -> ISO (Postgres aceita direto)
            for col in ["saida_roteiro", "emissao_roteiro", "data_status",
                        "data_prev_entrega_original", "data_fim_roteiro"]:
                if col in df.columns:
                    df[col] = formatar_data_ou_datahora_brasil(df[col])

            # numéricos
            if "grau_de_risco" in df.columns:
                df["grau_de_risco"] = pd.to_numeric(df["grau_de_risco"], errors="coerce").astype("Float64")

            if "valor_nfe" in df.columns:
                df["valor_nfe"] = df["valor_nfe"].map(parse_monetario)

            # latitude/longitude e métricas
            for col in ["latitude_entrega","longitude_entrega","qtd_volumes","qtd_produto",
                        "peso_produto","vol_produto","valor_produto","dist_ent",
                        "qtd_pod","qtd_assinaturas","qtd_etiquetas","seq_des","seq_rota"]:
                if col in df.columns:
                    if col in {"latitude_entrega","longitude_entrega","valor_produto","dist_ent"}:
                        df[col] = to_float_str_pt(df[col]).astype("Float64")
                    else:
                        df[col] = pd.to_numeric(df[col].str.replace(',', '.', regex=False), errors="coerce").astype("Float64")

            # garantir colunas novas mesmo quando ausentes no arquivo
            for c in ["grau_de_risco", "checklist_respondido", "nome_completo_motorista",
                      "valor_nfe", "data_prev_entrega_original", "data_fim_roteiro"]:
                if c not in df.columns:
                    df[c] = None if c in {"valor_nfe", "grau_de_risco"} else ""

            dados.append(df)
            print(f"    ✅ {len(df)} linhas")
        except Exception as e:
            print(f"    ❌ ERRO ao ler {nome}: {e}")

    if not dados:
        print("❌ Nada para inserir.")
        return

        # concatena
    df_final = pd.concat([d for d in dados if d is not None], ignore_index=True)

    # ===== tipos reais da tabela no Postgres =====
    type_map = {}
    try:
        conn = psycopg2.connect(**db_config)
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name=%s
        """, (tabela_destino,))
        for col, dt in cur.fetchall():
            type_map[col] = dt.lower()
        cur.close(); conn.close()
    except Exception as e:
        print(f"❌ ERRO ao ler schema: {e}")
        return

    # helpers
    NUMERIC_TYPES = {'integer','bigint','smallint','numeric','decimal','double precision','real'}
    DATE_TYPES = {'date','timestamp without time zone','timestamp with time zone','timestamp'}
    BOOL_TYPES = {'boolean'}

    def to_decimal_series(s: pd.Series):
        return s.apply(parse_monetario)  # já retorna Decimal ou None

    def to_numeric_series(s: pd.Series):
        ss = s.astype("string").fillna("").str.strip().str.replace(',', '.', regex=False)
        num = pd.to_numeric(ss, errors='coerce')
        return num

    def to_bool_series(s: pd.Series):
        ss = s.astype("string").str.strip().str.lower()
        true_vals = {'1','true','t','sim','yes','y'}
        false_vals = {'0','false','f','nao','não','no','n'}
        out = ss.map(lambda x: True if x in true_vals else (False if x in false_vals else pd.NA))
        return out

    # datas já vieram normalizadas; garantir None para vazios
    for c in df_final.columns:
        if c in type_map and type_map[c] in DATE_TYPES:
            df_final[c] = df_final[c].astype("string").replace({"": pd.NA})

    # coerção por tipo do banco
    for c in df_final.columns:
        if c not in type_map:
            continue
        t = type_map[c]

        if t in NUMERIC_TYPES:
            if c == "valor_nfe":  # monetário precisa ser Decimal
                df_final[c] = to_decimal_series(df_final[c])
            else:
                df_final[c] = to_numeric_series(df_final[c])
        elif t in BOOL_TYPES:
            df_final[c] = to_bool_series(df_final[c])
        elif t in DATE_TYPES:
            # já tratado acima
            pass
        else:
            # texto: manter string; preservar zeros à esquerda em CEP/CPFs etc.
            df_final[c] = df_final[c].astype("string").fillna("")

    # validação: detectar "" em campos numéricos
    offending = {}
    for c in df_final.columns:
        if c in type_map and type_map[c] in NUMERIC_TYPES:
            # depois da coerção, o que sobrou string vazia?
            if df_final[c].dtype == "string":
                cnt = int((df_final[c] == "").sum())
                if cnt > 0:
                    offending[c] = cnt

    if offending:
        print("⚠️ Vazios em colunas numéricas após coerção:", offending)

    # ordenar/deduplicar pela chave
    if "data_status" in df_final.columns:
        df_final = df_final.sort_values("data_status", na_position="last")
    df_final = df_final.drop_duplicates(subset=["pedido", "numero_nfe", "roteiro"], keep="last")

    # converter NaN/<NA> -> None para psycopg2
    df_final = df_final.astype(object).where(pd.notna(df_final), None)

    colunas = list(df_final.columns)
    updates = ", ".join([f"{c}=EXCLUDED.{c}" for c in colunas if c not in {"pedido","numero_nfe","roteiro"}])

    query = f"""
        INSERT INTO {tabela_destino} ({', '.join(colunas)})
        VALUES %s
        ON CONFLICT (pedido, numero_nfe, roteiro) DO UPDATE SET
        {updates};
    """

    print(f"\n🔄 UPSERT {len(df_final)} linhas...")
    try:
        conn = psycopg2.connect(**db_config)
        cur = conn.cursor()
        execute_values(cur, query, df_final.values.tolist())
        conn.commit()
        cur.close(); conn.close()
        print("✅ Finalizado.")
    except Exception as e:
        print(f"❌ ERRO ao inserir: {e}")

if __name__ == "__main__":
    carregar_e_upsert()
# === FIM ===