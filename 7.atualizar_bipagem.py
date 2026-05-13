import pandas as pd
import psycopg2
from datetime import datetime, timedelta
import os
import glob
import numpy as np
import warnings

warnings.filterwarnings('ignore', category=FutureWarning)

pasta = r"C:\Users\victor.silva\grupojb.log.br\tc - DATABASE PAINEL\BASE - BIPAGEM"

conn = psycopg2.connect(
    host="192.168.10.4", port=5432, database="banco_prod",
    user="postgres", password="Acesso@123"
)

dias_a_considerar = 5
hoje = datetime.today()
limite = hoje - timedelta(days=dias_a_considerar)

for caminho in glob.glob(os.path.join(pasta, "*.csv")):
    nome_arquivo = os.path.basename(caminho).replace(".csv", "")
    try:
        data_arquivo_dt = datetime.strptime(nome_arquivo, "%y.%m.%d")
    except: continue

    data_arquivo_str = data_arquivo_dt.strftime("%d.%m.%y")

    if limite.date() <= data_arquivo_dt.date() <= hoje.date():
        print(f"\n--- Analisando: {nome_arquivo}.csv ---")
        try:
            if os.path.getsize(caminho) == 0: continue

            # LEITURA BRUTA
            dados = pd.read_csv(caminho, encoding='ISO-8859-1', sep=',', quotechar='"', 
                                header=None, on_bad_lines='skip', engine="python")

            if dados.empty: continue

            # REMOVE CABEÇALHO SE EXISTIR
            if "ID Conf" in str(dados.iloc[0, 0]) or "Tipo" in str(dados.iloc[0, 1]):
                dados = dados.iloc[1:].reset_index(drop=True)

            if len(dados.columns) < 14:
                print(f"PULADO: Colunas insuficientes ({len(dados.columns)})")
                continue

            dados = dados.iloc[:, :14].copy()
            dados.columns = ['id_conf', 'tipo', 'motorista_conferente', 'data_bipagem', 'referencia',
                            'codigo_de_barras', 'cd', 'roteiro', 'motorista_roteiro',
                            'qtd_avarias', 'qtd_caixas_lacradas', 'qtd_pallets',
                            'numero_lacre', 'observacao_conf']

            # TRATAMENTOS
            dados = dados.astype(str)
            for col in dados.columns:
                dados[col] = dados[col].str.replace('"', '', regex=False).str.replace(r'\.0$', '', regex=True)

            dados = dados.replace(['nan', 'NaN', 'None', '', 'nan.0', 'None.0'], None)
            dados["data_arquivo"] = data_arquivo_str

            # BANCO
            cur = conn.cursor()
            try:
                cur.execute("DELETE FROM bipagem WHERE data_arquivo = %s", (data_arquivo_str,))
                query = f"INSERT INTO bipagem ({', '.join(dados.columns)}) VALUES ({', '.join(['%s']*len(dados.columns))})"
                cur.executemany(query, [tuple(x) for x in dados.to_numpy()])
                conn.commit()
                print(f"SUCESSO: {len(dados)} linhas.")
            except Exception as e:
                conn.rollback()
                print(f"ERRO BANCO: {e}")
            finally:
                cur.close()

        except Exception as e:
            print(f"ERRO CRÍTICO: {e}")

conn.close()