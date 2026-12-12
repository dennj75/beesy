# utils/export.py

import csv
import json
import os
import sqlite3
import sys
from db.db_utils import leggi_transazioni_da_db, leggi_transazioni_filtrate, leggi_transazioni_da_db_lightning, leggi_transazioni_filtrate_lightning, leggi_transazioni_filtrate_onchain, leggi_transazioni_da_db_onchain
from datetime import datetime
from flask import current_app
# Questo serve a Python per trovare 'config.py' anche se siamo dentro 'utils/'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)


def get_active_db_path():
    """Ritorna il percorso del database attivo in Flask, con fallback sicuri."""
    # 1. Proviamo a prenderlo dal contesto attivo di Flask
    try:
        # Controlliamo diverse chiavi che Flask potrebbe usare
        db_path = (
            current_app.config.get('DB_PATH') or
            current_app.config.get('DATABASE') or
            # Se mai usassi SQLAlchemy in futuro
            current_app.config.get('SQLALCHEMY_DATABASE_URI')
        )
        if db_path:
            # Se è una stringa di connessione tipo "sqlite:///database.db", puliamola
            if isinstance(db_path, str) and db_path.startswith("sqlite:///"):
                db_path = db_path.replace("sqlite:///", "")
            print(f"DEBUG BACKUP: Trovato DB attivo in Flask -> {db_path}")
            return db_path
    except RuntimeError:
        # Siamo fuori dal contesto di Flask (es. uno script eseguito da terminale)
        print("DEBUG BACKUP: Fuori dal contesto Flask, uso configurazione di fallback.")
        pass

    # 2. Se Flask non ci ha dato nulla, proviamo a importarlo dal file config.py globale
    try:
        from config import DB_PATH
        if DB_PATH:
            print(f"DEBUG BACKUP: Usato DB_PATH da config.py -> {DB_PATH}")
            return DB_PATH
    except ImportError:
        pass

    # 3. Ultima spiaggia (Fallback definitivo se tutto il resto fallisce)
    fallback_path = os.path.join(BASE_DIR, 'database.db')
    print(f"DEBUG BACKUP: Fallback estremo sul percorso -> {fallback_path}")
    return fallback_path


BACKUP_DIR = os.path.join(BASE_DIR, 'backups')
if not os.path.exists(BACKUP_DIR):
    os.makedirs(BACKUP_DIR)


def leggi_tabella_per_utente(nome_tabella, user_id):
    conn = sqlite3.connect(get_active_db_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT * FROM {nome_tabella} WHERE user_id = ?", (user_id,))
    righe = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return righe


def genera_stringa_backup_json(user_id=None):
    """Estrae tutti i dati dell'utente dal DB e genera la stringa JSON per il backup."""
    conn = sqlite3.connect(get_active_db_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Recuperiamo la valuta predefinita dell'utente dalla tabella utenti (se esiste)
        valuta_utente_pref = "EUR"
        try:
            cursor.execute(
                "SELECT default_currency FROM users WHERE id = ?", (user_id,))
            res_user = cursor.fetchone()
            if res_user and "default_currency" in res_user.keys() and res_user["default_currency"]:
                valuta_utente_pref = res_user["default_currency"]
        except Exception:
            pass

        # Eseguiamo query dirette per essere sicuri al 100% di dove viene messo il "user_id"
        euro_data = cursor.execute(
            "SELECT * FROM transazioni WHERE user_id = ?", (user_id,)).fetchall()
        onchain_data = cursor.execute(
            "SELECT * FROM transazioni_onchain WHERE user_id = ?", (user_id,)).fetchall()
        lightning_data = cursor.execute(
            "SELECT * FROM transazioni_lightning WHERE user_id = ?", (user_id,)).fetchall()
        assets_watch_data = cursor.execute(
            "SELECT * FROM assets_watch WHERE user_id = ?", (user_id,)).fetchall()

        # Gestiamo assets_history e mapping_categorie con controllo preventivo se non esistessero colonne user_id
        try:
            assets_history_data = cursor.execute(
                """
                SELECT h.*, w.nome_asset
                FROM assets_history h
                JOIN assets_watch w ON h.asset_id = w.id
                WHERE w.user_id = ?
                """,
                (user_id,),
            ).fetchall()
        except Exception:
            assets_history_data = cursor.execute(
                "SELECT * FROM assets_history"
            ).fetchall()
        try:
            mapping_data = cursor.execute(
                "SELECT * FROM mapping_categorie WHERE user_id = ?", (user_id,)).fetchall()
        except Exception:
            mapping_data = cursor.execute(
                "SELECT * FROM mapping_categorie").fetchall()

        # Tabella GLOBALE: Qui user_id NON DEVE ESSERCI
        prezzi_btc_data = cursor.execute("SELECT * FROM prezzi_btc").fetchall()

        dati = {
            "metadata": {
                "user_id": user_id,
                "data_backup": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "versione_beesy": "1.3",
                "default_currency": valuta_utente_pref  # <--- Salvata nel backup!
            },
            "euro": [dict(r) for r in euro_data],
            "onchain": [dict(r) for r in onchain_data],
            "lightning": [dict(r) for r in lightning_data],
            "assets_watch": [dict(r) for r in assets_watch_data],
            "assets_history": [dict(r) for r in assets_history_data],
            "mapping_categorie": [dict(r) for r in mapping_data],
            "prezzi_btc": [dict(r) for r in prezzi_btc_data]
        }

        print("✅ JSON BACKUP GENERATO CON SUCCESSO SENZA ERRORI!")
        return json.dumps(dati, ensure_ascii=False, indent=4)

    except Exception as e:
        print(f"❌ ERRORE GENERAZIONE JSON BACKUP: {e}")
        return "{}"
    finally:
        conn.close()


def esporta_csv_onchain(nome_file='exports/transazioni_onchain.csv', user_id=None):
    # Crea la cartella exports se non esiste
    cartella_export = os.path.dirname(nome_file)
    os.makedirs(cartella_export, exist_ok=True)

    transazioni_onchain = leggi_transazioni_da_db_onchain(user_id)

    # 🎯 Inizio del blocco 'with'. Tutto ciò che segue è DENTRO.
    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = [
            'id', 'data', 'wallet', 'descrizione', 'categoria',
            'sottocategoria', 'transactionID', 'importo_btc', 'fee', 'controvalore_eur', 'valore_btc_eur'
        ]
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo_totale_btc = 0.0

        # ⚠️ CICLO FOR: Deve essere indentato (dentro il with)
        for t in transazioni_onchain:
            # Scrittura di ogni transazione
            writer.writerow({
                'id': t['id'],
                'data': t['data'],
                'wallet': t['wallet'],
                'descrizione': t['descrizione'],
                'categoria': t['categoria'],
                'sottocategoria': t['sottocategoria'],
                'transactionID': t['transactionID'],
                'importo_btc': f'{t["importo_btc"]:.8f}',
                'fee': f'{t["fee"]:.8f}',
                'controvalore_eur': f'{t.get("controvalore_eur"):.2f}' if t.get('controvalore_eur') is not None else '',
                'valore_btc_eur': f'{t.get("valore_btc_eur"):.8f}' if t.get('valore_btc_eur') is not None else ''
            })
            saldo_totale_btc += t['importo_btc']

        # ⚠️ SCRITTURA TOTALE: Deve essere indentata (dentro il with e fuori dal for)
        # Ho corretto anche l'errore "fee is not defined" che si ripresenterebbe qui!
        writer.writerow({
            'id': '',
            'data': '',
            'wallet': '',
            'descrizione': '💰 Totale BTC',
            'categoria': '',
            'sottocategoria': '',
            'transactionID': '',
            'importo_btc': f'{saldo_totale_btc:.8f}',
            'fee': '',  # <-- Corretto: la variabile 't' non è disponibile qui
            'controvalore_eur': '',
            'valore_btc_eur': ''
        })

    # 🎯 Stampa finale: è ora al livello esterno (fuori dal with), ma non è critica.
    print(
        f"✅ File '{nome_file}' esportato correttamente con saldo totale di {saldo_totale_btc} satoshi.")


def esporta_csv_per_mese_onchain(mese, user_id=None):
    transazioni_onchain = leggi_transazioni_filtrate_onchain(mese, user_id)
    if not transazioni_onchain:
        print(f"⚠️ Nessuna transazione trovata per il mese {mese} ")
        return

    # Crea la cartella exports se non esistente
    cartella_export = 'exports'
    if not os.path.exists(cartella_export):
        os.makedirs(cartella_export)

    nome_file = os.path.join(
        cartella_export, f'transazioni_{mese}_onchain.csv')

    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = ['id', 'data', 'wallet', 'descrizione', 'categoria',
                        'sottocategoria', 'transactionID', 'importo_btc', 'fee', 'controvalore_eur', 'valore_btc_eur']
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo_totale_btc = 0.0

        # ✅ CORREZIONE: Iteriamo sui dizionari 't'
        for t in transazioni_onchain:
            # Calcolo del controvalore_eur e valore_btc_eur per formattazione sicura
            controvalore_eur = t.get('controvalore_eur')
            valore_btc_eur = t.get('valore_btc_eur')

            writer.writerow({
                'id': t['id'],
                'data': t['data'],
                'wallet': t['wallet'],
                'descrizione': t['descrizione'],
                'categoria': t['categoria'],
                'sottocategoria': t['sottocategoria'],
                'transactionID': t['transactionID'],
                # ✅ CORREZIONE 1: Usa t['importo_btc'] per la riga singola
                'importo_btc': f'{t["importo_btc"]:.8f}',
                'fee': f'{t["fee"]:.8f}',
                'controvalore_eur': f'{controvalore_eur:.2f}' if controvalore_eur is not None else '',
                'valore_btc_eur': f'{valore_btc_eur:.8f}' if valore_btc_eur is not None else ''
            })
            # Aggiorna il saldo con l'importo della transazione
            saldo_totale_btc += t['importo_btc']

        # ⚠️ CORREZIONE 2: Riga Totale (non usare la variabile 'fee' che è indefinita qui)
        writer.writerow({
            'id': '',
            'data': '',
            'wallet': '',
            'descrizione': '💰 Totale BTC',
            'categoria': '',
            'sottocategoria': '',
            'transactionID': '',
            'importo_btc': f'{saldo_totale_btc:.8f}',
            'fee': '',  # Sostituito f'{fee:.8f}'
            'controvalore_eur': '',
            'valore_btc_eur': ''
        })

    print(f"\n✅ File '{nome_file}' esportato correttamente con il saldo.")
    return nome_file  # <-- Restituisce il nome del file se tutto va bene


def esporta_csv_lightning(nome_file='exports/transazioni_lightning.csv', user_id=None):
    # Crea la cartella exports se non esiste
    cartella_export = os.path.dirname(nome_file)
    os.makedirs(cartella_export, exist_ok=True)

    # Assume che questa funzione restituisca una LISTA DI DIZIONARI, con i tipi numerici già convertiti a float/int
    transazioni_lightning = leggi_transazioni_da_db_lightning(user_id)

    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = [
            'id', 'data', 'wallet', 'descrizione', 'categoria',
            'sottocategoria', 'satoshi', 'controvalore_eur', 'valore_btc_eur'
        ]
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo_satoshi = 0

        # 🎯 CORREZIONE DEL CICLO FOR: Iterazione sul dizionario
        for transazione in transazioni_lightning:

            # Estrazione dei valori per chiarezza e per la formattazione
            satoshi = transazione['satoshi']
            controvalore_eur = transazione['controvalore_eur']
            valore_btc_eur = transazione['valore_btc_eur']

            writer.writerow({
                'id': transazione['id'],
                'data': transazione['data'],
                'wallet': transazione['wallet'],
                'descrizione': transazione['descrizione'],
                'categoria': transazione['categoria'],
                'sottocategoria': transazione['sottocategoria'],

                # Assume che satoshi sia un int/float
                'satoshi': satoshi,

                # Assume che controvalore_eur e valore_btc_eur siano float o None
                'controvalore_eur': f'{controvalore_eur:.2f}' if controvalore_eur is not None else '',
                'valore_btc_eur': f'{valore_btc_eur:.8f}' if valore_btc_eur is not None else ''
            })

            # La somma è sicura se satoshi è un tipo numerico (int o float)
            saldo_satoshi += satoshi

        writer.writerow({
            'id': '',
            'data': '',
            'wallet': '',
            'descrizione': '💰 Totale (satoshi)',
            'categoria': '',
            'sottocategoria': '',
            'satoshi': saldo_satoshi,  # Scrive il saldo totale (come int)
            'controvalore_eur': '',
            'valore_btc_eur': ''
        })

    print(
        f"✅ File '{nome_file}' esportato correttamente con saldo totale di {saldo_satoshi} satoshi.")


def esporta_csv_per_mese_lightning(mese, user_id=None):
    transazioni_lightning = leggi_transazioni_filtrate_lightning(mese, user_id)
    if not transazioni_lightning:
        print(f"⚠️ Nessuna transazione trovata per il mese {mese} ")
        return

    # Crea la cartella exports se non esistente
    cartella_export = 'exports'
    if not os.path.exists(cartella_export):
        os.makedirs(cartella_export)

    nome_file = os.path.join(
        cartella_export, f'transazioni_{mese}_lightning.csv')

    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = ['id', 'data', 'wallet', 'descrizione', 'categoria',
                        'sottocategoria', 'satoshi', 'controvalore_eur', 'valore_btc_eur']
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo_satoshi = 0.0
        for t in transazioni_lightning:  # 't' è ora il dizionario della transazione
            # Estrai i valori dal dizionario 't'
            controvalore_eur = t.get('controvalore_eur')
            valore_btc_eur = t.get('valore_btc_eur')
            satoshi = t.get('satoshi')
            writer.writerow({
                'id': t.get('id', ''),
                'data': t.get('data', ''),
                'wallet': t.get('wallet', ''),
                'descrizione': t.get('descrizione', ''),
                'categoria': t.get('categoria', ''),
                'sottocategoria': t.get('sottocategoria', ''),
                'satoshi': satoshi,
                'controvalore_eur': f'{controvalore_eur:.2f}' if controvalore_eur is not None else '',
                'valore_btc_eur': f'{valore_btc_eur:.8f}' if valore_btc_eur is not None else ''
            })
            if satoshi is not None:
                saldo_satoshi += satoshi

        writer.writerow({
            'id': '',
            'data': '',
            'wallet': '',
            'descrizione': '💰 Saldo totale',
            'categoria': '',
            'sottocategoria': '',
            'satoshi': saldo_satoshi,
            'controvalore_eur': '',
            'valore_btc_eur': ''
        })

    print(f"\n✅ File '{nome_file}' esportato correttamente con il saldo.")
    return nome_file  # <-- Restituisce il nome del file se tutto va bene


def esporta_csv(nome_file='exports/transazioni.csv', user_id=None):
    transazioni = leggi_transazioni_da_db(user_id)
    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = ['id', 'data', 'descrizione', 'categoria',
                        'sottocategoria', 'importo', 'controvalore_btc', 'valore_btc_eur', 'conto', 'note']
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo = 0.0

        # 🎯 CORREZIONE: Iterare sull'elemento dizionario singolo
        for transazione in transazioni:

            # Poiché leggi_transazioni_da_db ora restituisce FLOAT,
            # possiamo accedere direttamente ai valori e formattarli/sommarli.
            importo = transazione["importo"]
            controvalore_btc = transazione["controvalore_btc"]
            valore_btc_eur = transazione["valore_btc_eur"]

            writer.writerow({
                'id': transazione["id"],
                'data': transazione["data"],
                'descrizione': transazione["descrizione"],
                'categoria': transazione["categoria"],
                'sottocategoria': transazione["sottocategoria"],

                # Non serve più float(), perché importo è già un FLOAT grazie a leggi_transazioni_da_db
                'importo': f'{importo:.2f}',

                'controvalore_btc': f'{float(controvalore_btc):.8f}' if controvalore_btc is not None else '',
                'valore_btc_eur': f'{valore_btc_eur:.2f}' if valore_btc_eur is not None else '',
                'conto': transazione["conto"],
                'note': transazione.get("note", '')
            })

            # Non serve più float(), importo è già un FLOAT
            saldo += float(importo)

        # ... (Il resto della funzione, inclusa la scrittura del saldo, è corretto)
        writer.writerow({
            'id': '',
            'data': '',
            'descrizione': '💰 Saldo Totale',
            'categoria': '',
            'sottocategoria': '',
            'importo': f'{saldo:.2f}',
            'controvalore_btc': '',
            'valore_btc_eur': '',
            'conto': '',
            'note': ''
        })

    print(f"\n✅ File '{nome_file}' esportato correttamente con il saldo.")


def esporta_csv_per_mese(mese, user_id=None):
    transazioni = leggi_transazioni_filtrate(mese, user_id)
    if not transazioni:
        print(f"⚠️ Nessuna transazione trovata per il mese {mese} ")
        return

    # Crea la cartella exports se non esistente
    cartella_export = 'exports'
    if not os.path.exists(cartella_export):
        os.makedirs(cartella_export)

    nome_file = os.path.join(
        cartella_export, f'transazioni_{mese}.csv')
    with open(nome_file, mode='w', newline='', encoding='utf-8') as file_csv:
        intestazioni = ['id', 'data', 'descrizione', 'categoria',
                        'sottocategoria', 'importo', 'controvalore_btc', 'valore_btc_eur', 'conto', 'note']
        writer = csv.DictWriter(file_csv, fieldnames=intestazioni)
        writer.writeheader()

        saldo = 0.0
        for transazione in transazioni:
            importo = float(transazione.get("importo") or 0.0)
            controvalore_btc = transazione.get("controvalore_btc")
            valore_btc_eur = transazione.get("valore_btc_eur")

            writer.writerow({
                'id': transazione.get("id", ''),
                'data': transazione.get("data", ''),
                'descrizione': transazione.get("descrizione", ''),
                'categoria': transazione.get("categoria", ''),
                'sottocategoria': transazione.get("sottocategoria", ''),
                'importo': f'{importo:.2f}',
                'controvalore_btc': f'{float(controvalore_btc):.8f}' if controvalore_btc is not None else '',
                'valore_btc_eur': f'{float(valore_btc_eur):.2f}' if valore_btc_eur is not None else '',
                'conto': transazione.get("conto", ''),
                'note': transazione.get("note", '') or ''
            })
            saldo += importo

        writer.writerow({
            'id': '',
            'data': '',
            'descrizione': '💰 Saldo totale',
            'categoria': '',
            'sottocategoria': '',
            'importo': f'{saldo:.2f}',
            'controvalore_btc': '',
            'valore_btc_eur': '',
            'conto': '',
            'note': ''
        })

    print(f"\n✅ File '{nome_file}' esportato correttamente con il saldo.")
    return nome_file  # <-- Restituisce il nome del file se tutto va bene
