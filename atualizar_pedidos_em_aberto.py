import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from datetime import datetime
import os

# === CONFIGURAÇÕES ===
pasta_arquivos = r"C:\Users\rhandel.falcao\grupojb.log.br\tc - DATABASE PAINEL\BASE - PEDIDOS EM ABERTO"
limite_arquivos = 2  # <<<<<< DEFINA AQUI O LIMITE

# Conexão com o PostgreSQL
conn = psycopg2.connect(
    host="192.168.10.4",
    dbname="banco_prod",
    user="postgres",
    password="Acesso@123",
    port="5432"
)
cursor = conn.cursor()

# Data atual
hoje = datetime.today().date()

# === Filtra e ordena arquivos por data extraída do nome ===
arquivos_com_datas = []
for nome_arquivo in os.listdir(pasta_arquivos):
    if nome_arquivo.endswith('.xlsx'):
        try:
            data_arquivo = datetime.strptime(nome_arquivo.replace('.xlsx', ''), "%y.%m.%d").date()
            arquivos_com_datas.append((nome_arquivo, data_arquivo))
        except:
            print(f"[AVISO] Nome inválido para data: {nome_arquivo}")

# Ordena por data decrescente (mais recente primeiro) e aplica limite
arquivos_ordenados = sorted(arquivos_com_datas, key=lambda x: x[1], reverse=True)[:limite_arquivos]

# === Processa os arquivos selecionados ===
for nome_arquivo, data_arquivo in arquivos_ordenados:
    try:
        caminho_arquivo = os.path.join(pasta_arquivos, nome_arquivo)

        # Ler o arquivo e identificar a coluna correta de "range_d2"
        df = pd.read_excel(caminho_arquivo, sheet_name='Planilha1')

        # Normaliza nomes de colunas para encontrar Range D2/D22
        colunas_normalizadas = [col.strip().lower().replace(" ", "").replace("_", "") for col in df.columns]

        coluna_original_range = None
        for col, normalizado in zip(df.columns, colunas_normalizadas):
            if normalizado in ["ranged2", "ranged22"]:
                coluna_original_range = col  # mantém o nome original da planilha
                break

        if not coluna_original_range:
            print(f"[AVISO] Coluna 'Range D2' ou 'Range D22' não encontrada em {nome_arquivo}. Pulando.")
            continue

        # Mapeamento De > Para com base na coluna encontrada
        colunas_renomear_dinamico = {
            'PEDIDO': 'pedido',
            'NM_NFE': 'nm_nfe',
            'FILIAL': 'filial',
            coluna_original_range: 'range_d2'
        }

        # Aplica seleção e renomeia colunas
        df_filtrado = df[list(colunas_renomear_dinamico.keys())].copy()
        df_filtrado = df_filtrado.rename(columns=colunas_renomear_dinamico)

        # Preencher chave_pedido dinamicamente
        df_filtrado['chave_pedido'] = df_filtrado['pedido'].astype(str) + df_filtrado['nm_nfe'].astype(str)

        # Adicionar data do arquivo
        df_filtrado['data_arquivo'] = data_arquivo

        # Converter para tipos compatíveis
        valores = df_filtrado.astype(object).where(pd.notnull(df_filtrado), None).values.tolist()

        # Inserção
        if valores:
            sql = """
            INSERT INTO pedidos_em_aberto_natura (pedido, nm_nfe, filial, range_d2, chave_pedido, data_arquivo)
            VALUES %s
            ON CONFLICT (pedido, nm_nfe, data_arquivo) DO NOTHING;
            """
            execute_values(cursor, sql, valores)
            print(f"[OK] {nome_arquivo} inserido com sucesso. Total de linhas: {len(valores)}")
        else:
            print(f"[AVISO] Nenhuma linha válida em {nome_arquivo}.")

    except Exception as e:
        print(f"[ERRO] Falha ao processar {nome_arquivo}: {e}")

# Finaliza
conn.commit()
cursor.close()
conn.close()
print("Processamento concluído.")