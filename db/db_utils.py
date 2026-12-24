import sqlite3
import os
import subprocess

# 1. Troviamo la cartella principale del progetto
BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))

# 2. Chiediamo a Git in quale branch siamo in questo momento
try:
    branch = subprocess.check_output(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        stderr=subprocess.DEVNULL
    ).decode("utf-8").strip()
except Exception:
    branch = "main"  # Fallback di sicurezza se Git non risponde

# 3. Selezione automatica del database in base al Branch
if branch == "dev":
    DB_NAME = 'database_dev.db'
    os.environ['BEESY_ENV'] = 'development'
    print("🛠️ [MODE AUTOMATICO]: Branch DEV rilevato. Utilizzo -> database_dev.db")
else:
    DB_NAME = 'database.db'
    os.environ['BEESY_ENV'] = 'production'
    print("🚀 [MODE AUTOMATICO]: Branch MAIN rilevato. Utilizzo -> database.db")

# 4. Creiamo il percorso globale ASSOLUTO
DB_PATH = os.path.join(BASE_DIR, DB_NAME)


# 5. Funzione di connessione universale
def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    return conn


def verifica_ownership_transazione(id_transazione, user_id, tabella):
    """
    Verifica che la transazione appartiene a user_id nella tabella specificata.
    Ritorna True se l'utente è il proprietario, False altrimenti.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        f'SELECT user_id FROM {tabella} WHERE id = ?', (id_transazione,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return False
    return row[0] == user_id


def inizializza_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cursor = conn.cursor()

    # ======================================================
    # 1. CREAZIONE TABELLA USERS (DEVE ESSERE LA PRIMA!)
    # ======================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE,
            password_hash TEXT NOT NULL
        )
    ''')

    # Aggiunta colonne extra per utenti
    colonne_users = [
        ('npub', 'TEXT'),
        ('encrypted_master_key', 'TEXT'),
        ('pubkey', 'TEXT'),
        ('auth_type', "TEXT DEFAULT 'local'"),
        ('default_currency', "TEXT DEFAULT 'EUR'")
    ]

    for nome_col, tipo in colonne_users:
        try:
            cursor.execute(f'ALTER TABLE users ADD COLUMN {nome_col} {tipo}')
        except sqlite3.OperationalError:
            pass

    # Paracadute: Inseriamo l'utente predefinito (id=1) se la tabella users è vuota
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute('''
            INSERT INTO users (id, username, password_hash, auth_type)
            VALUES (1, 'default_user', 'no_password_set', 'local')
        ''')
        print("👤 Utente di default (id=1) creato con successo!")

    # ======================================================
    # 2. CREAZIONE ALTRE TABELLE
    # ======================================================
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transazioni (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            descrizione TEXT NOT NULL,
            categoria TEXT NOT NULL,
            sottocategoria TEXT NOT NULL,
            importo REAL NOT NULL,
            controvalore_btc REAL,
            valore_btc_eur REAL,
            conto TEXT DEFAULT 'BANCA',
            user_id INTEGER DEFAULT 1,
            note TEXT DEFAULT '',
            bloccata INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')

    colonne_extra = [
        ('user_id', 'INTEGER DEFAULT 1'),
        ('conto', "TEXT DEFAULT 'BANCA'"),
        ('note', "TEXT DEFAULT ''"),
        ('bloccata', 'INTEGER DEFAULT 0')
    ]

    for nome_col, tipo in colonne_extra:
        try:
            cursor.execute(
                f'ALTER TABLE transazioni ADD COLUMN {nome_col} {tipo}')
        except sqlite3.OperationalError:
            pass

    # Tabella per Lightning Network
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transazioni_lightning(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            wallet TEXT NOT NULL,
            descrizione TEXT NOT NULL,
            categoria TEXT,
            sottocategoria TEXT,
            satoshi INTEGER,
            controvalore_eur REAL NOT NULL,
            valore_btc_eur REAL NOT NULL,
            user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    try:
        cursor.execute(
            'ALTER TABLE transazioni_lightning ADD COLUMN user_id INTEGER DEFAULT 1')
    except sqlite3.OperationalError:
        pass

    # Tabella per Bitcoin on-chain
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transazioni_onchain(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            wallet TEXT NOT NULL,
            descrizione TEXT NOT NULL,
            categoria TEXT,
            sottocategoria TEXT,
            transactionID TEXT NOT NULL,
            importo_btc REAL NOT NULL,
            fee REAL NOT NULL,
            controvalore_eur REAL NOT NULL,
            valore_btc_eur REAL NOT NULL,
            user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )  
    ''')
    try:
        cursor.execute(
            'ALTER TABLE transazioni_onchain ADD COLUMN user_id INTEGER DEFAULT 1')
    except sqlite3.OperationalError:
        pass

    # Tabella per tenere d'occhio gli asset
    cursor.execute('''        
        CREATE TABLE IF NOT EXISTS assets_watch(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            nome_asset TEXT NOT NULL,
            tipo_asset TEXT DEFAULT 'FIAT',
            capitale_investito REAL,
            valore_attuale REAL,
            stato TEXT DEFAULT 'ATTIVO',
            valuta TEXT DEFAULT 'EUR',
            data_aggiornamento DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')

    try:
        cursor.execute(
            "ALTER TABLE assets_watch ADD COLUMN stato TEXT DEFAULT 'ATTIVO'")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute(
            "ALTER TABLE assets_watch ADD COLUMN valuta TEXT DEFAULT 'EUR'")
    except sqlite3.OperationalError:
        pass

    # Tabella per storia asset
    cursor.execute('''        
        CREATE TABLE IF NOT EXISTS assets_history(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_id INTEGER,
            valore_rilevato REAL NOT NULL,
            data_rilevazione DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(asset_id) REFERENCES assets_watch(id) ON DELETE CASCADE
        )
    ''')

    # Tabella per il "cervello" delle categorie
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS mapping_categorie (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            parola_chiave TEXT NOT NULL,
            categoria TEXT,
            sottocategoria TEXT,
            user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )        
    ''')

    # Esempi di default per il mapping
    cursor.execute("SELECT COUNT(*) FROM mapping_categorie")
    if cursor.fetchone()[0] == 0:
        esempi = [
            ('VODAFONE', 'Spese Personali', 'Abbonamenti (Netflix, Spotify, ecc)'),
            ('SEVEN PUB', 'Alimentari', 'Ristorante - Bar'),
            ('STIPENDIO', 'Entrate', 'Stipendio'),
            ('ENI', 'Trasporti', 'Carburante'),
            ('ALI', 'Alimentari', 'Supermercato')
        ]
        cursor.executemany('''
            INSERT INTO mapping_categorie (parola_chiave, categoria, sottocategoria, user_id)
            VALUES (?, ?, ?, 1)
        ''', esempi)
        print("🧠 Tabella Mapping popolata con i primi esempi!")

    # Tabella prezzi Bitcoin
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS prezzi_btc (
            data TEXT PRIMARY KEY,
            prezzo_eur REAL NOT NULL
        )
    ''')

    # ======================================================
    # 3. AGGIORNAMENTI MULTIVALUTA E CHIUSURA FINALE
    # ======================================================
    colonne_multivaluta_transazioni = [
        ('valuta', "TEXT DEFAULT 'EUR'"),
        ('importo_valuta_base', "REAL"),
        ('tasso_cambio', "REAL DEFAULT 1.0")
    ]
    for nome_col, tipo in colonne_multivaluta_transazioni:
        try:
            cursor.execute(
                f'ALTER TABLE transazioni ADD COLUMN {nome_col} {tipo}')
        except sqlite3.OperationalError:
            pass

    cursor.execute(
        "UPDATE transazioni SET importo_valuta_base = importo WHERE importo_valuta_base IS NULL")

    try:
        cursor.execute(
            "ALTER TABLE assets_watch ADD COLUMN valuta TEXT DEFAULT 'EUR'")
    except sqlite3.OperationalError:
        pass

    # 🛑 UNICO PUNTO DI COMMIT E CHIUSURA ALLA FINE ASSOLUTA DI TUTTO
    conn.commit()
    conn.close()
    print("🐝 Beesy: Database inizializzato e pronto!")


def salva_su_db_onchain(user_id, data, wallet, descrizione, categoria, sottocategoria, transactionID, importo_btc, fee, controvalore_eur, valore_btc_eur):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
    INSERT INTO transazioni_onchain(user_id, data, wallet, descrizione, categoria, sottocategoria, transactionID, importo_btc, fee, controvalore_eur, valore_btc_eur)
    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, data, wallet, descrizione, categoria, sottocategoria, transactionID, importo_btc, fee, float(controvalore_eur), float(valore_btc_eur)))
    conn.commit()
    conn.close()


def elimina_transazione_da_db_onchain(id_transazione, user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if not verifica_ownership_transazione(id_transazione, user_id, 'transazioni_onchain'):
        conn.close()
        raise PermissionError(
            f"Non hai il permesso di eliminare questa transazione")
    cursor.execute(
        'DELETE FROM transazioni_onchain WHERE id = ?', (id_transazione,))
    conn.commit()
    conn.close()


def modifica_transazione_db_onchain(id_transazione, campo, nuovo_valore, user_id):
    campi_consentiti = {'data', 'wallet', 'descrizione', 'categoria', 'sottocategoria',
                        'transactionID', 'importo_btc', 'fee', 'controvalore_eur', 'valore_btc_eur'}
    if campo not in campi_consentiti:
        raise ValueError("Campo non valido")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if not verifica_ownership_transazione(id_transazione, user_id, 'transazioni_onchain'):
        conn.close()
        raise PermissionError(
            f"Non hai il permesso di modificare questa transazione")
    query = f'UPDATE transazioni_onchain SET {campo} = ? WHERE id = ?'
    cursor.execute(query, (nuovo_valore, id_transazione))
    conn.commit()
    conn.close()


def leggi_transazioni_da_db_onchain(user_id):
    """
    Legge le transazioni on-chain dal DB e le restituisce come lista di dizionari.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute('''
    SELECT id, data, wallet, descrizione, categoria, sottocategoria,
           transactionID, importo_btc, fee, controvalore_eur, valore_btc_eur
    FROM transazioni_onchain WHERE user_id = ? ORDER BY data DESC
    ''', (user_id,))

    # Ottiene i nomi delle colonne (intestazioni)
    colonne = [desc[0] for desc in cursor.description]

    # Ottiene le righe come lista di tuple
    righe_tuple = cursor.fetchall()

    conn.close()

    # 💡 Converte le tuple in dizionari
    dati_onchain = []
    for riga in righe_tuple:
        # Crea un dizionario mappando i nomi delle colonne ai valori della riga
        dizionario_transazione = dict(zip(colonne, riga))
        dati_onchain.append(dizionario_transazione)

    return dati_onchain


def leggi_transazioni_filtrate_onchain(filtro_data, user_id):
    """
    Legge le transazioni on-chain filtrate per data dal DB e le restituisce 
    come lista di dizionari.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    query = '''
        SELECT id, data, wallet, descrizione, categoria, sottocategoria, 
               transactionID, importo_btc, fee, controvalore_eur, valore_btc_eur
        FROM transazioni_onchain
        WHERE user_id = ? AND data LIKE ?
        ORDER BY data ASC
    '''
    cursor.execute(query, (user_id, filtro_data + '%'))

    # Ottiene i nomi delle colonne (intestazioni)
    colonne = [desc[0] for desc in cursor.description]

    # Ottiene le righe come lista di tuple
    righe_tuple = cursor.fetchall()

    conn.close()

    # 💡 Converte le tuple in dizionari
    dati_filtrati = []
    for riga in righe_tuple:
        dizionario_transazione = dict(zip(colonne, riga))
        dati_filtrati.append(dizionario_transazione)

    return dati_filtrati


# --- SPOSTA QUESTE NEI TUOI UTILS ---

def get_transazioni_con_saldo(user_id):
    conn = get_db_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Selezioniamo anche importo_valuta_base e valuta!
    cursor.execute("""
        SELECT id, data, descrizione, categoria, sottocategoria, importo, 
               importo_valuta_base, valuta, conto, controvalore_btc, valore_btc_eur, note, bloccata
        FROM transazioni
        WHERE user_id = ?
    """, (user_id,))

    rows = cursor.fetchall()
    conn.close()

    banca = 0.0
    contanti = 0.0
    saldo_investimenti = 0.0
    saldo_pensione = 0.0
    saldo_btc_da_eur = 0.0

    for r in rows:
        c = (r['conto'] or '').strip().upper()
        cat = (r['categoria'] or '').strip().lower()
        subcat = (r['sottocategoria'] or '').strip().lower()

        # 🎯 USIAMO importo_valuta_base (valore base in EUR) per i saldi contabili
        # Se importo_valuta_base è None/0, facciamo fallback su importo
        imp = float(r['importo_valuta_base'] if r['importo_valuta_base']
                    is not None else (r['importo'] or 0.0))

        # 1. Gestione BANCA
        if c == 'BANCA':
            if cat == 'entrate':
                banca += abs(imp)
            else:
                banca -= abs(imp)

        # 2. Gestione CONTANTI
        elif c == 'CONTANTI':
            if cat == 'entrate' or 'trasferimento' in subcat or 'giroconto' in subcat or 'prelievo' in subcat:
                contanti += abs(imp)
            else:
                contanti -= abs(imp)

        # 3. Gestione INVESTIMENTI & PENSIONE
        elif c == 'INVESTIMENTI':
            saldo_investimenti += abs(imp)
        elif c == 'PENSIONE':
            saldo_pensione += abs(imp)

        # 4. Controvalore BTC
        if r['controvalore_btc']:
            saldo_btc_da_eur += float(r['controvalore_btc'] or 0.0)

    saldo_totale_eur = banca + contanti + saldo_investimenti + saldo_pensione

    return rows, banca, contanti, saldo_investimenti, saldo_pensione, saldo_totale_eur, saldo_btc_da_eur


def get_transazioni_con_saldo_lightning(user_id):
    """Recupera transazioni Lightning e calcola i saldi reali rispettando i segni del DB."""
    transazioni = leggi_transazioni_da_db_lightning(user_id)

    saldo_satoshi = 0
    saldo_eur = 0.0

    for t in transazioni:
        # Leggiamo il valore così com'è (supportando sia positivi che negativi registrati)
        sats = int(t.get('satoshi', 0) or 0)
        eur = float(t.get('controvalore_eur', 0) or 0)

        saldo_satoshi += sats
        saldo_eur += eur

    return transazioni, saldo_satoshi, saldo_eur


def get_transazioni_con_saldo_onchain(user_id):
    """Recupera transazioni On-chain e calcola il saldo reale BTC."""
    transazioni = leggi_transazioni_da_db_onchain(user_id)

    saldo_btc = 0.0

    for t in transazioni:
        importo = float(t.get('importo_btc', 0) or 0)
        fee = abs(float(t.get('fee', 0) or 0))
        categoria = str(t.get('categoria', '') or '').strip().lower()

        saldo_btc += importo
        # Sottrai la fee solo sulle uscite (non sulle entrate già nette sul wallet)
        if categoria != 'entrate' and importo < 0:
            saldo_btc -= fee

    return transazioni, saldo_btc


def salva_su_db_lightning(user_id, data, wallet, descrizione, categoria, sottocategoria, satoshi, controvalore_eur, valore_btc_eur):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
    INSERT INTO transazioni_lightning(user_id, data, wallet, descrizione, categoria, sottocategoria, satoshi, controvalore_eur, valore_btc_eur)
    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, data, wallet, descrizione, categoria, sottocategoria, satoshi, float(controvalore_eur), float(valore_btc_eur)))
    conn.commit()
    conn.close()


def leggi_transazioni_da_db_lightning(user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row        # <<---- RITORNA DICTIONARY
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, data, wallet, descrizione, categoria, sottocategoria,
               satoshi, controvalore_eur, valore_btc_eur
        FROM transazioni_lightning
        WHERE user_id = ?
        ORDER BY data DESC
    """, (user_id,))

    righe = cursor.fetchall()
    conn.close()

    transazioni_ligtning = []
    for r in righe:
        d = dict(r)

        # 🎯 AGGIUNTO: Conversione dei campi numerici a float
        d['satoshi'] = float(d['satoshi']) if d['satoshi'] is not None else 0.0
        d['controvalore_eur'] = float(
            d['controvalore_eur']) if d['controvalore_eur'] is not None else None
        d['valore_btc_eur'] = float(
            d['valore_btc_eur']) if d['valore_btc_eur'] is not None else None

        # 🟢 CORREZIONE FONDAMENTALE: Aggiungi il dizionario elaborato alla lista
        transazioni_ligtning.append(d)
    return transazioni_ligtning


def elimina_transazione_da_db_lightning(id_transazione, user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if not verifica_ownership_transazione(id_transazione, user_id, 'transazioni_lightning'):
        conn.close()
        raise PermissionError(
            f"Non hai il permesso di eliminare questa transazione")
    cursor.execute(
        'DELETE FROM transazioni_lightning WHERE id = ?', (id_transazione,))
    conn.commit()
    conn.close()


def modifica_transazione_db_lightning(id_transazione, campo, nuovo_valore, user_id):
    campi_consentiti = {'data', 'wallet', 'descrizione', 'categoria', 'sottocategoria',
                        'satoshi', 'controvalore_eur', 'valore_btc_eur'}
    if campo not in campi_consentiti:
        raise ValueError("Campo non valido")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if not verifica_ownership_transazione(id_transazione, user_id, 'transazioni_lightning'):
        conn.close()
        raise PermissionError(
            f"Non hai il permesso di modificare questa transazione")
    query = f'UPDATE transazioni_lightning SET {campo} = ? WHERE id = ?'
    cursor.execute(query, (nuovo_valore, id_transazione))
    conn.commit()
    conn.close()


def leggi_transazioni_filtrate_lightning(filtro_data, user_id):
    conn = sqlite3.connect(DB_PATH)
    # 🎯 AGGIUNTO: Ritorna oggetti Row (simili a dict)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    query = '''
        SELECT id, data, wallet, descrizione, categoria, sottocategoria, satoshi, controvalore_eur, valore_btc_eur
        FROM transazioni_lightning
        WHERE user_id = ? AND data LIKE ?
        ORDER BY data DESC
        
    '''
    cursor.execute(query, (user_id, filtro_data + '%'))
    righe = cursor.fetchall()
    conn.close()

    transazioni_lightning = []
    for r in righe:
        d = dict(r)

        # 🎯 AGGIUNTO: Conversione dei campi numerici a float
        d['satoshi'] = float(d['satoshi']) if d['satoshi'] is not None else 0.0
        d['controvalore_eur'] = float(
            d['controvalore_eur']) if d['controvalore_eur'] is not None else None
        d['valore_btc_eur'] = float(
            d['valore_btc_eur']) if d['valore_btc_eur'] is not None else None
        transazioni_lightning.append(d)
    return transazioni_lightning


def salva_su_db(user_id, data, descrizione, categoria, sottocategoria,
                importo, controvalore_btc=0, valore_btc_eur=0, conto='BANCA', note='',
                valuta='EUR', importo_valuta_base=None, tasso_cambio=1.0, bloccata=0):

    if importo_valuta_base is None:
        importo_valuta_base = float(importo)

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO transazioni (
                user_id,
                data,
                descrizione,
                categoria,
                sottocategoria,
                importo,
                controvalore_btc,
                valore_btc_eur,
                conto,
                note,
                valuta,
                importo_valuta_base,
                tasso_cambio,
                bloccata
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            user_id,
            data,
            descrizione,
            categoria,
            sottocategoria,
            float(importo),
            controvalore_btc,
            valore_btc_eur,
            conto,
            note,
            valuta,
            float(importo_valuta_base),
            float(tasso_cambio),
            int(bloccata)
        ))
        conn.commit()
    finally:
        conn.close()


def leggi_transazioni_da_db(user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT 
            id, data, descrizione, categoria, sottocategoria, importo,
            controvalore_btc, valore_btc_eur, conto, note, valuta, tasso_cambio, importo_valuta_base, bloccata
        FROM transazioni 
        WHERE user_id = ? 
        ORDER BY data DESC, id DESC''',
        (user_id,)
    )
    righe = cursor.fetchall()
    conn.close()

    transazioni = []
    for r in righe:
        importo = float(r[5]) if r[5] is not None else 0.0
        controvalore_btc = float(r[6]) if r[6] is not None else None
        valore_btc_eur = float(r[7]) if r[7] is not None else None
        transazioni.append({
            "id": r[0],
            "data": r[1],
            "descrizione": r[2],
            "categoria": r[3],
            "sottocategoria": r[4],
            "importo": importo,
            "controvalore_btc": controvalore_btc,
            "valore_btc_eur": valore_btc_eur,
            "conto": r[8],
            "note": r[9],
            "valuta": r[10] if r[10] else "EUR",
            "tasso_cambio": r[11] if r[11] else 1.0,
            "importo_valuta_base": r[12] if r[12] else r[5],
            "bloccata": int(r[13]) if r[13] is not None else 0
        })
    return transazioni


def elimina_transazione_da_db(id_transazione, user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if not verifica_ownership_transazione(id_transazione, user_id, 'transazioni'):
        conn.close()
        raise PermissionError(
            f"Non hai il permesso di eliminare questa transazione")
    cursor.execute('DELETE FROM transazioni WHERE id = ?', (id_transazione,))
    conn.commit()
    conn.close()


def modifica_transazione_db(transazione_id, data, descrizione, categoria, sottocategoria,
                            importo, controvalore_btc=0, valore_btc_eur=0, conto='BANCA', note='',
                            valuta='EUR', importo_valuta_base=None, tasso_cambio=1.0):

    if importo_valuta_base is None:
        importo_valuta_base = float(importo)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute('''
        UPDATE transazioni
        SET data = ?,
            descrizione = ?,
            categoria = ?,
            sottocategoria = ?,
            importo = ?,
            controvalore_btc = ?,
            valore_btc_eur = ?,
            conto = ?,
            note = ?,
            valuta = ?,
            importo_valuta_base = ?,
            tasso_cambio = ?
        WHERE id = ?
    ''', (
        data,
        descrizione,
        categoria,
        sottocategoria,
        float(importo),
        controvalore_btc,
        valore_btc_eur,
        conto,
        note,
        valuta,
        float(importo_valuta_base),
        float(tasso_cambio),
        transazione_id
    ))

    conn.commit()
    conn.close()


def saldo_iniziale_esistente():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM transazioni WHERE LOWER(descrizione) = 'saldo iniziale'")
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0


def leggi_transazioni_filtrate(filtro_data, user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    query = '''
        SELECT id, data, descrizione, categoria, sottocategoria, importo, controvalore_btc, valore_btc_eur, conto, note 
        FROM transazioni
        WHERE user_id = ? AND data LIKE ?
        ORDER BY data ASC
    '''
    cursor.execute(query, (user_id, filtro_data + '%'))
    righe = cursor.fetchall()
    conn.close()
    return [dict(r) for r in righe]

# ==========================================
# 2. GESTIONE UTENTI & AUTH
# ==========================================


def crea_utente(username, email, password_hash):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
    INSERT INTO users(username, email, password_hash)
    VALUES(?, ?, ?)
    ''', (username, email, password_hash))
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def get_user_by_username(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Ho aggiunto npub, pubkey e auth_type qui per farle combaciare con models.py
    cursor.execute('''
        SELECT id, username, email, password_hash, npub, 
               encrypted_master_key, pubkey, auth_type 
        FROM users WHERE username = ?
    ''', (username,))
    row = cursor.fetchone()
    conn.close()
    return row


def get_user_by_id(user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, username, email, password_hash, npub, 
               encrypted_master_key, pubkey, auth_type, default_currency
        FROM users WHERE id = ?
    ''', (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row


def get_user_by_npub(npub_hex):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Cerchiamo l'esadecimale nella colonna pubkey (che ora è piena!)
    cursor.execute(
        "SELECT id, username, auth_type, npub FROM users WHERE pubkey = ?", (npub_hex,))
    row = cursor.fetchone()
    conn.close()
    return row


def create_user_from_npub(pubkey_hex, npub_bech32):
    """
    Crea un nuovo utente salvando:
    - username: l'esadecimale pulito (es. b1da9e19...)
    - pubkey: l'esadecimale pulito
    - npub: il formato Bech32 (es. npub1k8df...)
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Usiamo l'esadecimale come username. È univoco e pulito.
    username = pubkey_hex

    cursor.execute('''
        INSERT INTO users (username, email, password_hash, npub, pubkey, auth_type) 
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        username,
        None,           # email
        'NO_PASSWORD',  # Password disabilitata per login Nostr
        npub_bech32,    # Formato npub1...
        pubkey_hex,     # Formato hex puro
        'nostr'         # Tipo di autenticazione
    ))

    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def salva_master_key_nel_db(user_id, encrypted_mk):
    """Salva la Master Key criptata nel record dell'utente corretto."""
    try:
        # Usa il percorso corretto del tuo db (database.db)
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()

        print(f"DEBUG DB: Tentativo di salvataggio MK per utente {user_id}...")

        cursor.execute(
            "UPDATE users SET encrypted_master_key = ? WHERE id = ?",
            (encrypted_mk, user_id)
        )

        conn.commit()
        righe_modificate = cursor.rowcount
        conn.close()

        if righe_modificate > 0:
            print(
                f"✅ DEBUG DB: Master Key salvata con successo per ID {user_id}!")
        else:
            print(
                f"❌ DEBUG DB: Nessun utente trovato con ID {user_id}. Salvataggio fallito.")

    except Exception as e:
        print(f"❌ DEBUG DB: Errore durante il salvataggio: {e}")


def update_user_password_hash(user_id, pw_hash):
    """Aggiorna l'hash della password di un utente nel DB."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Assumendo che la tabella utenti si chiami 'utenti' e la colonna 'password_hash'
    cursor.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?", (pw_hash, user_id))
    conn.commit()
    conn.close()


def delete_user(user_id):
    import sqlite3
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()


def aggiorna_valuta_utente_db(user_id, nuova_valuta):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Usa 'users' e 'default_currency'
    cursor.execute('''
        UPDATE users 
        SET default_currency = ? 
        WHERE id = ?
    ''', (nuova_valuta, user_id))

    conn.commit()
    conn.close()


def ripristino_database_completo(user_id, dati_json):
    """Svuota le tabelle dell'utente e inserisce i dati dal backup gestendo in modo sicuro la pulizia e la multivaluta."""
    import sqlite3
    from flask import current_app

    # Prende il database corretto dall'app Flask attiva
    db_attivo = current_app.config.get(
        'DB_PATH') or current_app.config.get('DB_PATH') or "database.db"

    conn = sqlite3.connect(db_attivo)
    cursor = conn.cursor()

    try:
        # 0. RIPRISTINO / AGGIORNAMENTO VALUTA UTENTE (Se presente nei metadata)
        metadata = dati_json.get('metadata', {})
        valuta_backup = metadata.get('default_currency')
        if valuta_backup:
            try:
                cursor.execute(
                    "UPDATE users SET default_currency = ? WHERE id = ?", (valuta_backup, user_id))
                print(
                    f"DEBUG RIPRISTINO: Impostata valuta utente a {valuta_backup}")
            except Exception as e:
                print(f"⚠️ Nota: Impossibile aggiornare la valuta utente: {e}")

        # 1. PULIZIA TOTALE TABELLE UTENTE (Con protezione se manca la colonna user_id)
        tabelle_utente = [
            "transazioni", "transazioni_onchain", "transazioni_lightning",
            "assets_watch", "assets_history", "mapping_categorie"
        ]
        print(
            f"DEBUG RIPRISTINO: Avvio pulizia tabelle personali per utente {user_id}...")

        for tab in tabelle_utente:
            try:
                cursor.execute(
                    f"DELETE FROM {tab} WHERE user_id = ?", (user_id,))
            except sqlite3.OperationalError as e:
                if "no such column: user_id" in str(e):
                    print(
                        f"⚠️ Nota: La tabella '{tab}' non ha user_id. Eseguo svuotamento globale per sicurezza.")
                    cursor.execute(f"DELETE FROM {tab}")
                else:
                    raise e

        # 1b. PULIZIA TABELLA GLOBALE PREZZI
        if 'prezzi_btc' in dati_json and dati_json['prezzi_btc']:
            print("DEBUG RIPRISTINO: Svuoto tabella globale prezzi_btc...")
            cursor.execute("DELETE FROM prezzi_btc")

        # 2. IMPORT TRANSAZIONI EURO / MULTI-VALUTA (Con fallback di sicurezza)
        transazioni_euro = dati_json.get(
            'euro') or dati_json.get('transazioni') or []
        print(
            f"DEBUG RIPRISTINO: Inserimento {len(transazioni_euro)} transazioni fiat")
        for t in transazioni_euro:
            imp_orig = t['importo']
            # Se il vecchio backup non ha il campo valuta, mettiamo EUR di default
            valuta = t.get('valuta', 'EUR')
            imp_base = t.get('importo_valuta_base', imp_orig)
            tasso = t.get('tasso_cambio', 1.0)

            cursor.execute('''
                INSERT INTO transazioni (
                    data, descrizione, categoria, sottocategoria, importo, 
                    controvalore_btc, valore_btc_eur, conto, note, user_id,
                    valuta, importo_valuta_base, tasso_cambio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                t['data'], t['descrizione'], t['categoria'], t['sottocategoria'], imp_orig,
                t.get('controvalore_btc', 0), t.get('valore_btc_eur', 0), t.get(
                    'conto', 'BANCA'), t.get('note', ''), user_id,
                valuta, imp_base, tasso
            ))

        # 3. IMPORT ONCHAIN
        transazioni_on = dati_json.get('onchain', [])
        print(
            f"DEBUG RIPRISTINO: Inserimento {len(transazioni_on)} transazioni Onchain")
        for o in transazioni_on:
            cursor.execute('''
                INSERT INTO transazioni_onchain (
                    data, wallet, descrizione, categoria, sottocategoria, 
                    transactionID, importo_btc, fee, controvalore_eur, valore_btc_eur, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                o['data'], o.get(
                    'wallet', 'Default'), o['descrizione'], o['categoria'], o['sottocategoria'],
                o.get('transactionID', ''), o['importo_btc'], o.get('fee', 0), o.get(
                    'controvalore_eur', 0), o.get('valore_btc_eur', 0), user_id
            ))

        # 4. IMPORT LIGHTNING
        transazioni_ln = dati_json.get('lightning', [])
        print(
            f"DEBUG RIPRISTINO: Inserimento {len(transazioni_ln)} transazioni Lightning")
        for l in transazioni_ln:
            cursor.execute('''
                INSERT INTO transazioni_lightning (
                    data, wallet, descrizione, categoria, sottocategoria, 
                    satoshi, controvalore_eur, valore_btc_eur, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                l['data'], l.get(
                    'wallet', 'Default'), l['descrizione'], l['categoria'], l['sottocategoria'],
                l['satoshi'], l.get('controvalore_eur', 0), l.get(
                    'valore_btc_eur', 0), user_id
            ))

        # Funzione di supporto interna per scoprire i veri nomi delle colonne di una tabella
        def ottieni_colonne(tabella):
            try:
                cursor.execute(f"PRAGMA table_info({tabella})")
                return [info[1] for info in cursor.fetchall()]
            except Exception:
                return []

        # 5. IMPORT ASSETS WATCH (Investimenti Euro/Multivaluta)
        assets_watch = dati_json.get('assets_watch', [])
        print(f"DEBUG RIPRISTINO: Inserimento {len(assets_watch)} asset")
        colonne_watch = ottieni_colonne("assets_watch")
        if colonne_watch:
            col_nome = "nome_asset" if "nome_asset" in colonne_watch else (
                "asset" if "asset" in colonne_watch else None)
            has_stato = "stato" in colonne_watch
            has_valuta = "valuta" in colonne_watch

            for a in assets_watch:
                if col_nome:
                    val_nome = a.get('nome_asset') or a.get(
                        'asset') or a.get('nome', 'Asset')
                    val_stato = (a.get('stato') or 'ATTIVO').upper()
                    val_valuta = (a.get('valuta') or 'EUR').upper()

                    if has_stato and has_valuta:
                        cursor.execute(f'''
                            INSERT INTO assets_watch (
                                user_id, {col_nome}, tipo_asset, capitale_investito, valore_attuale, stato, valuta, data_aggiornamento
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            user_id, val_nome, a.get('tipo_asset', 'FIAT'),
                            a.get('capitale_investito', 0), a.get(
                                'valore_attuale', 0),
                            val_stato, val_valuta, a.get('data_aggiornamento')
                        ))
                    elif has_stato:
                        cursor.execute(f'''
                            INSERT INTO assets_watch (
                                user_id, {col_nome}, tipo_asset, capitale_investito, valore_attuale, stato, data_aggiornamento
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            user_id, val_nome, a.get('tipo_asset', 'FIAT'),
                            a.get('capitale_investito', 0), a.get(
                                'valore_attuale', 0),
                            val_stato, a.get('data_aggiornamento')
                        ))
                    elif has_valuta:
                        cursor.execute(f'''
                            INSERT INTO assets_watch (
                                user_id, {col_nome}, tipo_asset, capitale_investito, valore_attuale, valuta, data_aggiornamento
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            user_id, val_nome, a.get('tipo_asset', 'FIAT'),
                            a.get('capitale_investito', 0), a.get(
                                'valore_attuale', 0),
                            val_valuta, a.get('data_aggiornamento')
                        ))
                    else:
                        cursor.execute(f'''
                            INSERT INTO assets_watch (
                                user_id, {col_nome}, tipo_asset, capitale_investito, valore_attuale, data_aggiornamento
                            ) VALUES (?, ?, ?, ?, ?, ?)
                        ''', (
                            user_id, val_nome, a.get('tipo_asset', 'FIAT'),
                            a.get('capitale_investito', 0), a.get(
                                'valore_attuale', 0),
                            a.get('data_aggiornamento')
                        ))

        # 6. IMPORT ASSETS HISTORY (Rilevazioni Storiche)
        assets_hist = dati_json.get('assets_history', [])
        print(
            f"DEBUG RIPRISTINO: Inserimento {len(assets_hist)} rilevazioni storiche")
        colonne_hist = ottieni_colonne("assets_history")

        if colonne_hist and assets_hist:
            has_user_id = "user_id" in colonne_hist
            has_col_nome_watch = "nome_asset" in colonne_watch
            has_col_asset_watch = "asset" in colonne_watch

            for h in assets_hist:
                valore_rilevato = h.get('valore_rilevato')
                if valore_rilevato is None:
                    valore_rilevato = h.get('valore', 0)

                data_rilev = h.get('data_rilevazione') or h.get('data')

                id_asset_corretto = None
                id_candidato = h.get('asset_id')

                # 1) Se c'è un asset_id nel backup, verifichiamo che esista davvero in assets_watch per questo utente
                if id_candidato is not None:
                    cursor.execute(
                        "SELECT id FROM assets_watch WHERE id = ? AND user_id = ?",
                        (id_candidato, user_id)
                    )
                    esistente = cursor.fetchone()
                    if esistente:
                        id_asset_corretto = esistente[0]

                # 2) Se l'ID non esiste più (es. dopo un nuovo INSERT), cerchiamo per nome asset
                if not id_asset_corretto:
                    nome_da_cercare = (
                        h.get('nome_asset')
                        or h.get('asset')
                        or h.get('nome')
                    )
                    if nome_da_cercare:
                        condizioni = []
                        params = []
                        if has_col_nome_watch:
                            condizioni.append("nome_asset = ?")
                            params.append(nome_da_cercare)
                        if has_col_asset_watch:
                            condizioni.append("asset = ?")
                            params.append(nome_da_cercare)

                        if condizioni:
                            query_nome = f"""
                                SELECT id FROM assets_watch
                                WHERE ({' OR '.join(condizioni)}) AND user_id = ?
                                LIMIT 1
                            """
                            params.append(user_id)
                            cursor.execute(query_nome, tuple(params))
                            res = cursor.fetchone()
                            if res:
                                id_asset_corretto = res[0]

                if id_asset_corretto:
                    if has_user_id:
                        cursor.execute('''
                            INSERT INTO assets_history (asset_id, valore_rilevato, data_rilevazione, user_id)
                            VALUES (?, ?, ?, ?)
                        ''', (id_asset_corretto, valore_rilevato, data_rilev, user_id))
                    else:
                        cursor.execute('''
                            INSERT INTO assets_history (asset_id, valore_rilevato, data_rilevazione)
                            VALUES (?, ?, ?)
                        ''', (id_asset_corretto, valore_rilevato, data_rilev))
                else:
                    print(
                        f"⚠️ RIPRISTINO STORICO: Rilevazione saltata perché non associabile ad alcun asset (h={h})"
                    )

        # 7. IMPORT MAPPING CATEGORIE
        mapping_cat = dati_json.get('mapping_categorie', [])
        print(
            f"DEBUG RIPRISTINO: Inserimento {len(mapping_cat)} regole di mapping")
        colonne_map = ottieni_colonne("mapping_categorie")
        if colonne_map:
            has_user_id_map = "user_id" in colonne_map
            for m in mapping_cat:
                parola = m.get('parola_chiave') or m.get('chiave', 'Default')
                cat = m.get('categoria', 'Varie')
                subcat = m.get('sottocategoria', 'Generica')
                if has_user_id_map:
                    cursor.execute('''
                        INSERT INTO mapping_categorie (parola_chiave, categoria, sottocategoria, user_id) 
                        VALUES (?, ?, ?, ?)
                    ''', (parola, cat, subcat, user_id))
                else:
                    cursor.execute('''
                        INSERT INTO mapping_categorie (parola_chiave, categoria, sottocategoria) 
                        VALUES (?, ?, ?)
                    ''', (parola, cat, subcat))

        # 8. IMPORT PREZZI BTC (Tabella Globale)
        prezzi_btc = dati_json.get('prezzi_btc', [])
        print(
            f"DEBUG RIPRISTINO: Importazione di {len(prezzi_btc)} record di prezzi BTC")
        for p in prezzi_btc:
            cursor.execute('''
                INSERT OR IGNORE INTO prezzi_btc (data, prezzo_eur) VALUES (?, ?)
            ''', (p.get('data'), p.get('prezzo_eur') or p.get('prezzo', 0)))

        conn.commit()
        print("✅ RIPRISTINO DB: Operazione completata con successo su tutte le tabelle!")
        return True

    except Exception as e:
        conn.rollback()
        print(f"❌ ERRORE CRITICO RIPRISTINO DB: {e}")
        return False
    finally:
        conn.close()


def pulisci_mese(mese_input):
    """Converte mesi in formato testo italiano ('aprile', 'aprile 2026', ecc.) nel rispettivo numero standard ('04')"""
    if not mese_input:
        return None

    # Puliamo la stringa e convertiamo in minuscolo
    m = str(mese_input).lower().strip()

    # Dizionario di conversione
    mesi_ita = {
        'gen': '01', 'gennaio': '01',
        'feb': '02', 'febbraio': '02',
        'mar': '03', 'marzo': '03',
        'apr': '04', 'aprile': '04',
        'mag': '05', 'maggio': '05',
        'giu': '06', 'giugno': '06',
        'lug': '07', 'luglio': '07',
        'ago': '08', 'agosto': '08',
        'set': '09', 'settembre': '09',
        'ott': '10', 'ottobre': '10',
        'nov': '11', 'novembre': '11',
        'dic': '12', 'dicembre': '12'
    }

    # Cerca se la stringa contiene il nome di un mese
    for nome, numero in mesi_ita.items():
        if nome in m:
            return numero

    # Se è già un numero (es. '4' o '04'), lo puliamo con zfill
    if m.isdigit():
        return m.zfill(2)

    return None


def get_spese_per_categoria_filtrate(user_id, tipo_conto, mese=None, anno=None, conto=None):
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 1. Impostiamo la tabella e la colonna del valore in base al tipo di conto (Fiat, Lightning o On-Chain)
    if tipo_conto == 'LIGHTNING':
        tabella = "transazioni_lightning"
        colonna_valore = "ABS(satoshi)"
    elif tipo_conto == 'ONCHAIN':
        tabella = "transazioni_onchain"
        colonna_valore = "ABS(importo_btc)"
    else:
        tabella = "transazioni"
        colonna_valore = "COALESCE(importo_valuta_base, importo)"

    filtro_tempo = ""
    parametri = [user_id]

    # 2. Gestiamo il filtro del conto solo se viene esplicitamente passato (es. 'BANCA')
    filtro_conto = ""
    if conto and tipo_conto not in ['LIGHTNING', 'ONCHAIN']:
        filtro_conto = "AND conto = ?"
        parametri.append(conto)

    # 3. Gestione dei filtri temporali (Mese o Anno)
    if mese and '-' in str(mese):
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{mese.strip()}%")
    elif mese and anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}-{str(mese).strip().zfill(2)}%")
    elif anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}%")

    # 4. Costruzione della query SQL in base alla vista in cui ci troviamo
    if tipo_conto in ['LIGHTNING', 'ONCHAIN']:
        # Per le cripto la logica è semplice (prende tutto tranne le entrate)
        query = f"""
            SELECT categoria, SUM({colonna_valore}) as totale 
            FROM {tabella} 
            WHERE user_id=? 
            AND LOWER(TRIM(categoria)) != 'entrate'
            {filtro_tempo}
            GROUP BY categoria
            ORDER BY totale DESC
        """
    elif conto == 'BANCA':
        # --- VISTA BANCA ---
        # Qui vogliamo vedere TUTTE le uscite reali dal conto, compresi i giroconti e gli investimenti.
        # Escludiamo solo le entrate e il saldo iniziale, senza tagliare fuori Patrimonio & Finanze!
        query = f"""
            SELECT categoria, SUM({colonna_valore}) as totale 
            FROM {tabella} 
            WHERE user_id=? 
            {filtro_conto}
            AND LOWER(TRIM(categoria)) != 'entrate'
            AND LOWER(descrizione) NOT LIKE '%saldo iniziale%'
            AND LOWER(sottocategoria) NOT LIKE '%rimborso%'
            {filtro_tempo}
            GROUP BY categoria
            ORDER BY totale DESC
        """
    else:
        # --- VISTA GENERALE / BILANCIO DI VITA ---
        # Qui invece vogliamo il bilancio pulito, quindi escludiamo i giroconti interni
        # per non falsificare le spese di vita quotidiana.
        query = f"""
            SELECT categoria, SUM({colonna_valore}) as totale 
            FROM {tabella} 
            WHERE user_id=? 
            {filtro_conto}
            AND LOWER(TRIM(categoria)) != 'entrate'
            AND LOWER(descrizione) NOT LIKE '%saldo iniziale%'
            AND NOT (
                LOWER(TRIM(categoria)) IN ('patrimonio & finanze', 'patrimonio e finanze') 
                AND LOWER(TRIM(COALESCE(sottocategoria, ''))) NOT IN ('imposte di bollo / ivafe', 'commissioni bancarie', 'bolli', 'commissioni')
            )
            AND LOWER(TRIM(sottocategoria)) NOT IN ('acquisto titoli', 'versamento pensione', 'giroconto', 'prelievo contanti')
            AND LOWER(sottocategoria) NOT LIKE '%rimborso%'
            {filtro_tempo}
            GROUP BY categoria
            ORDER BY totale DESC
        """

    cursor.execute(query, parametri)
    righe = cursor.fetchall()
    conn.close()

    # 5. Prepariamo le liste per il grafico (Labels e Valori)
    labels_spese = [r[0] if r[0] else "Generale" for r in righe]

    if tipo_conto == 'LIGHTNING':
        valori_spese = [int(r[1]) if r[1] else 0 for r in righe]
    elif tipo_conto == 'ONCHAIN':
        valori_spese = [round(r[1], 8) if r[1] else 0.0 for r in righe]
    else:
        valori_spese = [round(abs(float(r[1] or 0)), 2) for r in righe]

    return labels_spese, valori_spese


def get_entrate_per_sottocategoria(user_id, tipo_conto, mese=None, anno=None, conto=None):
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if tipo_conto == 'LIGHTNING':
        tabella = "transazioni_lightning"
        colonna_valore = "satoshi"
    elif tipo_conto == 'ONCHAIN':
        tabella = "transazioni_onchain"
        colonna_valore = "importo_btc"
    else:
        tabella = "transazioni"
        colonna_valore = "COALESCE(importo_valuta_base, importo)"

    filtro_tempo = ""
    # Aggiungiamo il conto nei parametri iniziali per la tabella transazioni fiat
    parametri = [user_id]

    filtro_conto = ""
    if tipo_conto not in ['LIGHTNING', 'ONCHAIN'] and conto:
        filtro_conto = "AND conto = ?"
        parametri.append(conto)

    if mese and '-' in str(mese):
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{mese.strip()}%")
    elif mese and anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}-{str(mese).strip().zfill(2)}%")
    elif anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}%")

    query = f"""
        SELECT sottocategoria, SUM(ABS({colonna_valore})) as totale 
        FROM {tabella} 
        WHERE user_id=? 
        {filtro_conto}
        AND LOWER(TRIM(categoria)) = 'entrate' 
        {filtro_tempo}
        GROUP BY sottocategoria
        ORDER BY totale DESC
    """

    cursor.execute(query, parametri)
    righe = cursor.fetchall()
    conn.close()

    labels_entrate = [r[0] if r[0] else "Generale" for r in righe]
    if tipo_conto == 'LIGHTNING':
        valori_entrate = [int(r[1]) if r[1] else 0 for r in righe]
    elif tipo_conto == 'ONCHAIN':
        valori_entrate = [round(r[1], 8) if r[1] else 0.0 for r in righe]
    else:
        valori_entrate = [round(r[1], 2) if r[1] else 0.0 for r in righe]

    return labels_entrate, valori_entrate


def get_bilancio_periodo(user_id, tipo_conto, mese=None, anno=None, conto=None):
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if tipo_conto == 'LIGHTNING':
        tabella, colonna = "transazioni_lightning", "satoshi"
    elif tipo_conto == 'ONCHAIN':
        tabella, colonna = "transazioni_onchain", "importo_btc"
    else:
        tabella, colonna = "transazioni", "COALESCE(importo_valuta_base, importo)"

    filtro_tempo = ""
    parametri = [user_id]

    # Applichiamo il filtro sul conto SOLO SE viene esplicitamente richiesto (es. 'BANCA')
    filtro_conto = ""
    if conto and tipo_conto not in ['LIGHTNING', 'ONCHAIN']:
        filtro_conto = "AND conto = ?"
        parametri.append(conto)

    if mese and '-' in str(mese):
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{mese.strip()}%")
    elif mese and anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}-{str(mese).strip().zfill(2)}%")
    elif anno:
        filtro_tempo = "AND data LIKE ?"
        parametri.append(f"{str(anno).strip()}%")

    # 1. Query Entrate
    query_entrate = f"""
        SELECT COALESCE(SUM(ABS({colonna})), 0.0) 
        FROM {tabella} 
        WHERE user_id=? 
        {filtro_conto}
        AND LOWER(TRIM(categoria)) = 'entrate' 
        AND LOWER(descrizione) NOT LIKE '%saldo iniziale%'
        AND LOWER(sottocategoria) NOT LIKE '%rimborso%'
        {filtro_tempo}
    """
    cursor.execute(query_entrate, parametri)
    row_entrate = cursor.fetchone()
    totale_entrate = row_entrate[0] if row_entrate and row_entrate[0] is not None else 0.0

    # 2. Query Spese
    if conto == 'BANCA':
        query_spese = f"""
            SELECT COALESCE(SUM(ABS({colonna})), 0.0) 
            FROM {tabella} 
            WHERE user_id=? 
            {filtro_conto}
            AND LOWER(TRIM(categoria)) != 'entrate'
            AND LOWER(descrizione) NOT LIKE '%saldo iniziale%'
            AND LOWER(sottocategoria) NOT LIKE '%rimborso%'
            {filtro_tempo}
        """
    else:
        query_spese = f"""
            SELECT COALESCE(SUM(ABS({colonna})), 0.0) 
            FROM {tabella} 
            WHERE user_id=? 
            {filtro_conto}
            AND LOWER(TRIM(categoria)) != 'entrate'
            AND LOWER(descrizione) NOT LIKE '%saldo iniziale%'
            AND LOWER(sottocategoria) NOT LIKE '%giroconto%'
            AND LOWER(sottocategoria) NOT LIKE '%trasferimento%'
            AND LOWER(sottocategoria) NOT LIKE '%prelievo contante%'
            AND LOWER(sottocategoria) NOT LIKE '%rimborso%'
            {filtro_tempo}
        """

    cursor.execute(query_spese, parametri)
    row_spese = cursor.fetchone()
    totale_spese = row_spese[0] if row_spese and row_spese[0] is not None else 0.0

    conn.close()
    return float(totale_entrate), float(totale_spese)


def registra_transazione_conto(user_id, data, descrizione, categoria, sottocategoria, importo, conto,
                               controvalore_btc=None, valore_btc_eur=None, note='',
                               valuta='EUR', importo_valuta_base=None, tasso_cambio=1.0):
    """
    Gestisce automaticamente i trasferimenti BANCA ↔ CONTANTI e Giroconti Multi-Valuta con calcolo BTC.
    """
    if importo_valuta_base is None:
        importo_valuta_base = float(importo)

    def calcola_base_proporzionale(imp_target):
        if float(importo) == 0:
            return 0.0
        return (imp_target / float(importo)) * float(importo_valuta_base)

    # Helper per ricalcolare il controvalore BTC proporzionale se presente
    def calcola_btc_proporzionale(imp_target_base):
        if not valore_btc_eur or float(valore_btc_eur) == 0:
            return None, None
        # Import locale per evitare l'import circolare
        from utils.crypto import euro_to_btc
        base_abs = abs(float(imp_target_base))
        btc_calc = euro_to_btc(base_abs, float(valore_btc_eur))
        return btc_calc, float(valore_btc_eur)

    # --- CASO 1: INVESTIMENTI ---
    if sottocategoria == "Acquisto Titoli/Fondi (Giroconto)":
        imp_uscita_banca = -abs(importo)
        imp_entrata_inv = abs(importo)
        base_uscita = calcola_base_proporzionale(imp_uscita_banca)
        base_entrata = calcola_base_proporzionale(imp_entrata_inv)

        btc_u, val_u = calcola_btc_proporzionale(base_uscita)

        # 1. Uscita BANCA (Utente) -> Sbloccata
        salva_su_db(user_id, data, descrizione, categoria, sottocategoria,
                    imp_uscita_banca, btc_u, val_u, conto="BANCA", note=note,
                    valuta=valuta, importo_valuta_base=base_uscita, tasso_cambio=tasso_cambio, bloccata=0)
        # 2. Entrata INVESTIMENTI (Gemella) -> Bloccata
        salva_su_db(user_id, data, f"Caricamento: {descrizione}", categoria, sottocategoria,
                    imp_entrata_inv, btc_u, val_u, conto="INVESTIMENTI", note="Giroconto automatico",
                    valuta=valuta, importo_valuta_base=base_entrata, tasso_cambio=tasso_cambio, bloccata=1)
        return

    # --- CASO 2: PENSIONE COMPLEMENTARE ---
    if sottocategoria == "Versamento Pensione (Giroconto)":
        imp_uscita_banca = -abs(importo)
        imp_entrata_pen = abs(importo)
        base_uscita = calcola_base_proporzionale(imp_uscita_banca)
        base_entrata = calcola_base_proporzionale(imp_entrata_pen)

        btc_u, val_u = calcola_btc_proporzionale(base_uscita)

        # 1. Uscita BANCA (Utente) -> Sbloccata
        salva_su_db(user_id, data, descrizione, categoria,
                    sottocategoria, imp_uscita_banca, btc_u, val_u, conto="BANCA", note=note,
                    valuta=valuta, importo_valuta_base=base_uscita, tasso_cambio=tasso_cambio, bloccata=0)

        # 2. Entrata PENSIONE (Gemella) -> Bloccata
        salva_su_db(user_id, data, f"Versamento: {descrizione}", categoria, sottocategoria,
                    imp_entrata_pen, btc_u, val_u, conto="PENSIONE", note="Giroconto automatico",
                    valuta=valuta, importo_valuta_base=base_entrata, tasso_cambio=tasso_cambio, bloccata=1)
        return

    # --- CASO 3: PRELIEVO (Banca -> Contanti) ---
    if categoria == "Patrimonio & Finanze" and sottocategoria == "Prelievo Contante" and importo < 0:
        # 1. Uscita BANCA (Utente) -> Sbloccata
        salva_su_db(user_id, data, descrizione, categoria, sottocategoria, importo,
                    controvalore_btc, valore_btc_eur, conto="BANCA", note=note,
                    valuta=valuta, importo_valuta_base=importo_valuta_base, tasso_cambio=tasso_cambio, bloccata=0)

        imp_cnt = abs(importo)
        base_cnt = calcola_base_proporzionale(imp_cnt)
        btc_c, val_c = calcola_btc_proporzionale(base_cnt)

        # 2. Entrata CONTANTI (Gemella) -> Bloccata
        salva_su_db(user_id, data, "Giroconto: Prelievo da banca", "Patrimonio & Finanze", "Trasferimento",
                    imp_cnt, btc_c, val_c, conto="CONTANTI",
                    valuta=valuta, importo_valuta_base=base_cnt, tasso_cambio=tasso_cambio, bloccata=1)
        return

    # --- CASO 4: DEPOSITO (Contanti -> Banca) ---
    if categoria == "Patrimonio & Finanze" and sottocategoria == "Prelievo Contante" and importo > 0:
        # 1. Uscita CONTANTI (Utente) -> Sbloccata
        salva_su_db(user_id, data, descrizione, categoria, sottocategoria, importo,
                    controvalore_btc, valore_btc_eur, conto="BANCA", note=note,
                    valuta=valuta, importo_valuta_base=importo_valuta_base, tasso_cambio=tasso_cambio, bloccata=0)

        imp_cnt = -abs(importo)
        base_cnt = calcola_base_proporzionale(imp_cnt)
        btc_c, val_c = calcola_btc_proporzionale(base_cnt)

        # 2. Entrata BANCA (Gemella) -> Bloccata
        salva_su_db(user_id, data, "Giroconto: Versamento in banca", "Patrimonio & Finanze", "Trasferimento",
                    imp_cnt, btc_c, val_c, conto="CONTANTI",
                    valuta=valuta, importo_valuta_base=base_cnt, tasso_cambio=tasso_cambio, bloccata=1)
        return

    # Standard (Transazioni normali inserite dall'utente) -> Sbloccata
    salva_su_db(user_id, data, descrizione, categoria, sottocategoria, importo,
                controvalore_btc, valore_btc_eur, conto=conto, note=note,
                valuta=valuta, importo_valuta_base=importo_valuta_base, tasso_cambio=tasso_cambio, bloccata=0)
