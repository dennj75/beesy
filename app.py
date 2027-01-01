

from werkzeug.utils import secure_filename
from utils.security import decrypt_master_key, encrypt_data, decrypt_data
from utils.helpers import normalizza_importo, formatta_importo, VALUTE_SUPPORTATE, get_exchange_rate
from models import User

from utils.import_manager import anteprima_importazione_csv, anteprima_importazione_blink_csv
from utils.export import (
    genera_stringa_backup_json,
    esporta_csv, esporta_csv_per_mese, esporta_csv_lightning,
    esporta_csv_per_mese_lightning, esporta_csv_onchain, esporta_csv_per_mese_onchain
)
from utils.crypto import ottieni_valore_btc_eur, euro_to_btc, _carica_storico_btc_eur, aggiorna_prezzo_bitcoin
from db.db_utils import (
    DB_PATH, inizializza_db, get_db_connection, get_user_by_id, aggiorna_valuta_utente_db, inizializza_db, salva_su_db, leggi_transazioni_da_db,
    elimina_transazione_da_db, modifica_transazione_db, get_transazioni_con_saldo,
    salva_su_db_lightning, leggi_transazioni_da_db_lightning, modifica_transazione_db_lightning,
    elimina_transazione_da_db_lightning, get_transazioni_con_saldo_lightning,
    leggi_transazioni_da_db_onchain, salva_su_db_onchain, leggi_transazioni_filtrate_onchain,
    elimina_transazione_da_db_onchain, modifica_transazione_db_onchain,
    ripristino_database_completo, get_transazioni_con_saldo_onchain,
    get_spese_per_categoria_filtrate, get_entrate_per_sottocategoria, get_bilancio_periodo,
    pulisci_mese, registra_transazione_conto

)

import os
import io
import json
import sqlite3
import binascii
import hashlib
import base64
import time
import traceback
import uuid
from datetime import datetime, date
import secrets

# Flask & Estensioni
from flask import request, jsonify, redirect, url_for, flash, render_template
from flask_babel import Babel, _
from flask_babel import gettext as _
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from flask_login import LoginManager, login_required, UserMixin, current_user, login_remembered
from flask_wtf.csrf import CSRFProtect
from flask import session

# Crittografia & Nostr
from coincurve import PublicKey
from coincurve._libsecp256k1 import lib, ffi
from btclib.ecc import ssa
from hashlib import sha256
from dotenv import load_dotenv
from bech32 import convertbits, bech32_encode, bech32_decode

# Carica subito le variabili d'ambiente dal file .env
load_dotenv()
# Logica di Progetto (i tuoi moduli)

# --- CONFIGURAZIONE COSTANTI ---
VERSIONE_APP = "0.4.0"

CATEGORIE = {
    'Entrate': [
        'Cedole O Dividendi', 'Interessi attivi', 'Stipendio', 'Rimborso capitale investito',
        'Regalo', 'Donazioni', 'Claim giochi online', 'Plusvalenze Investimenti', 'Altro'
    ],
    'Abitazione': [
        'Affitto/Mutuo', 'Bollette: Luce', 'Bollette: acqua', 'Bollette: Gas',
        'Bollette: Rifiuti', 'Manutenzione', 'Spese condominiali', 'Assicurazione casa', 'IMU'
    ],
    'Alimentari': [
        'Supermercato', 'Ristorante - Bar', 'Spesa online', 'Altro'
    ],
    'Trasporti': [
        'Carburante', 'Mezzi pubblici', 'Manutenzione auto / moto', 'Assicurazione auto',
        'Bollo auto', 'Taxi / Uber', 'Noleggi', 'Parcheggi / pedaggi', 'Altro'
    ],
    'Spese Personali': [
        'Abbigliamento / Scarpe', 'Igiene personale', 'Parrucchiere / estetista',
        'Abbonamenti (Netflix, Spotify, ecc)', 'Libri / Riviste'
    ],
    'Tempo Libero': [
        'Cinema / Teatro / Eventi', 'Sport / Palestra', 'Viaggi / Vacanze',
        'Hobby / Collezioni', 'Giochi / App'
    ],
    'Patrimonio & Finanze': [
        'Commissioni bancarie', 'Interessi passivi', 'Minusvalenze investimenti', 'Imposte di bollo / IVAFE',
        'Acquisto Titoli/Fondi (Giroconto)', 'Versamento Pensione (Giroconto)', 'Investimento Crypto', 'Prelievo Contante'
    ],
    'Tasse & Stato': [
        'IRPEF (Saldo/Acconto)', 'Capital Gain (Tassazione)', 'Multe', 'Altro'
    ],
    'Lavoro & Studio': [
        'Ufficio / Coworking', 'Formazione / Corsi', 'Materiali didattici', 'Trasporti lavoro', 'Pasti lavoro'
    ],
    'Famiglia': [
        'Spese scolastiche', 'Abbigliamento bambino', 'Salute bambino', 'Giocattoli',
        'Baby sitter / Asilo', 'Regali fatti', 'Altro'
    ],
    'Salute': [
        'Farmacia', 'Visita medica', 'Assicurazione Sanitaria', 'Altro'
    ],
    'Imprevisti': [
        'Riparazioni urgenti', 'Emergenze', 'Sostituzione tech'
    ]
}
LISTA_CATEGORIE_UNICHE = [
    _('Entrate'), _('Cedole O Dividendi'), _('Interessi attivi'), _(
        'Stipendio'), _('Rimborso capitale investito'),
    _('Regalo'), _('Donazioni'), _('Claim giochi online'), _(
        'Plusvalenze Investimenti'), _('Altro'),
    _('Abitazione'), _(
        'Affitto/Mutuo'), _('Bollette: Luce'), _('Bollette: acqua'), _('Bollette: Gas'),
    _('Bollette: Rifiuti'), _('Manutenzione'), _(
        'Spese condominiali'), _('Assicurazione casa'), _('IMU'),
    _('Alimentari'), _('Supermercato'), _(
        'Ristorante - Bar'), _('Spesa online'),
    _('Trasporti'), _('Carburante'), _('Mezzi pubblici'), _(
        'Manutenzione auto / moto'), _('Assicurazione auto'),
    _('Bollo auto'), _('Taxi / Uber'), _('Noleggi'), _('Parcheggi / pedaggi'),
    _('Spese Personali'), _(
        'Abbigliamento / Scarpe'), _('Igiene personale'), _('Parrucchiere / estetista'),
    _('Abbonamenti (Netflix, Spotify, ecc)'), _('Libri / Riviste'),
    _('Tempo Libero'), _(
        'Cinema / Teatro / Eventi'), _('Sport / Palestra'), _('Viaggi / Vacanze'),
    _('Hobby / Collezioni'), _('Giochi / App'),
    _('Patrimonio & Finanze'), _('Commissioni bancarie'), _(
        'Interessi passivi'), _('Minusvalenze investimenti'),
    _('Imposte di bollo / IVAFE'), _('Acquisto Titoli/Fondi (Giroconto)'), _(
        'Versamento Pensione (Giroconto)'),
    _('Investimento Crypto'), _('Prelievo Contante'),
    _('Tasse & Stato'), _(
        'IRPEF (Saldo/Acconto)'), _('Capital Gain (Tassazione)'), _('Multe'),
    _('Lavoro & Studio'), _(
        'Ufficio / Coworking'), _('Formazione / Corsi'), _('Materiali didattici'),
    _('Trasporti lavoro'), _('Pasti lavoro'),
    _('Famiglia'), _('Spese scolastiche'), _(
        'Abbigliamento bambino'), _('Salute bambino'), _('Giocattoli'),
    _('Baby sitter / Asilo'), _('Regali fatti'),
    _('Salute'), _('Farmacia'), _('Visita medica'), _('Assicurazione Sanitaria'),
    _('Imprevisti'), _('Riparazioni urgenti'), _(
        'Emergenze'), _('Sostituzione tech')
]

# --- INIZIALIZZAZIONE FLASK ---
app = Flask(__name__)
app.config['DB_PATH'] = DB_PATH
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'default-key-per-test')
app.jinja_env.globals['get_exchange_rate'] = get_exchange_rate

app.jinja_env.filters['formatta_importo'] = formatta_importo

# Cookie & CSRF Settings
app.config['WTF_CSRF_ENABLED'] = True
csrf = CSRFProtect(app)

# Nota: Se riscontri problemi con il Login in locale (127.0.0.1),
# imposta SESSION_COOKIE_SECURE solo quando BEESY_ENV è 'production'
if os.environ.get('BEESY_ENV') == 'production':
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_SECURE"] = True

# --- TRADUZIONI & BABEL ---


def get_locale():
    # return 'en'
    return request.accept_languages.best_match(['it', 'en', 'zh'])


babel = Babel(app, locale_selector=get_locale)


def traduci_voce(testo):
    # Traduzione dinamica usando Babel
    return _(testo)

# Unico Context Processor per iniettare le variabili nei Template HTML


@app.context_processor
def inject_global_vars():
    return dict(
        traduci=traduci_voce,
        CATEGORIE=CATEGORIE,
        versione_beesy=VERSIONE_APP,
        beesy_env=os.environ.get('BEESY_ENV', 'production')
    )


@app.after_request
def add_header(response):
    response.headers['ngrok-skip-browser-warning'] = 'true'
    return response

# --- INIZIALIZZAZIONE AUTOMATICA DATABASE ---


def setup_application():
    """Crea le cartelle necessarie e assicura la presenza di tutte le tabelle nel DB."""
    os.makedirs(os.path.join('static', 'img'), exist_ok=True)

    if not os.path.exists(DB_PATH):
        print("🟡 Database non trovato. Inizializzazione in corso...")
        inizializza_db()
        print("🟢 Database creato con successo!")
    else:
        print("🔵 Database esistente rilevato. Eseguo controllo aggiornamenti...")
        inizializza_db()


# Esegui il setup prima di far partire il server
with app.app_context():
    setup_application()


@app.route('/test-amber')
@app.route('/test-amber<path:extra>')
def test_amber(extra=None):
    # Passiamo 'extra' (che contiene la chiave o la firma) direttamente al template
    return render_template('test_amber.html', extra_data=extra)
# ----------------------------------------------------


@app.get("/api/challenge")
def get_challenge():
    challenge = binascii.hexlify(os.urandom(32)).decode()
    timestamp = int(time.time())
    session["challenge"] = challenge
    session["challenge_timestamp"] = timestamp
    return {"challenge": challenge, "timestamp": timestamp}


@app.route('/login_nostr')
def login_nostr():
    return render_template('login_nostr.html')


def npub_to_hex(npub):
    hrp, data = bech32_decode(npub)
    decoded = convertbits(data, 5, 8, False)
    return bytes(decoded).hex()


def hex_to_npub(hex_str):
    try:
        data = bytes.fromhex(hex_str)
        converted = convertbits(data, 8, 5)
        return bech32_encode("npub", converted)
    except Exception as e:
        print(f"Errore conversione HEX->NPUB: {e}")
        return hex_str


@app.post("/api/verify")
@csrf.exempt
def verify_signature():
    body = request.json
    event = body["event"]
    npub_hex = body["npub"]

    # --- AGGIUNTA PER COMPATIBILITÀ AMBER (MOBILE) ---
    if "id" not in event:
        serialized_array = [0, event["pubkey"], event["created_at"],
                            event["kind"], event["tags"], event["content"]]
        serialized_str = json.dumps(
            serialized_array, separators=(',', ':'), ensure_ascii=False)
        event["id"] = sha256(serialized_str.encode('utf-8')).hexdigest()
    # --------------------------------------------------

    # Verifica presenza challenge
    challenge = session.get("challenge")
    timestamp_challenge = session.get("challenge_timestamp")

    if not challenge:
        return {"ok": False, "error": "no challenge"}, 400

    if event["content"] != challenge:
        return {"ok": False, "error": "content mismatch"}, 400

    try:
        # --- VERIFICA FIRMA ---
        pubkey_xonly = bytes.fromhex(event["pubkey"])
        sig_bytes = bytes.fromhex(event["sig"])
        event_id_bytes = bytes.fromhex(event["id"])

        ctx = lib.secp256k1_context_create(lib.SECP256K1_CONTEXT_NONE)
        xonly_pubkey = ffi.new('secp256k1_xonly_pubkey *')

        parse_result = lib.secp256k1_xonly_pubkey_parse(
            ctx, xonly_pubkey, pubkey_xonly)
        if parse_result != 1:
            lib.secp256k1_context_destroy(ctx)
            return {"ok": False, "error": "invalid pubkey"}, 400

        result = lib.secp256k1_schnorrsig_verify(
            ctx, sig_bytes, event_id_bytes, 32, xonly_pubkey)
        lib.secp256k1_context_destroy(ctx)

        if result == 1:
            print(f"✅ Firma verificata per: {npub_hex[:10]}...")

            # --- GESTIONE UTENTE NEL DATABASE ---
            from flask_login import login_user
            from db.db_utils import get_user_by_npub, create_user_from_npub

            # 1. Cerca l'utente (nel DB pulito dopo bonifica)
            user_row = get_user_by_npub(npub_hex)

            # 2. Se non esiste, lo creiamo ora
            if not user_row:
                real_npub = hex_to_npub(npub_hex)
                print(f"📝 Nuovo utente rilevato, creazione in corso...")
                create_user_from_npub(npub_hex, real_npub)
                # Ricarica dopo creazione
                user_row = get_user_by_npub(npub_hex)

            # 3. Ora user_row NON può essere None. Facciamo il login.
            if user_row:
                # user_row[0] è l'ID, user_row[1] è lo username, user_row[3] è l'npub
                # Passiamo tutto a SimpleUser
                user = SimpleUser(
                    id=user_row[0], username=user_row[1], npub=user_row[3])
                login_user(user, remember=True)

                print(f"🚀 Login completato con successo!")
                return {"ok": True}
            else:
                return {"ok": False, "error": "Errore creazione database"}, 500

        else:
            print("❌ Firma non valida")
            return {"ok": False, "error": "invalid signature"}, 401

    except Exception as e:
        print(f"❌ Errore critico: {str(e)}")
        traceback.print_exc()
        return {"ok": False, "error": str(e)}, 400


# LOGIN: inizializzazione minimale di Flask-Login
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.init_app(app)


# Minimal user loader so `current_user` is available in templates
class SimpleUser(UserMixin):
    def __init__(self, id, username, npub=None):
        self.id = id
        self.username = username
        self.npub = npub  # Aggiungiamo il campo npub


@login_manager.user_loader
def load_user(user_id):
    row = get_user_by_id(int(user_id))
    if not row:
        return None
    # Usiamo il metodo from_db_row che abbiamo aggiornato in auth.py
    # che ora include anche encrypted_master_key
    return User.from_db_row(row)


@app.route('/')
@login_required
def home():
    aggiorna_prezzo_bitcoin()
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    # 1. Recupero valuta e simbolo dell'utente
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(valuta_utente, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta

    # Tasso di cambio se la valuta non è EUR
    tasso_fiat = float(get_exchange_rate('EUR', valuta_utente)
                       or 1.0) if valuta_utente != 'EUR' else 1.0

    # 2. Recupero dati dai vari wallet
    dati, banca_eur, contanti_eur, s_inv_eur, s_pen_eur, saldo_totale_eur_base, btc_da_eur = get_transazioni_con_saldo(
        current_user.id)
    dati_lightning, saldo_totale_satoshi, saldo_eur_lightning_base = get_transazioni_con_saldo_lightning(
        current_user.id)
    dati_onchain, saldo_totale_btc = get_transazioni_con_saldo_onchain(
        current_user.id)

    # 3. RECUPERO PREZZO BTC LIVE IN EUR
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT prezzo_eur FROM prezzi_btc ORDER BY data DESC LIMIT 1")
    prezzo_record = cursor.fetchone()
    prezzo_attuale_btc_eur = float(prezzo_record[0]) if (
        prezzo_record and prezzo_record[0] is not None) else 0.0
    conn.close()

    # Prezzo BTC convertito nella valuta utente (es. USD o EUR)
    prezzo_attuale_btc_utente = prezzo_attuale_btc_eur * tasso_fiat

    # 4. Conversioni FIAT nella valuta dell'utente
    banca = banca_eur * tasso_fiat
    contanti = contanti_eur * tasso_fiat

    # Asset investiti
    s_inv = abs(s_inv_eur) * tasso_fiat
    s_pen = abs(s_pen_eur) * tasso_fiat

    # Subtotali patrimoniali
    liquidita_totale = banca + contanti
    patrimonio_investito = s_inv + s_pen

    # Saldo totale Fiat reale
    saldo_totale_eur = liquidita_totale + patrimonio_investito

    # 5. Wallet Crypto - Costi Storici (convertiti in valuta utente)
    saldo_eur_lightning = saldo_eur_lightning_base * tasso_fiat
    saldo_eur_onchain_base = sum(
        float(t.get('controvalore_eur', 0) or 0) for t in dati_onchain)
    saldo_eur_onchain = saldo_eur_onchain_base * tasso_fiat

    # 6. Valore ATTUALE LIVE dei wallet crypto nella valuta dell'utente
    # Per On-chain: usiamo la somma esatta dei controvalori live delle transazioni (allineato al 100% con la tabella)
    valore_attuale_onchain = sum(
        (
            (float(t.get('importo_btc', 0) or 0) - abs(float(t.get('fee', 0) or 0)))
            if float(t.get('importo_btc', 0) or 0) >= 0
            else float(t.get('importo_btc', 0) or 0)
        ) * prezzo_attuale_btc_utente
        for t in dati_onchain
    )

    # Per Lightning: calcolo basato sui Satoshi totali
    valore_attuale_lightning = (
        saldo_totale_satoshi / 100000000.0) * prezzo_attuale_btc_utente

    # Patrimonio totale NET WORTH (Fiat + Valore LIVE Crypto)
    net_worth_totale = saldo_totale_eur + \
        valore_attuale_lightning + valore_attuale_onchain

    # 7. Controvalore dinamico BTC per i fondi FIAT
    if prezzo_attuale_btc_utente > 0:
        controvalore_btc_reale = saldo_totale_eur / prezzo_attuale_btc_utente
    else:
        controvalore_btc_reale = 0.0

    # 8. Dati per il grafico
    labels_grafico = [
        _('Disponibilità (Banca/Contanti)'),
        _('Investimenti/Pensione'),
        _('Lightning'),
        _('On-chain')
    ]
    valori_grafico = [
        round(liquidita_totale, 2),
        round(patrimonio_investito, 2),
        round(valore_attuale_lightning, 2),
        round(valore_attuale_onchain, 2)
    ]

    extra_data = [
        f"{controvalore_btc_reale:.8f} BTC" if controvalore_btc_reale else "N/A",
        "N/A",
        f"{int(saldo_totale_satoshi)} SATS" if saldo_totale_satoshi else "N/A",
        f"{saldo_totale_btc:.8f} BTC" if saldo_totale_btc else "N/A"
    ]

    # 9. Rendimento Crypto (Valore LIVE Attuale - Costo Storico Salvato)
    rendimento_onchain = valore_attuale_onchain - saldo_eur_onchain
    percentuale_onchain = (
        rendimento_onchain / saldo_eur_onchain * 100) if saldo_eur_onchain > 0 else 0.0

    rendimento_lightning = valore_attuale_lightning - saldo_eur_lightning
    percentuale_lightning = (
        rendimento_lightning / saldo_eur_lightning * 100) if saldo_eur_lightning > 0 else 0.0

    # Totale combinato Bitcoin
    totale_btc_cumulativo = saldo_totale_btc + \
        (saldo_totale_satoshi / 100000000.0)

    return render_template('index.html',
                           banca=banca,
                           contanti=contanti,
                           s_inv=s_inv,
                           s_pen=s_pen,
                           liquidita_totale=liquidita_totale,
                           patrimonio_investito=patrimonio_investito,
                           saldo_totale_eur=saldo_totale_eur,
                           saldo_btc_da_eur=controvalore_btc_reale,
                           saldo_totale_satoshi=saldo_totale_satoshi,
                           valore_attuale_lightning=valore_attuale_lightning,
                           saldo_eur_lightning=saldo_eur_lightning,
                           saldo_totale_btc=saldo_totale_btc,
                           valore_attuale_onchain=valore_attuale_onchain,
                           saldo_eur_onchain=saldo_eur_onchain,
                           net_worth_totale=net_worth_totale,
                           labels_grafico=labels_grafico,
                           valori_grafico=valori_grafico,
                           extra_data=extra_data,
                           rendimento_onchain=rendimento_onchain,
                           percentuale_onchain=percentuale_onchain,
                           rendimento_lightning=rendimento_lightning,
                           percentuale_lightning=percentuale_lightning,
                           simbolo_valuta=simbolo_valuta,
                           beesy_env=os.environ.get('BEESY_ENV', 'production'),
                           totale_btc_cumulativo=totale_btc_cumulativo
                           )


@app.route('/transazioni')
@login_required
def transazioni():
    user_id = current_user.id

    # 1. Recupero valuta e tasso di cambio dell'utente (EUR -> valuta_utente)
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    # Recuperiamo il tasso reale (o 1.0 se EUR)
    tasso_fiat = float(get_exchange_rate('EUR', valuta_utente)
                       or 1.0) if valuta_utente != 'EUR' else 1.0

    # 2. Recuperiamo i saldi base dal DB (tutti in EUR)
    dati, banca_base, contanti_base, invest_base, pen_base, saldo_totale_eur_base, btc_eur = get_transazioni_con_saldo(
        user_id)

    # 3. Convertiamo TUTTI i saldi base nella valuta utente
    banca = banca_base * tasso_fiat
    contanti = contanti_base * tasso_fiat
    invest = invest_base * tasso_fiat
    pen = pen_base * tasso_fiat

    # Saldo totale convertito
    saldo_totale_fiat = banca + contanti + invest + pen

    # Ordiniamo la lista 'dati' per data decrescente e id decrescente
    dati_ordinati = [
        dict(r) for r in sorted(dati, key=lambda x: (x['data'], x['id']), reverse=True)
    ]

    for t in dati_ordinati:
        base_eur = float(
            t.get('importo_valuta_base')
            if t.get('importo_valuta_base') is not None
            else (t.get('importo') or 0.0)
        )
        t['importo_in_valuta_utente'] = base_eur * tasso_fiat

    return render_template(
        'transazioni.html',
        transazioni=dati_ordinati,
        banca=banca,
        contanti=contanti,
        saldo_investimenti=invest,
        saldo_pensione=pen,
        saldo_totale_eur=saldo_totale_fiat,
        saldo_btc_da_eur=btc_eur,
        tasso_utente=tasso_fiat
    )


@app.route('/nuova_transazione', methods=['GET', 'POST'])
@login_required
def nuova_transazione():
    if request.method == 'POST':
        # 1) Controllo anti-doppio invio / refresh tramite token
        token_form = request.form.get('tx_token', '')
        tokens_validi = session.get('tx_tokens', [])
        if not token_form or token_form not in tokens_validi:
            flash(_("Invio già elaborato o sessione scaduta."), "info")
            return redirect(url_for('transazioni'))
        tokens_validi.remove(token_form)
        session['tx_tokens'] = tokens_validi

        data = request.form['data']
        descrizione = request.form['descrizione']
        categoria = request.form['categoria']
        sottocategoria = request.form.get('sottocategoria', '')
        conto = request.form['conto']
        note = request.form.get('note', '')

        valuta_utente = getattr(
            current_user, 'default_currency', 'EUR') or 'EUR'
        valuta_spesa = request.form.get('valuta', valuta_utente).upper()

        try:
            importo_normalizzato = normalizza_importo(request.form['importo'])
            if importo_normalizzato is None:
                flash(_("Importo non valido"), "error")
                return redirect(url_for('nuova_transazione'))

            importo_assoluto = abs(float(importo_normalizzato))

            # Entrate POSITIVE, Spese NEGATIVE
            if categoria.strip().lower() == 'entrate':
                importo_finale = importo_assoluto
            else:
                importo_finale = -importo_assoluto

            # 🎯 NORMALIZZAZIONE IN EURO BASE NEL DATABASE:
            if valuta_spesa == 'EUR':
                tasso_cambio = 1.0
                importo_valuta_base = importo_finale
            else:
                # Tasso EUR -> valuta_spesa (es. EUR -> USD = 1.1253)
                tasso_fiat_dir = float(get_exchange_rate(
                    'EUR', valuta_spesa) or 1.1253)
                tasso_form = request.form.get('tasso_cambio')

                if tasso_form and float(tasso_form) > 0:
                    tasso_cambio = float(tasso_form)
                    # Se l'utente inserisce un tasso manuale
                    importo_valuta_base = importo_finale / tasso_cambio
                else:
                    tasso_cambio = tasso_fiat_dir
                    # Convertiamo l'importo speso nella base EUR dividendo per il tasso
                    importo_valuta_base = importo_finale / tasso_fiat_dir

            # Calcolo controvalore BTC
            valore_btc_eur = ottieni_valore_btc_eur(data)
            controvalore_btc = euro_to_btc(
                importo_valuta_base, valore_btc_eur) if valore_btc_eur else None

            registra_transazione_conto(
                current_user.id, data, descrizione, categoria, sottocategoria, importo_finale,
                controvalore_btc=controvalore_btc, valore_btc_eur=valore_btc_eur,
                conto=conto, note=note, valuta=valuta_spesa,
                importo_valuta_base=importo_valuta_base, tasso_cambio=tasso_cambio
            )

            return redirect(url_for('transazioni'))
        except ValueError:
            return "Importo non valido", 400

    # 2) Generazione token per il GET (form appena aperto)
    tx_token = uuid.uuid4().hex
    tokens_validi = session.get('tx_tokens', [])
    tokens_validi.append(tx_token)
    session['tx_tokens'] = tokens_validi[-10:]

    valuta_default = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    return render_template(
        'nuova_transazione.html',
        valute=VALUTE_SUPPORTATE,
        valuta_default=valuta_default,
        tx_token=tx_token,
        transazione=[None, None, None, '', '', '', None, None],
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE))


@app.route('/elimina_transazione/<int:id_transazione>', methods=['POST'])
@login_required
def elimina_transazione_eur(id_transazione):
    user_id = current_user.id

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 1. Recuperiamo i dati della transazione da eliminare per trovare la gemella
    cursor.execute(
        "SELECT data, importo, bloccata FROM transazioni WHERE id=? AND user_id=?", (id_transazione, user_id))
    row = cursor.fetchone()

    if not row:
        conn.close()
        flash("Transazione non trovata", "error")
        return redirect(url_for('transazioni'))

    data_tx, importo_tx, bloccata_tx = row[0], row[1], row[2]

    # Se la transazione è bloccata (e non sbloccabile), blocchiamo l'eliminazione
    if bloccata_tx == 1:
        conn.close()
        flash("Impossibile eliminare: la transazione è bloccata 🔒", "error")
        return redirect(url_for('transazioni'))

    # 2. Elimina la transazione principale
    cursor.execute(
        "DELETE FROM transazioni WHERE id=? AND user_id=?", (id_transazione, user_id))

    # 3. CERCA ED ELIMINA ANCHE LA GEMELLA (Partita doppia: importo opposto nella stessa data)
    importo_opposto = -importo_tx
    cursor.execute("""
        DELETE FROM transazioni 
        WHERE user_id=? AND data=? AND abs(importo - ?) < 0.01 AND id != ?
    """, (user_id, data_tx, importo_opposto, id_transazione))

    conn.commit()
    conn.close()

    flash("Transazione (e relativa gemella) eliminata con successo", "success")
    return redirect(url_for('transazioni'))


@app.route('/elimina_selezionate', methods=['POST'])
@login_required
def elimina_selezionate():
    user_id = current_user.id
    ids_da_eliminare = request.form.getlist('id_selezionate')

    if not ids_da_eliminare:
        flash("Nessuna transazione selezionata.", "warning")
        return redirect(url_for('transazioni'))

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    eliminate_principali = 0
    eliminate_gemelle = 0

    for tx_id in ids_da_eliminare:
        # 1. Recupera i dati della transazione
        cursor.execute(
            "SELECT data, importo, bloccata FROM transazioni WHERE id=? AND user_id=?", (tx_id, user_id))
        row = cursor.fetchone()

        if row:
            data_tx, importo_tx, bloccata_tx = row[0], row[1], row[2]

            # Salta se per caso è una transazione bloccata
            if bloccata_tx == 1:
                continue

            # 2. Elimina la transazione principale
            cursor.execute(
                "DELETE FROM transazioni WHERE id=? AND user_id=?", (tx_id, user_id))
            eliminate_principali += 1

            # 3. Cerca ed elimina a cascata la gemella (partita doppia)
            importo_opposto = -importo_tx
            cursor.execute("""
                SELECT id FROM transazioni 
                WHERE user_id=? AND data=? AND abs(importo - ?) < 0.01 AND id != ?
            """, (user_id, data_tx, importo_opposto, tx_id))
            gemella = cursor.fetchone()

            if gemella:
                cursor.execute(
                    "DELETE FROM transazioni WHERE id=?", (gemella[0],))
                eliminate_gemelle += 1

    conn.commit()
    conn.close()

    # Messaggio dinamico e intelligente!
    if eliminate_gemelle > 0:
        flash(
            f"✅ Eliminate con successo {eliminate_principali} transazioni e {eliminate_gemelle} relative gemelle.", "success")
    else:
        flash(
            f"✅ Eliminate con successo {eliminate_principali} transazioni.", "success")

    return redirect(url_for('transazioni'))


@app.route('/modifica-transazione/<int:id_transazione>', methods=['GET', 'POST'])
@login_required
def modifica_transazione_eur(id_transazione):
    # 1. Recupero la transazione per assicurarmi che esista
    transazioni = leggi_transazioni_da_db(current_user.id)
    t = next((tr for tr in transazioni if tr["id"] == id_transazione), None)

    if t is None:
        flash("Transazione non trovata", "error")
        return redirect(url_for('transazioni'))

    # 🔒 CONTROLLO DI SICUREZZA: Se è bloccata, blocchiamo l'accesso alla modifica
    if t.get('bloccata', 0) == 1:
        flash("Questa transazione è bloccata e non può essere modificata 🔒", "error")
        return redirect(url_for('transazioni'))

    # Valuta base di preferenza dell'utente (default a EUR se non impostata)
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    # --- SE L'UTENTE PREME SALVA (POST) ---
    if request.method == 'POST':
        # Doppio controllo di sicurezza in POST nel caso di invio forzato
        if t.get('bloccata', 0) == 1:
            flash("Operazione negata: la transazione è bloccata 🔒", "error")
            return redirect(url_for('transazioni'))

        data = request.form['data']
        data_competenza = (request.form.get(
            'data_competenza') or '').strip() or None
        descrizione = request.form['descrizione']
        categoria = request.form['categoria']
        sottocategoria = request.form['sottocategoria']
        conto = request.form['conto'].strip().upper()
        note = request.form.get('note', '')

        # NUOVI CAMPI MULTI-VALUTA
        valuta = request.form.get('valuta', valuta_utente).upper()
        tasso_input = request.form.get('tasso_cambio', '').strip()

        importo_normalizzato = normalizza_importo(request.form['importo'])

        if "INVESTIMENTI" in conto:
            conto = "INVESTIMENTI"
        if "PENSIONE" in conto:
            conto = "PENSIONE"
        if importo_normalizzato is None:
            flash("Importo non valido", "error")
            return redirect(url_for('modifica_transazione_eur', id_transazione=id_transazione))

        # --- GESTIONE SEGNO CORRETTO PER IL DB ---
        valore_assoluto = abs(float(importo_normalizzato))

        if categoria.strip().lower() == 'entrate':
            importo = valore_assoluto
        else:
            importo = -valore_assoluto

        vecchio_importo = t['importo']
        vecchia_data = t['data']

        # --- GESTIONE TASSO DI CAMBIO E CONVERSIONE IN VALUTA BASE UTENTE ---
        if valuta == valuta_utente:
            tasso_cambio = 1.0
            importo_valuta_base = importo
        else:
            if tasso_input:
                try:
                    tasso_cambio = float(tasso_input.replace(',', '.'))
                except ValueError:
                    tasso_cambio = get_exchange_rate(
                        valuta, valuta_utente, date_str=data) or 1.0
            else:
                tasso_cambio = get_exchange_rate(
                    valuta, valuta_utente, date_str=data) or 1.0

            importo_valuta_base = importo * tasso_cambio if tasso_cambio else importo

        # --- UNICA CONNESSIONE PER TUTTO ---
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        try:
            # 1. Calcolo BTC sul controvalore in valuta base
            valore_btc_eur = ottieni_valore_btc_eur(data)
            controvalore_btc = euro_to_btc(
                importo_valuta_base, valore_btc_eur) if valore_btc_eur else 0.0

            # 2. Aggiornamento della transazione PRINCIPALE
            cursor.execute("""
                UPDATE transazioni
                SET data=?, data_competenza=?, descrizione=?, categoria=?, sottocategoria=?,
                    importo=?, conto=?, note=?, valore_btc_eur=?, controvalore_btc=?,
                    valuta=?, importo_valuta_base=?, tasso_cambio=?
                WHERE id=? AND user_id=?
            """, (data, data_competenza, descrizione, categoria, sottocategoria,
                  importo, conto, note, valore_btc_eur, controvalore_btc,
                  valuta, importo_valuta_base, tasso_cambio,
                  id_transazione, current_user.id))

            # 3. LOGICA GEMELLA (PARTITA DOPPIA)
            importo_da_cercare = -vecchio_importo
            cursor.execute("""
                SELECT id FROM transazioni
                WHERE user_id=? AND data=? AND abs(importo - ?) < 0.01 AND id != ?
            """, (current_user.id, vecchia_data, importo_da_cercare, id_transazione))

            gemella_row = cursor.fetchone()

            if gemella_row:
                id_gemella = gemella_row[0]
                importo_gemella = -importo
                importo_valuta_base_gemella = -importo_valuta_base
                controvalore_btc_gemella = -controvalore_btc

                cursor.execute("""
                    UPDATE transazioni
                    SET data=?, descrizione=?, importo=?, note=?,
                        valore_btc_eur=?, controvalore_btc=?,
                        valuta=?, importo_valuta_base=?, tasso_cambio=?
                    WHERE id=? AND user_id=?
                """, (data, descrizione, importo_gemella, note,
                      valore_btc_eur, controvalore_btc_gemella,
                      valuta, importo_valuta_base_gemella, tasso_cambio,
                      id_gemella, current_user.id))
                flash("Aggiornata anche la transazione gemella!", "info")

            conn.commit()
            flash("Transazione modificata con successo!", "success")

        except Exception as e:
            conn.rollback()
            flash(f"Errore durante l'aggiornamento: {e}", "error")
        finally:
            conn.close()

        return redirect(url_for('transazioni'))

    # --- SE L'UTENTE ENTRA NELLA PAGINA (GET) ---
    transazione_dict = {
        "id": t["id"], "data": t["data"],
        "data_competenza": t.get("data_competenza") or "",
        "descrizione": t["descrizione"],
        "categoria": t["categoria"], "sottocategoria": t["sottocategoria"],
        "importo": abs(t["importo"]),
        "conto": t["conto"], "note": t.get("note", ""),
        "valuta": t.get("valuta", valuta_utente),
        "tasso_cambio": t.get("tasso_cambio", 1.0)
    }

    return render_template(
        'modifica_transazione.html',
        transazione=transazione_dict,
        valute=VALUTE_SUPPORTATE,
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE)
    )


@app.route('/toggle_lock/<int:tx_id>')
@login_required
def toggle_lock(tx_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Controlliamo lo stato e se appartiene all'utente
    cursor.execute(
        'SELECT bloccata FROM transazioni WHERE id = ? AND user_id = ?', (tx_id, current_user.id))
    row = cursor.fetchone()

    if row:
        stato_attuale = row[0] if row[0] is not None else 0

        # OPZIONALE MA CONSIGLIATO: Se vuoi impedire del tutto lo sblocco manuale di certe transazioni,
        # puoi decidere che una volta bloccate non si sbloccano più, oppure permettere il toggle solo se
        # non sono transazioni di sistema. Per ora, se vuoi che il lucchetto chiuso sia intoccabile:
        if stato_attuale == 1:
            flash(
                "Questa transazione è gestita automaticamente dal sistema e non può essere sbloccata 🔒", "error")
            conn.close()
            return redirect(request.referrer or url_for('transazioni'))

        nuovo_stato = 1 if stato_attuale == 0 else 0

        cursor.execute(
            'UPDATE transazioni SET bloccata = ? WHERE id = ?', (nuovo_stato, tx_id))
        conn.commit()

    conn.close()
    return redirect(request.referrer or url_for('transazioni'))


@app.route('/backup-protetto', methods=['GET', 'POST'])
@login_required
@csrf.exempt
def backup_protetto():
    # Generiamo il timestamp una volta sola per entrambi i flussi
    data_str = datetime.now().strftime("%Y%m%d_%H%M")

    # --- FLUSSO NOSTR ---
    if current_user.auth_type == 'nostr':
        firma_nostr = request.args.get(
            'signature') or request.args.get('result')

        if firma_nostr and len(str(firma_nostr)) > 60:
            # Per Nostr scarichiamo il JSON in chiaro (per ora)
            json_data = genera_stringa_backup_json(current_user.id)
            buffer = io.BytesIO(json_data.encode('utf-8'))
            buffer.seek(0)

            # Nome file uniforme anche per Nostr
            nome_file_nostr = f"beesy_backup_{current_user.username}_{data_str}.json"
            return send_file(
                buffer,
                as_attachment=True,
                download_name=nome_file_nostr,
                mimetype="application/json"
            )
        return render_template('backup_confirm.html')

    # --- FLUSSO TRADIZIONALE ---
    if request.method == 'POST':
        password = request.form.get('password')
        print(
            f"DEBUG: Tentativo backup tradizionale per {current_user.username}")

        # FORZIAMO la decriptazione via password ignorando il tipo utente
        # Assicurati che decrypt_master_key accetti questi due parametri
        try:
            m_key = decrypt_master_key(current_user, password)
        except Exception as e:
            print(f"ERRORE CRITICO DECRIPT: {e}")
            m_key = None

        if not m_key:
            print("DEBUG: La Master Key non è stata sbloccata.")
            flash("Password errata! Impossibile sbloccare la Master Key.", "error")
            return redirect(url_for('backup_protetto'))

        print("✅ Master Key sbloccata con successo!")
        json_data = genera_stringa_backup_json(current_user.id)
        json_criptato = encrypt_data(json_data, m_key)

        buffer = io.BytesIO(json_criptato.encode('utf-8'))
        buffer.seek(0)

        # Nome file uniforme con estensione .enc per i file criptati
        nome_file_enc = f"beesy_backup_{current_user.username}_{data_str}.json.enc"

        return send_file(
            buffer,
            as_attachment=True,
            download_name=nome_file_enc,
            mimetype="application/octet-stream"
        )
    return render_template('backup_confirm.html')


@app.route('/ripristino-protetto', methods=['GET', 'POST'])
@login_required
@csrf.exempt
def ripristino_protetto():
    if request.method == 'POST':
        password_o_firma = request.form.get('password')
        # AGGIUNGI QUESTO SOLO PER TEST:
        print(
            f"DEBUG: Password ricevuta lunga {len(password_o_firma)} caratteri")
        file = request.files.get('backup_file')

        if not file or not password_o_firma:
            flash("File e password/firma mancanti!", "error")
            return redirect(url_for('ripristino_protetto'))

        try:
            # 1. Leggiamo il contenuto del file
            raw_content = file.read().decode('utf-8')
            print(f"DEBUG: File letto, lunghezza: {len(raw_content)}")

            # 2. Gestione differenziata
            if current_user.auth_type == 'nostr':
                print("DEBUG: Utente Nostr - Caricamento diretto JSON")
                data = json.loads(raw_content)
            else:
                print(
                    "DEBUG: Utente Tradizionale - Controllo se il file è in chiaro o criptato")
                try:
                    # PROVA A LEGGERE DIRETTAMENTE (Se è il backup in chiaro di debug)
                    data = json.loads(raw_content)
                    print("DEBUG: File in chiaro rilevato, procedo senza decriptazione")
                except json.JSONDecodeError:
                    # SE FALLISCE, ALLORA PROVA A DECRIPTARLO (Procedura normale)
                    print("DEBUG: File criptato rilevato, avvio decriptazione")
                    m_key = decrypt_master_key(current_user, password_o_firma)
                    if not m_key:
                        flash("Password errata!", "error")
                        return redirect(url_for('ripristino_protetto'))

                    decrypted_json = decrypt_data(raw_content, m_key)
                    if not decrypted_json:
                        print("DEBUG: Fallimento decrypt_data")
                        flash("Impossibile decriptare il file.", "error")
                        return redirect(url_for('ripristino_protetto'))
                    data = json.loads(decrypted_json)

            # 3. Scrittura nel Database
            successo = ripristino_database_completo(current_user.id, data)

            if successo:
                print("✅ RIPRISTINO: Database aggiornato con successo!")
                flash("🔥 Cronologia ripristinata correttamente!", "success")
                return redirect(url_for('home'))
            else:
                print("❌ RIPRISTINO: Errore durante la scrittura delle tabelle")
                flash("Errore tecnico nel database.", "error")

        except json.JSONDecodeError:
            print("❌ ERRORE: Il file non è un JSON valido!")
            flash("Il file caricato non è valido o è corrotto.", "error")
        except Exception as e:
            print(f"❌ ERRORE CRITICO: {str(e)}")
            flash(f"Errore imprevisto: {str(e)}", "error")

    return render_template('ripristino_protetto.html')


@app.route('/scarica-csv')
@login_required
def scarica_csv():
    nome_file = 'exports/transazioni.csv'
    # Genera il csv aggiornato filtrato per utente
    esporta_csv(nome_file, user_id=current_user.id)
    return send_file(nome_file, as_attachment=True, download_name=f"transazioni.csv")


app.route('/scarica-csv-mese', methods=['GET', 'POST'])


@app.route('/scarica-csv-mese', methods=['GET', 'POST'])
@login_required
def scarica_csv_per_mese():
    if request.method == 'POST':
        mese = request.form.get('mese')  # esempio formato YYYY-MM

        if not mese or len(mese) != 7 or not mese[:4].isdigit() or mese[4] != '-' or not mese[5:].isdigit():
            flash("⚠️ Formato mese non valido. Usa YYYY-MM.", "danger")
            return redirect(url_for('scarica_csv_per_mese'))

        # Assicuriamoci che la cartella exports esista
        export_dir = os.path.join(os.getcwd(), 'exports')
        if not os.path.exists(export_dir):
            os.makedirs(export_dir)

        nome_file = os.path.join(export_dir, f"transazioni_{mese}.csv")

        # Genera il csv aggiornato filtrato per utente
        try:
            esporta_csv_per_mese(mese, user_id=current_user.id)
        except Exception as e:
            print(f"Errore durante l'esportazione CSV: {e}")

        # Controllo di sicurezza: verifichiamo che il file esista e non sia vuoto
        if os.path.exists(nome_file) and os.path.getsize(nome_file) > 0:
            return send_file(nome_file, as_attachment=True, download_name=f"transazioni_{mese}.csv")
        else:
            flash(
                f"⚠️ Nessuna transazione trovata per il mese {mese}.", "warning")
            return redirect(url_for('scarica_csv_per_mese'))

    return render_template('scarica_csv_per_mese.html')


@app.route('/transazioni_lightning')
@login_required
def transazioni_lightning():
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    # Gestione del simbolo valuta da VALUTE_SUPPORTATE
    info_valuta = VALUTE_SUPPORTATE.get(valuta_utente, {'simbolo': '$'})
    simbolo_valuta = info_valuta.get('simbolo', '$') if isinstance(
        info_valuta, dict) else info_valuta

    transazioni = leggi_transazioni_da_db_lightning(current_user.id)
    saldo_totale_satoshi = sum(int(t.get('satoshi', 0) or 0)
                               for t in transazioni)

    # 1. Recupera l'ultimo prezzo BTC dal database in EUR
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT prezzo_eur FROM prezzi_btc ORDER BY data DESC LIMIT 1")
    prezzo_record = cursor.fetchone()
    conn.close()

    prezzo_btc_eur_live = float(prezzo_record[0]) if (
        prezzo_record and prezzo_record[0] is not None) else 0.0

    # 2. Tasso di cambio dinamico per la valuta dell'utente
    tasso_fiat = float(get_exchange_rate('EUR', valuta_utente)
                       or 1.0) if valuta_utente != 'EUR' else 1.0
    prezzo_btc_live = prezzo_btc_eur_live * tasso_fiat

    # 3. Assegnazione sia del valore Storico che del valore Live per ciascuna transazione
    for t in transazioni:
        sats_t = int(t.get('satoshi', 0) or 0)

        # Valori base salvati in EUR nel DB
        storico_eur = float(t.get('controvalore_eur', 0) or 0)
        unitario_eur = float(t.get('valore_btc_eur', 0) or 0)

        # Conversione dinamica in base alla valuta scelta
        t['controvalore_storico'] = storico_eur * tasso_fiat
        t['valore_btc_fiat'] = unitario_eur * tasso_fiat

        # Controvalore LIVE (satoshi / 100M * prezzo live)
        t['controvalore_live'] = (sats_t / 100_000_000.0) * prezzo_btc_live

    # 4. Controvalore Totale LIVE: somma esatta dei controvalori live di tutte le righe
    totale_controvalore = sum(
        float(t.get('controvalore_live', 0)) for t in transazioni)

    return render_template(
        'transazioni_lightning.html',
        transazioni_lightning=transazioni,
        saldo_totale_satoshi=saldo_totale_satoshi,
        totale_controvalore=totale_controvalore,
        simbolo_valuta=simbolo_valuta,
        valuta_utente=valuta_utente
    )


@app.route('/nuova_transazione_lightning', methods=['GET', 'POST'])
@login_required
def nuova_transazione_lightning():
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if request.method == 'POST':
        # 1) Controllo anti-doppio invio / refresh tramite token
        token_form = request.form.get('tx_token', '')
        tokens_validi = session.get('tx_tokens_lightning', [])
        if not token_form or token_form not in tokens_validi:
            flash(_("Invio già elaborato o sessione scaduta."), "info")
            return redirect(url_for('transazioni_lightning'))
        tokens_validi.remove(token_form)
        session['tx_tokens_lightning'] = tokens_validi

        data = request.form.get('data', '')
        wallet = request.form.get('wallet', '')
        descrizione = request.form.get('descrizione', '')
        categoria = request.form.get('categoria', '')
        sottocategoria = request.form.get('sottocategoria', '')

        # 1. Gestione segno in base alla Categoria
        satoshi_assoluti = abs(int(request.form.get('satoshi', 0) or 0))
        if categoria.strip().lower() == 'entrate':
            sats_finali = satoshi_assoluti
        else:
            sats_finali = -satoshi_assoluti

        try:
            # 2. Recupero prezzo BTC del giorno in EUR puri (con fallback)
            valore_btc_eur = ottieni_valore_btc_eur(data)
            if not valore_btc_eur or float(valore_btc_eur) == 0:
                conn_p = get_db_connection()
                cur_p = conn_p.cursor()
                cur_p.execute(
                    "SELECT prezzo_eur FROM prezzi_btc ORDER BY data DESC LIMIT 1")
                res_p = cur_p.fetchone()
                conn_p.close()
                valore_btc_eur = res_p[0] if (
                    res_p and res_p[0] is not None) else 70000.0

            valore_btc_eur = float(valore_btc_eur)

            # 3. Controvalore storico pulito sempre in EUR
            controvalore_eur_puro = (
                sats_finali / 100_000_000.0) * valore_btc_eur

            # 4. Salvataggio nel DB
            salva_su_db_lightning(
                user_id=current_user.id,
                data=data,
                wallet=wallet,
                descrizione=descrizione,
                categoria=categoria,
                sottocategoria=sottocategoria,
                satoshi=sats_finali,
                controvalore_eur=controvalore_eur_puro,  # Salviamo sempre in EUR puri
                valore_btc_eur=valore_btc_eur           # Prezzo unitario in EUR
            )

            flash("Transazione Lightning salvata con successo", "success_lightning")
            return redirect(url_for('transazioni_lightning'))

        except Exception as e:
            flash(f"Errore durante il salvataggio: {e}", "lightning_error")
            return redirect(url_for('nuova_transazione_lightning'))

    # 2) Generazione token per il GET
    tx_token = uuid.uuid4().hex
    tokens_validi = session.get('tx_tokens_lightning', [])
    tokens_validi.append(tx_token)
    session['tx_tokens_lightning'] = tokens_validi[-10:]

    return render_template(
        'nuova_transazione_lightning.html',
        tx_token=tx_token,
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE),
        valuta_utente=valuta_utente
    )


@app.route('/elimina_transazione_lightning/<int:id_transazione>', methods=['POST'])
@login_required
def elimina_transazione_web_lightning(id_transazione):
    # 1. Esegui l'eliminazione
    elimina_transazione_da_db_lightning(id_transazione, current_user.id)

    # 2. Manda il messaggio di conferma
    flash("Transazione eliminata con successo", "success")

    # 3. REINDIRIZZA alla rotta che elenca le transazioni
    # In questo modo 'get_transazioni_con_saldo_lightning' verrà chiamata
    # automaticamente dalla funzione 'transazioni_lightning'
    return redirect(url_for('transazioni_lightning'))


@app.route('/elimina_selezionate_lightning', methods=['POST'])
@login_required
def elimina_selezionate_lightning():
    user_id = current_user.id
    ids_da_eliminare = request.form.getlist('id_selezionate')

    if not ids_da_eliminare:
        flash("Nessuna transazione Lightning selezionata.", "warning")
        return redirect(url_for('transazioni_lightning'))

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    eliminate_count = 0
    for tx_id in ids_da_eliminare:
        cursor.execute(
            "DELETE FROM transazioni_lightning WHERE id=? AND user_id=?", (tx_id, user_id))
        if cursor.rowcount > 0:
            eliminate_count += 1

    conn.commit()
    conn.close()

    flash(
        f"✅ Eliminate con successo {eliminate_count} transazioni Lightning.", "success")
    return redirect(url_for('transazioni_lightning'))


@app.route('/modifica-transazione_lightning/<int:id_transazione>', methods=['GET', 'POST'])
@login_required
def modifica_transazione_web_lightning(id_transazione):
    """
    Gestisce la modifica di una transazione Lightning esistente.

    - GET: Recupera i dati della transazione dal DB e mostra il form precompilato.
    - POST: Riceve i dati aggiornati, ricalcola il prezzo storico/live di BTC
      e il controvalore nella valuta preferita dell'utente (EUR, USD, ecc.),
      salva le modifiche sul DB e reindirizza alla lista transazioni.
    """
    transazioni_lightning = leggi_transazioni_da_db_lightning(current_user.id)
    t = next(
        (tr for tr in transazioni_lightning if tr['id'] == id_transazione), None)

    if t is None:
        flash("Transazione non trovata", "error")
        return redirect(url_for('transazioni_lightning'))

    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if request.method == 'POST':
        data = request.form['data']
        wallet = request.form['wallet']
        descrizione = request.form['descrizione']
        categoria = request.form['categoria']
        sottocategoria = request.form['sottocategoria']
        satoshi_raw = request.form['satoshi']

        # 1. Pulizia e conversione in intero del valore assoluto
        satoshi_puliti = str(satoshi_raw).replace(',', '.').strip()
        satoshi_assoluti = abs(int(float(satoshi_puliti))
                               ) if satoshi_puliti else 0

        # 2. Normalizzazione del SEGNO per il DB (Entrate = +, Spese/Uscite = -)
        if categoria.strip().lower() == 'entrate':
            sats_finali = satoshi_assoluti
        else:
            sats_finali = -satoshi_assoluti

        # 3. Aggiorna i dati base della transazione nel DB
        modifica_transazione_db_lightning(
            id_transazione, 'data', data, current_user.id)
        modifica_transazione_db_lightning(
            id_transazione, 'wallet', wallet, current_user.id)
        modifica_transazione_db_lightning(
            id_transazione, 'descrizione', descrizione, current_user.id)
        modifica_transazione_db_lightning(
            id_transazione, 'categoria', categoria, current_user.id)
        modifica_transazione_db_lightning(
            id_transazione, 'sottocategoria', sottocategoria, current_user.id)
        modifica_transazione_db_lightning(
            id_transazione, 'satoshi', sats_finali, current_user.id)

        # 4. Recupera il valore storico di BTC in EUR per la data specificata
        valore_btc_eur = ottieni_valore_btc_eur(data)

        # Fallback se l'API storica fallisce o restituisce 0
        if not valore_btc_eur or float(valore_btc_eur) == 0:
            valore_btc_eur = ottieni_valore_btc_eur()

        if valore_btc_eur and float(valore_btc_eur) > 0:
            valore_btc_eur = float(valore_btc_eur)

            # Calcola il prezzo BTC nella valuta dell'utente
            if valuta_utente == 'EUR':
                valore_btc_utente = valore_btc_eur
            else:
                tasso_fiat = get_exchange_rate('EUR', valuta_utente)

                if not tasso_fiat or tasso_fiat == 1.0:
                    rate_inv = get_exchange_rate(
                        valuta_utente, 'EUR', date_str=data)
                    tasso_fiat = (
                        1.0 / rate_inv) if (rate_inv and rate_inv > 0) else 1.14

                valore_btc_utente = valore_btc_eur * float(tasso_fiat)

            # 5. Calcola il controvalore fiat MANTENENDO IL SEGNO
            controvalore_fiat = (
                sats_finali / 100_000_000.0) * valore_btc_utente

            # 6. Salva i calcoli aggiornati nel DB
            modifica_transazione_db_lightning(
                id_transazione, 'valore_btc_eur', valore_btc_utente, current_user.id)
            modifica_transazione_db_lightning(
                id_transazione, 'controvalore_eur', controvalore_fiat, current_user.id)

            flash("✅ Transazione Lightning aggiornata con successo", "success")
        else:
            flash("⚠️ Impossibile ottenere il valore BTC per la data selezionata. I campi calcolati non sono stati modificati.", "warning")

        return redirect(url_for('transazioni_lightning'))

    # --- SE RICHIESTA GET (Mostriamo sempre il valore assoluto nel form per la UX) ---
    t_form = dict(t)
    if 'satoshi' in t_form and t_form['satoshi'] is not None:
        t_form['satoshi'] = abs(t_form['satoshi'])

    return render_template(
        'modifica_transazione_lightning.html',
        transazione_lightning=t_form,
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE)
    )


@app.route('/scarica_csv_lightning')
@login_required
def scarica_csv_lightning():
    nome_file = 'exports/transazioni_lightning.csv'
    # Genera il csv aggiornato filtrato per utente
    esporta_csv_lightning(nome_file, user_id=current_user.id)
    return send_file(nome_file, as_attachment=True, download_name=f"transazioni_lightning.csv")


@app.route('/scarica_csv_lightning_per_mese', methods=['GET', 'POST'])
@login_required
def scarica_csv_per_mese_lightning():
    if request.method == 'POST':
        mese = request.form['mese']  # esempio formato YYYY-MM
        if len(mese) != 7 or not mese[:4].isdigit() or mese[4] != '-' or not mese[5:].isdigit():
            flash("⚠️ Formato mese non valido. Usa YYYY-MM.", "error")
            return redirect(url_for('scarica_csv_per_mese_lightning'))

        nome_file_completo = esporta_csv_per_mese_lightning(
            mese, user_id=current_user.id)
        if nome_file_completo:
            # Se il nome del file è stato restituito, il file esiste.
            download_name = f"transazioni_{mese}_lightning.csv"
            return send_file(nome_file_completo, as_attachment=True, download_name=download_name)
        else:
            # Se è None, il file non è stato creato (es. dati mancanti)
            flash(
                f"⚠️ Nessuna transazione Lightning trovata per il mese {mese}.", "error_lightning")
            # Reindirizza l'utente alla pagina di download
            return redirect(url_for('scarica_csv_per_mese_lightning'))
    return render_template('scarica_csv_per_mese_lightning.html')


@app.route('/transazioni_onchain')
@login_required
def transazioni_onchain():
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    info_valuta = VALUTE_SUPPORTATE.get(valuta_utente, {'simbolo': '$'})
    simbolo_valuta = info_valuta.get('simbolo', '$') if isinstance(
        info_valuta, dict) else info_valuta

    dati_onchain, saldo_totale_btc = get_transazioni_con_saldo_onchain(
        current_user.id)

    # Prezzo live in EUR
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT prezzo_eur FROM prezzi_btc ORDER BY data DESC LIMIT 1")
    prezzo_record = cursor.fetchone()
    conn.close()

    prezzo_btc_eur_live = prezzo_record[0] if prezzo_record else 0

    # Tasso di cambio fiat (es. EUR -> USD = 1.14)
    tasso_fiat = float(get_exchange_rate('EUR', valuta_utente)
                       or 1.0) if valuta_utente != 'EUR' else 1.0
    prezzo_btc_live = prezzo_btc_eur_live * tasso_fiat

    # Ciclo di calcolo per ogni transazione
    for t in dati_onchain:
        importo_t = float(t.get('importo_btc', 0) or 0)
        fee_t = abs(float(t.get('fee', 0) or 0))
        importo_netto_t = (importo_t - fee_t) if importo_t >= 0 else importo_t

        # Valori base salvati in EUR nel DB
        storico_eur = float(t.get('controvalore_eur', 0) or 0)
        unitario_eur = float(t.get('valore_btc_eur', 0) or 0)

        # Conversione dinamica pulita basata sulla valuta attuale dell'utente
        t['controvalore_storico'] = storico_eur * tasso_fiat
        t['valore_btc_fiat'] = unitario_eur * tasso_fiat

        # Controvalore LIVE netto della singola transazione
        t['controvalore_live'] = importo_netto_t * prezzo_btc_live

    # 🔹 TOTALE CONTROVALORE: Somma esatta dei controvalori live di tutte le righe della tabella
    totale_controvalore = sum(float(t.get('controvalore_live', 0))
                              for t in dati_onchain)

    return render_template(
        "transazioni_onchain.html",
        transazioni_onchain=dati_onchain,
        saldo_totale_btc=saldo_totale_btc,
        totale_controvalore=totale_controvalore,
        simbolo_valuta=simbolo_valuta,
        valuta_utente=valuta_utente
    )


@app.route('/nuova_transazione_onchain', methods=['GET', 'POST'])
@login_required
def nuova_transazione_onchain():
    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if request.method == 'POST':
        # 1) Controllo anti-doppio invio / refresh tramite token
        token_form = request.form.get('tx_token', '')
        tokens_validi = session.get('tx_tokens_onchain', [])
        if not token_form or token_form not in tokens_validi:
            flash(_("Invio già elaborato o sessione scaduta."), "info")
            return redirect(url_for('transazioni_onchain'))
        tokens_validi.remove(token_form)
        session['tx_tokens_onchain'] = tokens_validi

        data = request.form.get('data', '')
        wallet = request.form.get('wallet', '')
        descrizione = request.form.get('descrizione', '')
        categoria = request.form.get('categoria', '')
        sottocategoria = request.form.get('sottocategoria', '')
        transactionID = request.form.get('transactionID', '')

        # 1. Normalizzazione e pulizia dell'input
        importo_raw = str(request.form.get('importo_btc', '0')
                          ).replace(',', '.').strip()
        try:
            importo_assoluto = abs(float(importo_raw)) if importo_raw else 0.0
        except ValueError:
            importo_assoluto = 0.0

        fee_raw = str(request.form.get('fee', '0')).replace(',', '.').strip()
        try:
            fee = abs(float(fee_raw)) if fee_raw else 0.0
        except ValueError:
            fee = 0.0

        # 2. Assegnazione del segno in base alla Categoria
        if categoria.strip().lower() == 'entrate':
            importo_btc_final = importo_assoluto
        else:
            importo_btc_final = -importo_assoluto

        try:
            # 1. Recupero il prezzo di Bitcoin dal DB in EUR puri
            valore_btc_eur = ottieni_valore_btc_eur(data)
            if not valore_btc_eur or float(valore_btc_eur) == 0:
                conn_p = get_db_connection()
                cur_p = conn_p.cursor()
                cur_p.execute(
                    "SELECT prezzo_eur FROM prezzi_btc ORDER BY data DESC LIMIT 1")
                res_p = cur_p.fetchone()
                conn_p.close()
                valore_btc_eur = res_p[0] if (
                    res_p and res_p[0] is not None) else 70000.0

            valore_btc_eur = float(valore_btc_eur)

            # Controvalore storico pulito in EUR
            controvalore_eur_puro = importo_btc_final * valore_btc_eur

            salva_su_db_onchain(
                user_id=current_user.id,
                data=data,
                wallet=wallet,
                descrizione=descrizione,
                categoria=categoria,
                sottocategoria=sottocategoria,
                transactionID=transactionID,
                importo_btc=importo_btc_final,
                fee=fee,
                controvalore_eur=controvalore_eur_puro,  # Salviamo sempre in EUR puliti
                valore_btc_eur=valore_btc_eur           # Prezzo unitario in EUR puliti
            )

            flash("Transazione On-chain salvata con successo", "success")
            return redirect(url_for('transazioni_onchain'))

        except Exception as e:
            flash(f"Errore: {e}", "error")
            return redirect(url_for('nuova_transazione_onchain'))

    # 2) Generazione token per il GET
    tx_token = uuid.uuid4().hex
    tokens_validi = session.get('tx_tokens_onchain', [])
    tokens_validi.append(tx_token)
    session['tx_tokens_onchain'] = tokens_validi[-10:]

    # GET: rendering del form con i placeholder e le categorie intatte
    placeholder_transazione = {
        "id": None, "data": "", "wallet": "", "descrizione": "",
        "categoria": "", "sottocategoria": "", "transactionID": "",
        "importo_btc": 0.0, "fee": 0.0, "controvalore_eur": 0.0, "valore_btc_eur": 0.0
    }

    return render_template(
        'nuova_transazione_onchain.html',
        transazione_onchain=placeholder_transazione,
        tx_token=tx_token,
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE),
        valuta_utente=valuta_utente
    )


# Nel tuo file app.py, funzione elimina_transazione_web_onchain

@app.route('/elimina_transazione_onchain/<int:id_transazione>', methods=['POST'])
@login_required
def elimina_transazione_web_onchain(id_transazione):
    # Aggiungi questa riga
    print(f"ID Utente Loggato (current_user.id): {current_user.id}")
    elimina_transazione_da_db_onchain(id_transazione, current_user.id)
    # 2. Manda il messaggio di conferma
    flash("Transazione eliminata con successo", "success")

    # 3. REINDIRIZZA alla rotta che elenca le transazioni
    # In questo modo 'get_transazioni_con_saldo_lightning' verrà chiamata
    # automaticamente dalla funzione 'transazioni_lightning'
    return redirect(url_for('transazioni_onchain'))


@app.route('/elimina_selezionate_onchain', methods=['POST'])
@login_required
def elimina_selezionate_onchain():
    user_id = current_user.id
    ids_da_eliminare = request.form.getlist('id_selezionate')

    if not ids_da_eliminare:
        flash("Nessuna transazione On-chain selezionata.", "warning")
        return redirect(url_for('transazioni_onchain'))

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    eliminate_count = 0
    for tx_id in ids_da_eliminare:
        cursor.execute(
            "DELETE FROM transazioni_onchain WHERE id=? AND user_id=?", (tx_id, user_id))
        if cursor.rowcount > 0:
            eliminate_count += 1

    conn.commit()
    conn.close()

    flash(
        f"✅ Eliminate con successo {eliminate_count} transazioni On-chain.", "success")
    return redirect(url_for('transazioni_onchain'))


@app.route('/modifica-transazione_onchain/<int:id_transazione>', methods=['GET', 'POST'])
@login_required
def modifica_transazione_web_onchain(id_transazione):
    transazioni_onchain = leggi_transazioni_da_db_onchain(current_user.id)
    t = next(
        (tr for tr in transazioni_onchain if tr['id'] == id_transazione), None)

    if t is None:
        flash("Transazione non trovata", "error")
        return redirect(url_for('transazioni_onchain'))

    valuta_utente = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if request.method == 'POST':
        data = request.form['data']
        wallet = request.form['wallet']
        descrizione = request.form['descrizione']
        categoria = request.form['categoria']
        sottocategoria = request.form['sottocategoria']
        transactionID = request.form['transactionID']

        # 1. Normalizzazione importi (gestione virgola + abs)
        importo_raw = str(request.form.get('importo_btc', '0')
                          ).replace(',', '.').strip()
        importo_assoluto = abs(float(importo_raw)) if importo_raw else 0.0

        fee_raw = str(request.form.get('fee', '0')).replace(',', '.').strip()
        fee = abs(float(fee_raw)) if fee_raw else 0.0

        # 2. Normalizzazione del SEGNO per il DB
        if categoria.strip().lower() == 'entrate':
            importo_btc_final = importo_assoluto
        else:
            importo_btc_final = -importo_assoluto

        # 3. Aggiornamento dati base nel DB
        modifica_transazione_db_onchain(
            id_transazione, 'data', data, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'wallet', wallet, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'descrizione', descrizione, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'categoria', categoria, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'sottocategoria', sottocategoria, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'transactionID', transactionID, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'importo_btc', importo_btc_final, current_user.id)
        modifica_transazione_db_onchain(
            id_transazione, 'fee', fee, current_user.id)

        # 4. Ricalcola e aggiorna BTC rispetto alla valuta utente
        valore_btc_eur = ottieni_valore_btc_eur(data)

        if valore_btc_eur and float(valore_btc_eur) > 0:
            valore_btc_eur = float(valore_btc_eur)

            if valuta_utente == 'EUR':
                valore_btc_utente = valore_btc_eur
            else:
                tasso_fiat = get_exchange_rate('EUR', valuta_utente)
                if not tasso_fiat or tasso_fiat == 1.0:
                    rate_inv = get_exchange_rate(
                        valuta_utente, 'EUR', date_str=data)
                    tasso_fiat = (
                        1.0 / rate_inv) if (rate_inv and rate_inv > 0) else 1.14

                valore_btc_utente = valore_btc_eur * float(tasso_fiat)

            # Controvalore FIAT con il segno corretto
            controvalore_fiat = importo_btc_final * valore_btc_utente

            modifica_transazione_db_onchain(
                id_transazione, 'valore_btc_eur', valore_btc_utente, current_user.id)
            modifica_transazione_db_onchain(
                id_transazione, 'controvalore_eur', controvalore_fiat, current_user.id)

            flash("✅ Transazione On-Chain aggiornata con successo", "success")
        else:
            flash("⚠️ Impossibile ottenere il valore BTC per la data selezionata. I campi calcolati non sono stati modificati.", "warning")

        return redirect(url_for('transazioni_onchain'))

    # --- SE RICHIESTA GET ---
    t_form = dict(t)
    # Mostriamo sempre il valore assoluto nel form per comodità di modifica
    if 'importo_btc' in t_form and t_form['importo_btc'] is not None:
        t_form['importo_btc'] = abs(t_form['importo_btc'])

    return render_template(
        'modifica_transazione_onchain.html',
        transazione_onchain=t_form,
        categorie=list(CATEGORIE.keys()),
        categorie_json=json.dumps(CATEGORIE)
    )


@app.route('/scarica_csv_onchain')
@login_required
def scarica_csv_onchain():
    # Assicuriamoci che la cartella exports esista
    export_dir = os.path.join(os.getcwd(), 'exports')
    if not os.path.exists(export_dir):
        os.makedirs(export_dir)

    nome_file = os.path.join(export_dir, 'transazioni_onchain.csv')

    # Genera il csv generale aggiornato filtrato per utente
    try:
        esporta_csv_onchain(nome_file, user_id=current_user.id)
    except Exception as e:
        print(f"Errore export onchain generale: {e}")

    # Controllo di sicurezza prima di inviare il file
    if os.path.exists(nome_file) and os.path.getsize(nome_file) > 0:
        return send_file(nome_file, as_attachment=True, download_name="transazioni_onchain.csv")
    else:
        flash("⚠️ Nessun dato onchain disponibile per l'esportazione.", "warning")
        return redirect(url_for('scarica_csv_per_mese_onchain'))


@app.route('/scarica_csv_onchain_per_mese', methods=['GET', 'POST'])
@login_required
def scarica_csv_per_mese_onchain():
    if request.method == 'POST':
        mese = request.form.get('mese')  # esempio formato YYYY-MM
        if not mese or len(mese) != 7 or not mese[:4].isdigit() or mese[4] != '-' or not mese[5:].isdigit():
            flash("⚠️ Formato mese non valido. Usa YYYY-MM.", "error")
            return redirect(url_for('scarica_csv_per_mese_onchain'))

        # Assicuriamoci che la cartella exports esista
        export_dir = os.path.join(os.getcwd(), 'exports')
        if not os.path.exists(export_dir):
            os.makedirs(export_dir)

        nome_file = os.path.join(export_dir, f"transazioni_{mese}_onchain.csv")

        # Genera il csv aggiornato filtrato per utente
        try:
            esporta_csv_per_mese_onchain(mese, user_id=current_user.id)
        except Exception as e:
            print(f"Errore durante l'esportazione CSV Onchain: {e}")

        # Controllo di sicurezza: verifica che il file esista e non sia vuoto
        if os.path.exists(nome_file) and os.path.getsize(nome_file) > 0:
            return send_file(nome_file, as_attachment=True, download_name=f"transazioni_{mese}_onchain.csv")
        else:
            flash(
                f"⚠️ Nessuna transazione onchain trovata per il mese {mese}.", "warning")
            return redirect(url_for('scarica_csv_per_mese_onchain'))

    return render_template('scarica_csv_per_mese_onchain.html')


@app.route('/analytics/<tipo>')
@login_required
def analytics(tipo):
    from flask_babel import gettext as _
    from db.db_utils import get_db_connection

    # 1. Normalizziamo tipo in MAIUSCOLO
    tipo = tipo.upper().strip()

    # Valuta utente e simbolo
    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(user_currency, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta

    # Tasso di cambio dinamico se la valuta è diversa da EUR
    tasso_fiat = float(get_exchange_rate('EUR', user_currency)
                       or 1.0) if user_currency != 'EUR' else 1.0

    # 2. Parametri di filtro (Mese / Anno)
    mese_selezionato = request.args.get('mese')
    anno_selezionato = request.args.get('anno')

    if mese_selezionato:
        mese_selezionato = mese_selezionato.strip() or None
        if mese_selezionato:
            anno_selezionato = None

    if anno_selezionato:
        anno_selezionato = anno_selezionato.strip() or None
        if anno_selezionato:
            mese_selezionato = None

    # 3. Recupero dati entrate e spese per i grafici a barre/torta
    labels_spese, valori_spese = get_spese_per_categoria_filtrate(
        current_user.id, tipo, mese=mese_selezionato, anno=anno_selezionato)

    labels_entrate, valori_entrate = get_entrate_per_sottocategoria(
        current_user.id, tipo, mese=mese_selezionato, anno=anno_selezionato)

    tot_entrate, tot_spese = get_bilancio_periodo(
        current_user.id, tipo, mese=mese_selezionato, anno=anno_selezionato)

    # Conversione valuta solo per EURO
    if tipo == 'EURO':
        tot_entrate = float(tot_entrate or 0) * tasso_fiat
        tot_spese = float(tot_spese or 0) * tasso_fiat
        valori_spese = [float(v or 0) * tasso_fiat for v in valori_spese]
        valori_entrate = [float(v or 0) * tasso_fiat for v in valori_entrate]

    # 4. Calcoli specifici per ONCHAIN (inclusione fee nelle spese)
    elif tipo == 'ONCHAIN':
        conn = get_db_connection()
        cursor = conn.cursor()

        filtro_tempo = ""
        parametri = [current_user.id]

        if mese_selezionato:
            filtro_tempo = "AND SUBSTR(data, 1, 7) = ?"
            parametri.append(mese_selezionato)
        elif anno_selezionato:
            filtro_tempo = "AND SUBSTR(data, 1, 4) = ?"
            parametri.append(anno_selezionato)

        cursor.execute(f"""
            SELECT COALESCE(SUM(ABS(importo_btc)), 0.0)
            FROM transazioni_onchain
            WHERE user_id = ? AND LOWER(TRIM(categoria)) = 'entrate' {filtro_tempo}
        """, tuple(parametri))
        tot_entrate = float(cursor.fetchone()[0])

        cursor.execute(f"""
            SELECT COALESCE(SUM(ABS(importo_btc)), 0.0)
            FROM transazioni_onchain
            WHERE user_id = ? AND LOWER(TRIM(categoria)) != 'entrate' {filtro_tempo}
        """, tuple(parametri))
        tot_spese = float(cursor.fetchone()[0])

        cursor.execute(f"""
            SELECT COALESCE(SUM(ABS(fee)), 0.0)
            FROM transazioni_onchain
            WHERE user_id = ? {filtro_tempo}
        """, tuple(parametri))
        tot_spese += float(cursor.fetchone()[0])

        conn.close()

    # 5. Calcoli specifici per LIGHTNING (somma diretta in Satoshi interi)
    elif tipo == 'LIGHTNING':
        from db.db_utils import get_transazioni_con_saldo_lightning
        dati_ln = get_transazioni_con_saldo_lightning(current_user.id)[0]

        tot_entrate = 0.0
        tot_spese = 0.0

        for tx in dati_ln:
            data_tx = str(tx.get('data', ''))
            if mese_selezionato and not data_tx.startswith(mese_selezionato):
                continue
            if anno_selezionato and not data_tx.startswith(str(anno_selezionato)):
                continue

            cat = str(tx.get('categoria', '')).lower().strip()
            sats = float(tx.get('satoshi', 0) or 0)

            if cat == 'entrate':
                tot_entrate += abs(sats)
            else:
                tot_spese += abs(sats)
    date_andamento = []
    valori_andamento_raw = []

    if tipo == 'LIGHTNING':
        from db.db_utils import get_transazioni_con_saldo_lightning
        tx_ln = list(get_transazioni_con_saldo_lightning(
            current_user.id)[0] or [])
        tx_ln.sort(key=lambda x: str(x.get('data', '')))

        cumulato_sats = 0
        serie_giorno = {}
        for tx in tx_ln:
            data_tx = str(tx.get('data', ''))[:10]
            sats = int(tx.get('satoshi', 0) or 0)
            cumulato_sats += sats
            if data_tx:
                serie_giorno[data_tx] = cumulato_sats

        for giorno in sorted(serie_giorno.keys()):
            if mese_selezionato and not giorno.startswith(mese_selezionato):
                continue
            if anno_selezionato and not giorno.startswith(str(anno_selezionato)):
                continue
            date_andamento.append(giorno)
            valori_andamento_raw.append(serie_giorno[giorno])

    elif tipo == 'ONCHAIN':
        from db.db_utils import get_transazioni_con_saldo_onchain
        tx_btc = list(get_transazioni_con_saldo_onchain(
            current_user.id)[0] or [])
        tx_btc.sort(key=lambda x: str(x.get('data', '')))

        cumulato_btc = 0.0
        serie_giorno = {}
        for tx in tx_btc:
            data_tx = str(tx.get('data', ''))[:10]
            importo = float(tx.get('importo_btc', 0) or 0)
            fee = abs(float(tx.get('fee', 0) or 0))
            categoria = str(tx.get('categoria', '') or '').strip().lower()
            cumulato_btc += importo
            if categoria != 'entrate' and importo < 0:
                cumulato_btc -= fee
            if data_tx:
                serie_giorno[data_tx] = round(cumulato_btc, 8)

        for giorno in sorted(serie_giorno.keys()):
            if mese_selezionato and not giorno.startswith(mese_selezionato):
                continue
            if anno_selezionato and not giorno.startswith(str(anno_selezionato)):
                continue
            date_andamento.append(giorno)
            valori_andamento_raw.append(serie_giorno[giorno])

    # Conversione in valuta utente (EUR -> user_currency) con storico BTC
    valori_andamento = []
    if tipo in ('LIGHTNING', 'ONCHAIN') and date_andamento:
        from utils.crypto import ottieni_valore_btc_eur

        cache_eur = {}
        ultimo_prezzo_eur = None

        for giorno, raw_val in zip(date_andamento, valori_andamento_raw):
            giorno_key = str(giorno)[:10]
            if giorno_key not in cache_eur:
                prezzo = None
                try:
                    prezzo = ottieni_valore_btc_eur(giorno_key)
                except Exception:
                    prezzo = None

                if prezzo and float(prezzo) > 0:
                    prezzo = float(prezzo)
                    cache_eur[giorno_key] = prezzo
                    ultimo_prezzo_eur = prezzo
                elif ultimo_prezzo_eur is not None:
                    cache_eur[giorno_key] = ultimo_prezzo_eur
                else:
                    cache_eur[giorno_key] = 0.0

            prezzo_giorno_eur = cache_eur[giorno_key]
            btc_val = (float(raw_val) /
                       100_000_000.0) if tipo == 'LIGHTNING' else float(raw_val)
            valore_eur = btc_val * prezzo_giorno_eur

            if user_currency == 'EUR':
                valore_fiat = valore_eur
            else:
                tasso_giorno = get_exchange_rate(
                    'EUR', user_currency, date_str=giorno_key)
                valore_fiat = valore_eur * float(tasso_giorno or 1.0)

            valori_andamento.append(round(valore_fiat, 2))

    # 6. Bilancio finale e Savings Rate
    delta = tot_entrate - tot_spese
    saving_rate = (delta / tot_entrate * 100.0) if tot_entrate > 0 else 0.0

    titoli = {
        'EURO': _('Statistiche %(simbolo)s', simbolo=simbolo_valuta),
        'LIGHTNING': _('Statistiche Lightning (⚡)'),
        'ONCHAIN': _('Statistiche On-chain (₿)')
    }

    return render_template('analytics.html',
                           labels_spese=labels_spese,
                           valori_spese=valori_spese,
                           labels_entrate=labels_entrate,
                           valori_entrate=valori_entrate,
                           tipo=tipo,
                           titolo_pagina=titoli.get(tipo, _("Statistiche")),
                           mese_selezionato=mese_selezionato,
                           anno_selezionato=anno_selezionato,
                           tot_entrate=tot_entrate,
                           tot_spese=tot_spese,
                           delta=delta,
                           savings_rate=saving_rate,
                           simbolo_valuta=simbolo_valuta,
                           date_andamento=date_andamento,
                           valori_andamento=valori_andamento,
                           simbolo_andamento=simbolo_valuta,
                           valuta_andamento=user_currency
                           )


@app.route('/analytics/banca')
@login_required
def analytics_banca():
    from flask_babel import gettext as _
    from db.db_utils import (
        get_spese_per_categoria_filtrate,
        get_entrate_per_sottocategoria,
        get_bilancio_periodo
    )

    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(user_currency, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta

    tasso_fiat = float(get_exchange_rate('EUR', user_currency)
                       or 1.0) if user_currency != 'EUR' else 1.0

    # Filtri Mese / Anno
    mese_selezionato = request.args.get('mese')
    anno_selezionato = request.args.get('anno')

    if mese_selezionato:
        mese_selezionato = mese_selezionato.strip()
        if not mese_selezionato:
            mese_selezionato = None
        else:
            anno_selezionato = None

    if anno_selezionato:
        anno_selezionato = anno_selezionato.strip()
        if not anno_selezionato:
            anno_selezionato = None
        else:
            mese_selezionato = None

    # Recupero dati FILTRATI ESCLUSIVAMENTE SULLA BANCA
    labels_spese, valori_spese = get_spese_per_categoria_filtrate(
        current_user.id, 'EURO', mese=mese_selezionato, anno=anno_selezionato, conto='BANCA'
    )

    labels_entrate, valori_entrate = get_entrate_per_sottocategoria(
        current_user.id, 'EURO', mese=mese_selezionato, anno=anno_selezionato, conto='BANCA'
    )

    tot_entrate, tot_spese = get_bilancio_periodo(
        current_user.id, 'EURO', mese=mese_selezionato, anno=anno_selezionato, conto='BANCA'
    )

    # Conversione valuta utente
    tot_entrate = float(tot_entrate or 0) * tasso_fiat
    tot_spese = float(tot_spese or 0) * tasso_fiat
    valori_spese = [float(v or 0) * tasso_fiat for v in valori_spese]
    valori_entrate = [float(v or 0) * tasso_fiat for v in valori_entrate]

    delta = tot_entrate - tot_spese
    saving_rate = (delta / tot_entrate * 100) if tot_entrate > 0 else 0.0
    # Calcoliamo il saldo totale attuale del conto Banca (somma di tutti i movimenti storici)
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COALESCE(SUM(importo), 0.0) 
        FROM transazioni 
        WHERE user_id = ? AND conto = 'BANCA'
    """, (current_user.id,))
    row_saldo = cursor.fetchone()
    saldo_totale_banca = (
        float(row_saldo[0]) if row_saldo and row_saldo[0] is not None else 0.0
    ) * tasso_fiat

    return render_template('analytics_banca.html',
                           labels_spese=labels_spese,
                           valori_spese=valori_spese,
                           labels_entrate=labels_entrate,
                           valori_entrate=valori_entrate,
                           tipo='BANCA',
                           titolo_pagina=_("Statistiche Conto Banca"),
                           mese_selezionato=mese_selezionato,
                           anno_selezionato=anno_selezionato,
                           tot_entrate=tot_entrate,
                           tot_spese=tot_spese,
                           delta=delta,
                           savings_rate=saving_rate,
                           # <-- Qui c'è il simbolo corretto (es. €)
                           simbolo_valuta=simbolo_valuta,
                           # Le variabili vuote per non far crashare il vecchio template copiato:
                           costo_storico_eur=0.0,
                           valore_attuale_eur=0.0,
                           rendimento=0.0,
                           percentuale=0.0,
                           investimenti_fiat=[],
                           cronologia_fiat=[],
                           date_fiat=[],
                           valori_fiat=[],
                           date_btc=[],
                           saldi_btc=[],
                           saldi_eur_btc=[],
                           saldo_totale_banca=saldo_totale_banca)


@app.route('/analytics/contanti')
@login_required
def analytics_contanti():
    from flask_babel import gettext as _
    from db.db_utils import (
        get_spese_per_categoria_filtrate,
        get_bilancio_periodo
    )

    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(user_currency, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta

    tasso_fiat = float(get_exchange_rate('EUR', user_currency)
                       or 1.0) if user_currency != 'EUR' else 1.0

    # Filtri Mese / Anno
    mese_selezionato = request.args.get('mese')
    anno_selezionato = request.args.get('anno')

    if mese_selezionato:
        mese_selezionato = mese_selezionato.strip()
        if not mese_selezionato:
            mese_selezionato = None
        else:
            anno_selezionato = None

    if anno_selezionato:
        anno_selezionato = anno_selezionato.strip()
        if not anno_selezionato:
            anno_selezionato = None
        else:
            mese_selezionato = None

    # Recupero dati filtrati sul conto 'CONTANTI'
    labels_spese, valori_spese = get_spese_per_categoria_filtrate(
        current_user.id, 'EURO', mese=mese_selezionato, anno=anno_selezionato, conto='CONTANTI'
    )

    tot_entrate, tot_spese = get_bilancio_periodo(
        current_user.id, 'EURO', mese=mese_selezionato, anno=anno_selezionato, conto='CONTANTI'
    )

    # Conversione valuta utente
    tot_spese = float(tot_spese or 0) * tasso_fiat
    valori_spese = [float(v or 0) * tasso_fiat for v in valori_spese]

    # Calcoliamo il saldo totale attuale dei CONTANTI (somma di tutti i movimenti storici del conto CONTANTI)
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COALESCE(SUM(importo), 0.0) 
        FROM transazioni 
        WHERE user_id = ? AND conto = 'CONTANTI'
    """, (current_user.id,))
    row_saldo = cursor.fetchone()
    saldo_totale_contanti = (
        float(row_saldo[0]) if row_saldo and row_saldo[0] is not None else 0.0
    ) * tasso_fiat

    return render_template('analytics_contanti.html',
                           labels_spese=labels_spese,
                           valori_spese=valori_spese,
                           labels_entrate=[],
                           valori_entrate=[],
                           tipo='CONTANTI',
                           titolo_pagina=_("Statistiche Contante"),
                           mese_selezionato=mese_selezionato,
                           anno_selezionato=anno_selezionato,
                           tot_spese=tot_spese,
                           saldo_totale_contanti=saldo_totale_contanti,
                           simbolo_valuta=simbolo_valuta)


@app.route('/analytics/investimenti')
@login_required
def analytics_investimenti():
    from flask_babel import gettext as _
    import json

    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(user_currency, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta
    tasso_fiat = float(get_exchange_rate('EUR', user_currency)
                       or 1.0) if user_currency != 'EUR' else 1.0

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Recupero tutti gli asset (attivi e chiusi)
    cursor.execute("""
        SELECT id, nome_asset, tipo_asset, capitale_investito, valore_attuale,
               COALESCE(stato, 'ATTIVO') as stato,
               COALESCE(valuta, 'EUR') as valuta,
               data_aggiornamento
        FROM assets_watch
        WHERE user_id = ?
    """, (current_user.id,))
    rows_assets = cursor.fetchall()

    # Cache dei tassi di conversione (valuta_origine -> user_currency) per non chiamare API inutilmente
    cache_tassi = {}
    mappa_tassi_asset = {}

    def ottieni_tasso_asset(valuta_orig):
        v_orig = (valuta_orig or 'EUR').upper()
        v_dest = user_currency.upper()
        if v_orig == v_dest:
            return 1.0
        chiave = f"{v_orig}->{v_dest}"
        if chiave not in cache_tassi:
            cache_tassi[chiave] = float(
                get_exchange_rate(v_orig, v_dest) or 1.0)
        return cache_tassi[chiave]

    lista_assets_attivi = []
    lista_assets_chiusi = []
    totale_capitale = 0.0
    totale_valore_attuale = 0.0

    for r in rows_assets:
        valuta_asset = (r['valuta'] or 'EUR').upper()
        tasso_asset = ottieni_tasso_asset(valuta_asset)
        mappa_tassi_asset[r['id']] = tasso_asset

        capitale = float(r['capitale_investito'] or 0.0) * tasso_asset
        valore = float(r['valore_attuale'] or 0.0) * tasso_asset
        rendimento = valore - capitale
        perc_rendimento = (rendimento / capitale *
                           100) if capitale > 0 else 0.0
        stato = (r['stato'] or 'ATTIVO').upper()

        asset_obj = {
            'id': r['id'],
            'nome': r['nome_asset'],
            'tipo': r['tipo_asset'],
            'valuta': valuta_asset,
            'capitale': capitale,
            'valore': valore,
            'rendimento': rendimento,
            'perc_rendimento': perc_rendimento,
            'stato': stato,
            'data': r['data_aggiornamento']
        }

        if stato == 'ATTIVO':
            totale_capitale += capitale
            totale_valore_attuale += valore
            lista_assets_attivi.append(asset_obj)
        else:
            lista_assets_chiusi.append(asset_obj)

    rendimento_totale_portafoglio = totale_valore_attuale - totale_capitale
    perc_rendimento_totale = (rendimento_totale_portafoglio /
                              totale_capitale * 100) if totale_capitale > 0 else 0.0

    # 2. Recupero cronologia rilevazioni
    try:
        cursor.execute('''
            SELECT h.*, w.nome_asset, COALESCE(w.valuta, 'EUR') AS valuta_asset
            FROM assets_history h
            JOIN assets_watch w ON h.asset_id = w.id
            WHERE w.user_id = ?
            ORDER BY h.data_rilevazione DESC
        ''', (current_user.id,))
        rows_cronologia = cursor.fetchall()
        cronologia_fiat = []
        for row_h in rows_cronologia:
            h_dict = dict(row_h)
            tasso_h = ottieni_tasso_asset(h_dict.get('valuta_asset'))
            h_dict['valore_rilevato'] = float(
                h_dict.get('valore_rilevato') or 0.0) * tasso_h
            cronologia_fiat.append(h_dict)
    except Exception:
        cronologia_fiat = []

    # 3. Dati storici sia per il grafico globale sia per i singoli asset
    try:
        cursor.execute('''
            SELECT SUBSTR(h.data_rilevazione, 1, 10) as giorno, h.valore_rilevato, h.asset_id,
                   w.nome_asset, COALESCE(w.stato, 'ATTIVO') as stato,
                   COALESCE(w.valuta, 'EUR') as valuta_asset
            FROM assets_history h
            JOIN assets_watch w ON h.asset_id = w.id
            WHERE w.user_id = ?
            ORDER BY h.data_rilevazione ASC
        ''', (current_user.id,))
        tutti_i_dati = cursor.fetchall()
    except Exception:
        tutti_i_dati = []

    rilevazioni_per_giorno = {}
    storico_singoli = {}
    stato_asset_mappa = {}

    for row in tutti_i_dati:
        giorno = row['giorno']
        asset_id_num = row['asset_id']
        a_id = str(asset_id_num)
        stato_asset = (row['stato'] or 'ATTIVO').upper()
        stato_asset_mappa[asset_id_num] = stato_asset

        tasso_row = ottieni_tasso_asset(row['valuta_asset'])
        val_convertito = float(row['valore_rilevato'] or 0) * tasso_row

        if a_id not in storico_singoli:
            storico_singoli[a_id] = {
                'nome': row['nome_asset'],
                'date': [],
                'valori': []
            }
        storico_singoli[a_id]['date'].append(giorno)
        storico_singoli[a_id]['valori'].append(round(val_convertito, 2))

        if stato_asset == 'ATTIVO':
            if giorno not in rilevazioni_per_giorno:
                rilevazioni_per_giorno[giorno] = {}
            rilevazioni_per_giorno[giorno][asset_id_num] = val_convertito

    ultimo_valore_attivo = {}
    dati_grafico_fiat = []

    for giorno in sorted(rilevazioni_per_giorno.keys()):
        for asset_id_num, val_conv in rilevazioni_per_giorno[giorno].items():
            if stato_asset_mappa.get(asset_id_num) == 'ATTIVO':
                ultimo_valore_attivo[asset_id_num] = val_conv

        totale_giorno = sum(ultimo_valore_attivo.values())
        dati_grafico_fiat.append({'giorno': giorno, 'totale': totale_giorno})

    date_fiat = [str(r['giorno']) for r in dati_grafico_fiat]
    valori_fiat = [float(r['totale'] or 0) for r in dati_grafico_fiat]
    conn.close()

    inflazione_stimata_annua = 2.0
    rendimento_reale_percentuale = perc_rendimento_totale - inflazione_stimata_annua
    # Recupero totale investimenti dal saldo bancario (CSV)
    risultato_saldo = get_transazioni_con_saldo(current_user.id)
    s_inv_eur = risultato_saldo[3]
    totale_banca_investimenti = abs(float(s_inv_eur or 0.0)) * tasso_fiat

    # Quota non tracciata singolarmente (vecchi investimenti / PAC accumulo)
    altri_investimenti_accumulo = max(
        0.0, totale_banca_investimenti - totale_capitale)

    # Patrimonio complessivo reale (Valore attuale monitorati + Accumulo non tracciato)
    patrimonio_totale_reale = totale_valore_attuale + altri_investimenti_accumulo

    return render_template('analytics_investimenti.html',
                           titolo_pagina=_(
                               "Statistiche & Gestione Investimenti"),
                           lista_assets=lista_assets_attivi,
                           lista_assets_chiusi=lista_assets_chiusi,
                           totale_capitale=totale_capitale,
                           totale_valore_attuale=totale_valore_attuale,
                           rendimento_totale_portafoglio=rendimento_totale_portafoglio,
                           perc_rendimento_totale=perc_rendimento_totale,
                           rendimento_reale_percentuale=rendimento_reale_percentuale,
                           inflazione_stimata_annua=inflazione_stimata_annua,
                           cronologia_fiat=cronologia_fiat,
                           date_fiat=date_fiat,
                           valori_fiat=valori_fiat,
                           storico_singoli_json=json.dumps(storico_singoli),
                           simbolo_valuta=simbolo_valuta,
                           totale_banca_investimenti=totale_banca_investimenti,
                           altri_investimenti_accumulo=altri_investimenti_accumulo,
                           patrimonio_totale_reale=patrimonio_totale_reale
                           )


@app.route('/analytics/pensione')
@login_required
def analytics_pensione():
    from flask_babel import gettext as _
    from db.db_utils import get_db_connection

    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    info_valuta = VALUTE_SUPPORTATE.get(user_currency, {'simbolo': '€'})
    simbolo_valuta = info_valuta.get('simbolo', '€') if isinstance(
        info_valuta, dict) else info_valuta

    tasso_fiat = float(get_exchange_rate('EUR', user_currency)
                       or 1.0) if user_currency != 'EUR' else 1.0

    mese_selezionato = request.args.get('mese')
    anno_selezionato = request.args.get('anno')

    if mese_selezionato:
        mese_selezionato = mese_selezionato.strip() or None
        if mese_selezionato:
            anno_selezionato = None

    if anno_selezionato:
        anno_selezionato = anno_selezionato.strip() or None
        if anno_selezionato:
            mese_selezionato = None

    # Recupero dati filtrati sul conto PENSIONE
    conn = get_db_connection()
    cursor = conn.cursor()

    filtro_tempo = ""
    parametri_base = [current_user.id]
    if mese_selezionato:
        filtro_tempo = "AND SUBSTR(data, 1, 7) = ?"
        parametri_base.append(mese_selezionato)
    elif anno_selezionato:
        filtro_tempo = "AND SUBSTR(data, 1, 4) = ?"
        parametri_base.append(anno_selezionato)

    # 1. Entrate (versamenti sul conto PENSIONE)
    cursor.execute(f"""
        SELECT COALESCE(sottocategoria, 'Versamenti'), SUM(ABS(COALESCE(importo_valuta_base, importo))) as totale
        FROM transazioni
        WHERE user_id = ? AND conto = 'PENSIONE' AND importo > 0 {filtro_tempo}
        GROUP BY sottocategoria
        ORDER BY totale DESC
    """, tuple(parametri_base))
    righe_entrate = cursor.fetchall()
    labels_entrate = [r[0] if r[0] else 'Versamenti' for r in righe_entrate]
    valori_entrate = [round(float(r[1] or 0) * tasso_fiat, 2)
                      for r in righe_entrate]
    tot_entrate = sum(valori_entrate)

    # 2. Uscite / Costi sul conto PENSIONE
    cursor.execute(f"""
        SELECT COALESCE(categoria, 'Altro'), SUM(ABS(COALESCE(importo_valuta_base, importo))) as totale
        FROM transazioni
        WHERE user_id = ? AND conto = 'PENSIONE' AND importo < 0 {filtro_tempo}
        GROUP BY categoria
        ORDER BY totale DESC
    """, tuple(parametri_base))
    righe_spese = cursor.fetchall()
    labels_spese = [r[0] if r[0] else 'Altro' for r in righe_spese]
    valori_spese = [round(float(r[1] or 0) * tasso_fiat, 2)
                    for r in righe_spese]
    tot_spese = sum(valori_spese)

    conn.close()

    delta = tot_entrate - tot_spese

    # 3. Capitale totale pensione storico (senza toccare la variabile _)
    risultato_saldo = get_transazioni_con_saldo(current_user.id)
    s_pen_eur = risultato_saldo[4]
    capitale_pensione_totale = abs(float(s_pen_eur or 0.0)) * tasso_fiat
    quota_prelevabile_30 = capitale_pensione_totale * 0.30

    return render_template('analytics_pensione.html',
                           labels_spese=labels_spese,
                           valori_spese=valori_spese,
                           labels_entrate=labels_entrate,
                           valori_entrate=valori_entrate,
                           tot_entrate=tot_entrate,
                           tot_spese=tot_spese,
                           delta=delta,
                           capitale_pensione_totale=capitale_pensione_totale,
                           quota_prelevabile_30=quota_prelevabile_30,
                           mese_selezionato=mese_selezionato,
                           anno_selezionato=anno_selezionato,
                           simbolo_valuta=simbolo_valuta,
                           titolo_pagina=_('Statistiche Fondo Pensione')
                           )


@app.route('/toggle_stato_asset/<int:asset_id>', methods=['POST'])
@login_required
def toggle_stato_asset(asset_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT stato FROM assets_watch WHERE id = ? AND user_id = ?",
                   (asset_id, current_user.id))
    row = cursor.fetchone()

    if row:
        stato_attuale = (row['stato'] or 'ATTIVO').upper()
        nuovo_stato = 'CHIUSO' if stato_attuale == 'ATTIVO' else 'ATTIVO'
        cursor.execute("UPDATE assets_watch SET stato = ? WHERE id = ? AND user_id = ?",
                       (nuovo_stato, asset_id, current_user.id))
        conn.commit()

    conn.close()
    return redirect(url_for('analytics_investimenti'))


@app.route('/add_asset', methods=['POST'])
@login_required
def add_asset():
    nome = request.form.get('nome_asset')
    investito = request.form.get('capitale_investito')
    attuale = request.form.get('valore_attuale')
    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if nome and investito and attuale:
        conn = get_db_connection()
        cursor = conn.cursor()
        val_investito = float(investito)
        val_attuale = float(attuale)

        cursor.execute('''
            INSERT INTO assets_watch (
                user_id, nome_asset, capitale_investito, valore_attuale, valuta
            )
            VALUES (?, ?, ?, ?, ?)
        ''', (current_user.id, nome, val_investito, val_attuale, user_currency))

        nuovo_asset_id = cursor.lastrowid
        cursor.execute('''
            INSERT INTO assets_history (asset_id, valore_rilevato)
            VALUES (?, ?)
        ''', (nuovo_asset_id, val_attuale))

        conn.commit()
        conn.close()

    return redirect(url_for('analytics_investimenti'))


@app.route('/elimina_asset/<int:asset_id>', methods=['POST'])
@login_required
def elimina_asset(asset_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Verifichiamo che l'asset appartenga all'utente corrente
        cursor.execute(
            'SELECT id FROM assets_watch WHERE id = ? AND user_id = ?',
            (int(asset_id), int(current_user.id))
        )
        asset = cursor.fetchone()

        if asset:
            # Eliminiamo prima le rilevazioni storiche collegate (sicuro anche se foreign_keys è OFF)
            cursor.execute(
                'DELETE FROM assets_history WHERE asset_id = ?',
                (int(asset_id),)
            )
            # Eliminiamo l'asset stesso
            cursor.execute(
                'DELETE FROM assets_watch WHERE id = ? AND user_id = ?',
                (int(asset_id), int(current_user.id))
            )
            conn.commit()

        conn.close()
    except Exception as e:
        print(f"Errore durante l'eliminazione dell'asset: {e}")

    return redirect(url_for('analytics_investimenti'))


@app.route('/update_asset_value', methods=['POST'])
@login_required
def update_asset_value():
    asset_id = request.form.get('asset_id')
    nuovo_valore = request.form.get('nuovo_valore')
    user_currency = getattr(current_user, 'default_currency', 'EUR') or 'EUR'

    if asset_id and nuovo_valore:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT COALESCE(valuta, 'EUR') AS valuta
            FROM assets_watch
            WHERE id = ? AND user_id = ?
        ''', (int(asset_id), current_user.id))
        row_asset = cursor.fetchone()

        if row_asset:
            valuta_asset = row_asset['valuta'] or 'EUR'
            valore_inserito = float(nuovo_valore)

            # Se la valuta corrente differisce da quella nativa dell'asset, convertiamo nella valuta dell'asset
            if user_currency != valuta_asset:
                tasso_verso_asset = float(
                    get_exchange_rate(user_currency, valuta_asset) or 1.0
                )
                valore_da_salvare = valore_inserito * tasso_verso_asset
            else:
                valore_da_salvare = valore_inserito

            cursor.execute('''
                UPDATE assets_watch
                SET valore_attuale = ?, data_aggiornamento = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            ''', (valore_da_salvare, int(asset_id), current_user.id))

            cursor.execute('''
                INSERT INTO assets_history (asset_id, valore_rilevato, data_rilevazione)
                VALUES (?, ?, CURRENT_TIMESTAMP)
            ''', (int(asset_id), valore_da_salvare))

            conn.commit()

        conn.close()

    return redirect(url_for('analytics_investimenti'))


@app.route('/modifica_asset/<int:asset_id>', methods=['POST'])
@login_required
def modifica_asset(asset_id):
    nuovo_nome = request.form.get('nuovo_nome')

    if nuovo_nome:
        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            int_asset_id = int(asset_id)
            int_user_id = int(current_user.id)

            cursor.execute('''
                UPDATE assets_watch
                SET nome_asset = ?
                WHERE id = ? AND user_id = ?
            ''', (nuovo_nome.strip(), int_asset_id, int_user_id))

            conn.commit()
            conn.close()

            # <-- Aggiornato qui!
            return redirect(url_for('analytics_investimenti'))

        except Exception as e:
            print(f"Errore durante la modifica dell'asset: {e}")
            return "Si è verificato un errore", 500

    return redirect(url_for('analytics_investimenti'))  # <-- Aggiornato qui!


@app.route('/elimina_cronologia/<int:history_id>/<tipo>', methods=['POST'])
@login_required
def elimina_cronologia(history_id, tipo):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            'DELETE FROM assets_history WHERE id = ?', (history_id,))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Errore durante l'eliminazione della cronologia: {e}")

    # <-- Aggiornato qui (o gestito in base al tipo)
    return redirect(url_for('analytics_investimenti'))


@app.route('/faq')
def faq():
    return render_template('faq.html')


@app.route('/backup-protetto<path:extra>')
@login_required
def catch_amber(extra):
    # Se Amber sputa la firma dopo l'URL, lo rimandiamo a quella pulita con la firma come parametro
    return redirect(url_for('backup_protetto', signature=extra))


# Cartella temporanea per il caricamento
UPLOAD_FOLDER = 'temp_uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


@app.route('/importa_csv', methods=['GET', 'POST'])
@login_required
def importa_csv():
    if request.method == 'POST':
        if 'file_csv' not in request.files:
            flash("Nessun file selezionato", "danger")
            return redirect(request.url)

        file = request.files['file_csv']
        if file.filename == '':
            return redirect(request.url)

        if file and file.filename.endswith('.csv'):
            filename = secure_filename(file.filename)
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            file.save(filepath)

            try:
                # Chiamiamo il nostro "Cervello"
                dati_anteprima = anteprima_importazione_csv(
                    filepath, current_user.id)

                # 🔥 SICUREZZA: Cancelliamo il file subito dopo la lettura
                if os.path.exists(filepath):
                    os.remove(filepath)
                    print(
                        f"🗑️ File temporaneo {filename} eliminato per privacy.")

                # Nota: passiamo 'transazioni' e 'tutte_categorie' al template
                return render_template('importa_anteprima.html',
                                       transazioni=dati_anteprima,
                                       tutte_categorie=CATEGORIE)

            except Exception as e:
                flash(f"Errore durante l'analisi del file: {e}", "danger")
                return redirect(request.url)

    return render_template('importa_csv.html', tipo_import="BANCA")


@app.route('/importa_blink', methods=['GET', 'POST'])
@login_required
def importa_blink():
    if request.method == 'POST':
        if 'file_csv' not in request.files:
            flash("Nessun file selezionato", "danger")
            return redirect(request.url)

        file = request.files['file_csv']
        if file.filename == '' or not file.filename.endswith('.csv'):
            flash("Formato file non valido. Seleziona un file CSV.", "warning")
            return redirect(request.url)

        filename = secure_filename(file.filename)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)

        try:
            # Data di partenza per ignorare lo storico vecchio
            DATA_START = "2026-08-01"

            dati_anteprima = anteprima_importazione_blink_csv(
                filepath, current_user.id, data_inizio_filtro=DATA_START)

            # Cancelliamo il file temporaneo
            if os.path.exists(filepath):
                os.remove(filepath)

            # Inviamo i dati all'anteprima passando conto_origine="BLINK"
            return render_template('importa_anteprima.html',
                                   transazioni=dati_anteprima,
                                   tutte_categorie=CATEGORIE,
                                   conto_origine="BLINK")

        except Exception as e:
            flash(f"Errore durante l'analisi del file Blink: {e}", "danger")
            return redirect(request.url)

    # Pagina iniziale con il form di upload
    return render_template('importa_csv.html', tipo_import='BLINK')


@app.route('/conferma_importazione', methods=['POST'])
@login_required
def conferma_importazione():
    # Definiamo conn all'inizio così che sia accessibile anche nel blocco 'finally'
    conn = None
    try:
        from db.db_utils import get_db_connection
        form_data = request.form
        indici = [k.split('_')[1]
                  for k in form_data.keys() if k.startswith('data_')]

        count = 0
        skip_count = 0

        # Apriamo la connessione principale
        conn = get_db_connection()
        cursor = conn.cursor()

        for i in indici:
            data = form_data.get(f'data_{i}')
            desc = form_data.get(f'desc_{i}')
            importo = float(form_data.get(f'importo_{i}'))
            categoria = form_data.get(f'cat_{i}')
            sottocategoria = form_data.get(f'sub_{i}')
            controvalore_btc = float(form_data.get(f'btc_{i}'))
            data_competenza = (form_data.get(
                f'comp_{i}') or '').strip() or None

            # --- SCUDO ANTI-DUPLICATO CORAZZATO ---
            # Sostituisce il vecchio blocco per intercettare i giroconti automatici
            if sottocategoria == "Prelievo Contante" or sottocategoria == "Trasferimento":
                cursor.execute('''
                    SELECT id FROM transazioni
                    WHERE user_id = ? AND data = ? AND abs(importo) = abs(?)
                    AND (descrizione = ? OR descrizione LIKE '%Giroconto%' OR descrizione LIKE '%Prelievo%')
                ''', (current_user.id, data, importo, desc))
            else:
                # Per tutte le altre categorie (inclusi Interessi e Rimborsi) usiamo il controllo standard
                cursor.execute('''
                    SELECT id FROM transazioni
                    WHERE user_id = ? AND data = ? AND descrizione = ? AND importo = ?
                ''', (current_user.id, data, desc, importo))

            esiste_gia = cursor.fetchone()

            if esiste_gia:
                skip_count += 1
                print(
                    f"⚠️ Doppione rilevato e saltato: [{data}] {desc[:30]}... ({importo}€)")
                continue

            valore_spot = abs(
                importo / controvalore_btc) if controvalore_btc != 0 else 0

            # Per evitare conflitti di lock, committiamo e chiudiamo momentaneamente la connessione di controllo
            # prima di cedere il controllo alla funzione interna di registrazione
            cursor.close()
            conn.commit()
            conn.close()

            # 1. Recuperiamo il conto (BLINK o BANCA) inviato dalla form
            conto_selezionato = request.form.get('conto_origine', 'BANCA')
            registra_transazione_conto(
                user_id=current_user.id,
                data=data,
                descrizione=desc,
                categoria=categoria,
                sottocategoria=sottocategoria,
                importo=importo,
                conto=conto_selezionato,  # <-- QUI! Dinamico (BANCA o BLINK)
                controvalore_btc=controvalore_btc,
                valore_btc_eur=valore_spot,
                data_competenza=data_competenza
            )

            # Riapriamo subito la connessione per la prossima riga del ciclo o per i mapping
            conn = get_db_connection()
            cursor = conn.cursor()

            # 3. APPRENDIMENTO (Mapping categorie)
            if 'ricorda_mapping' in form_data:
                parola_chiave = desc.split()[0].upper()
                if len(parola_chiave) > 3:
                    conn.execute('''
                        INSERT OR REPLACE INTO mapping_categorie (parola_chiave, categoria, sottocategoria)
                        VALUES (?, ?, ?)
                    ''', (parola_chiave, categoria, sottocategoria))

            count += 1

        # Commit finale se tutto il ciclo si è concluso felicemente
        conn.commit()

        if skip_count > 0:
            flash(
                f"✅ Ottimo Den! Abbiamo importato {count} nuovi movimenti. Rilevati e bloccati {skip_count} duplicati.", "success")
        else:
            flash(
                f"✅ Ottimo Den! Abbiamo importato {count} movimenti con successo.", "success")

        return redirect(url_for('home'))

    except Exception as e:
        flash(f"❌ Errore durante il salvataggio: {e}", "danger")
        return redirect(url_for('importa_csv'))

    finally:
        # Il blocco finally si esegue SEMPRE, garantendo che Beesy non lasci mai file aperti nel limbo
        if conn:
            try:
                conn.close()
            except Exception:
                pass


# storage temporaneo in memoria
TEMP_BACKUPS = {}  # token -> raw_content

# storage temporaneo in memoria
TEMP_BACKUPS = {}  # token -> raw_content

# ATTENZIONE: Questa parte è un laboratorio aperto.
# Obiettivo: rendere il ripristino Nostr su mobile stabile come quello PC.
# Contattami su GitHub se hai idee!


@app.route('/carica-file-temporaneo', methods=['POST'])
@csrf.exempt
def carica_file_temporaneo():
    data = request.get_json()
    if data and 'backup_data' in data:
        session['temp_backup_data'] = data['backup_data']
        print(
            f"DEBUG: File salvato in sessione ({len(data['backup_data'])} caratteri)")
        return "OK", 200
    return "No data", 400


@app.route('/test_nostr_ripristino_protetto', methods=['GET', 'POST'])
@csrf.exempt
def test_nostr_ripristino_protetto():
    if request.args:
        print(f"DEBUG: Parametri ricevuti nell'URL: {request.args}")

    signature = (
        request.args.get("signature")
        or request.args.get("event")
        or request.args.get("result")
    )

    if signature:
        print(
            f"DEBUG: Amber è tornato! Signature (primi 10): {signature[:10]}...")
        raw_content = session.get('temp_backup_data')

        if not raw_content:
            print("DEBUG: ERRORE - File non trovato in sessione!")
            flash("Sessione scaduta o file perso. Riprova.", "error")
            return redirect(url_for('test_nostr_ripristino_protetto'))

        try:
            data = json.loads(raw_content)
            if ripristino_database_completo(current_user.id, data):
                session.pop('temp_backup_data', None)
                print("✅ RIPRISTINO MOBILE COMPLETATO!")
                flash("🔥 Ripristino con Amber riuscito!", "success")
                return redirect(url_for('home'))
        except Exception as e:
            print(f"DEBUG: Errore JSON o DB: {str(e)}")
            flash(f"Errore: {str(e)}", "error")

    return render_template('test_nostr_ripristino_protetto.html')

# FINE LABORATORIO.


@app.context_processor
def inject_dev_mode():
    # Troviamo la cartella dove gira il server
    base_dir = os.path.abspath(os.path.dirname(__file__))
    percorso_file = os.path.join(base_dir, '.dev_mode')

    # Controlliamo se esiste
    is_dev = os.path.exists(percorso_file)

    # STAMPA DI DIAGNOSTICA: Guarda cosa esce nel terminale nero!
    print(f"🔎 DEBUG BADGE: Sto cercando il file in: {percorso_file}")
    print(f"🔮 DEBUG BADGE: Il file esiste davvero? -> {is_dev}")

    return dict(is_dev_mode=is_dev)


@app.route('/api/analytics/drill-down')
@login_required
def api_drill_down():
    categoria = request.args.get('categoria')
    anno = request.args.get('anno')
    mese = request.args.get('mese')
    tipo_movimento = request.args.get('tipo_movimento')
    conto = request.args.get('conto')
    # Raccogliamo il tipo corrente
    tipo_pagina = request.args.get('tipo', 'EURO').upper()

    valuta_pref = getattr(current_user, 'default_currency', 'EUR') or 'EUR'
    simbolo_pref = currency_symbol(valuta_pref)

    if not categoria:
        return jsonify({
            'euro': [],
            'lightning': [],
            'onchain': [],
            'valuta_utente': valuta_pref,
            'simbolo_valuta': simbolo_pref
        })

    categoria = categoria.strip()
    mese = mese.strip() if mese and mese.strip() else None
    anno = anno.strip() if anno and anno.strip() else None
    conto = conto.strip().upper() if conto and conto.strip() else None

    tasso_cambio = 1.0
    if valuta_pref != 'EUR':
        tasso_cambio = get_exchange_rate('EUR', valuta_pref) or 1.0

    conn = get_db_connection()
    cursor = conn.cursor()

    # Gestione categoria 'Altro' o specifica
    if categoria.lower() == 'altro':
        condizione_cat = "(categoria = 'Altro' OR (sottocategoria = 'Altro' AND sottocategoria IS NOT NULL AND sottocategoria != ''))"
        params_base = [current_user.id]
    else:
        condizione_cat = "(categoria = ? OR (sottocategoria = ? AND sottocategoria IS NOT NULL AND sottocategoria != ''))"
        params_base = [current_user.id, categoria, categoria]

    # Filtro temporale separato: EURO usa data_competenza se valorizzata, crypto restano su data
    filtro_tempo_fiat = ""
    params_tempo_fiat = []
    col_data_fiat = "COALESCE(NULLIF(TRIM(data_competenza), ''), data)"

    if mese:
        filtro_tempo_fiat = f"AND SUBSTR({col_data_fiat}, 1, 7) = ?"
        params_tempo_fiat.append(mese)
    elif anno:
        filtro_tempo_fiat = f"AND SUBSTR({col_data_fiat}, 1, 4) = ?"
        params_tempo_fiat.append(anno)

    filtro_tempo_crypto = ""
    params_tempo_crypto = []
    if mese:
        filtro_tempo_crypto = "AND SUBSTR(data, 1, 7) = ?"
        params_tempo_crypto.append(mese)
    elif anno:
        filtro_tempo_crypto = "AND SUBSTR(data, 1, 4) = ?"
        params_tempo_crypto.append(anno)

    lista_euro_convertite = []
    ln_rows = []
    btc_rows = []

    # --- 1. SE SIAMO IN EURO ---
    if tipo_pagina == 'EURO':
        filtro_segno_fiat = "AND importo > 0" if tipo_movimento == 'entrate' else (
            "AND importo < 0" if tipo_movimento == 'spese' else "")
        where_fiat = ["user_id = ?", condizione_cat]
        params_fiat = list(params_base)

        if conto:
            where_fiat.append("conto = ?")
            params_fiat.append(conto)

        if filtro_tempo_fiat:
            where_fiat.append(filtro_tempo_fiat.replace("AND ", "", 1))
            params_fiat.extend(params_tempo_fiat)

        query_fiat = f"""
            SELECT data, data_competenza, descrizione, importo, valuta
            FROM transazioni
            WHERE {" AND ".join(where_fiat)} {filtro_segno_fiat}
            ORDER BY {col_data_fiat} DESC, data DESC
        """
        cursor.execute(query_fiat, tuple(params_fiat))
        euro_rows = cursor.fetchall()

        for r in euro_rows:
            importo_originale = float(r['importo'])
            valuta_origine = r['valuta'] if 'valuta' in r.keys(
            ) and r['valuta'] else 'EUR'

            if valuta_origine == 'EUR' and valuta_pref != 'EUR':
                importo_convertito = importo_originale * tasso_cambio
            elif valuta_origine != 'EUR' and valuta_pref == 'EUR':
                tasso_inv = get_exchange_rate(valuta_origine, 'EUR') or 1.0
                importo_convertito = importo_originale * tasso_inv
            else:
                importo_convertito = importo_originale

            data_comp = r['data_competenza'] if 'data_competenza' in r.keys(
            ) else None
            desc_mostrata = r['descrizione']
            if data_comp:
                desc_mostrata = f"{desc_mostrata} (comp. {data_comp})"

            lista_euro_convertite.append({
                'data': str(r['data']),
                'descrizione': desc_mostrata,
                'importo': round(importo_convertito, 2)
            })

    # --- 2. SE SIAMO IN LIGHTNING ---
    elif tipo_pagina == 'LIGHTNING':
        filtro_segno_ln = "AND satoshi > 0" if tipo_movimento == 'entrate' else (
            "AND satoshi < 0" if tipo_movimento == 'spese' else "")
        where_ln = ["user_id = ?", condizione_cat]
        params_ln = list(params_base) + params_tempo_crypto

        query_ln = f"""
            SELECT data, descrizione, satoshi
            FROM transazioni_lightning
            WHERE {" AND ".join(where_ln)} {filtro_segno_ln}
            ORDER BY data DESC
        """
        cursor.execute(query_ln, tuple(params_ln))
        ln_rows = cursor.fetchall()

    # --- 3. SE SIAMO IN ONCHAIN ---
    elif tipo_pagina == 'ONCHAIN':
        filtro_segno_btc = "AND importo_btc > 0" if tipo_movimento == 'entrate' else (
            "AND importo_btc < 0" if tipo_movimento == 'spese' else "")
        where_btc = ["user_id = ?", condizione_cat]
        params_btc = list(params_base) + params_tempo_crypto

        query_btc = f"""
            SELECT data, descrizione, importo_btc
            FROM transazioni_onchain
            WHERE {" AND ".join(where_btc)} {filtro_segno_btc}
            ORDER BY data DESC
        """
        cursor.execute(query_btc, tuple(params_btc))
        btc_rows = cursor.fetchall()

    conn.close()

    return jsonify({
        'euro': lista_euro_convertite,
        'lightning': [{'data': str(r['data']), 'descrizione': r['descrizione'], 'satoshi': r['satoshi']} for r in ln_rows],
        'onchain': [{'data': str(r['data']), 'descrizione': r['descrizione'], 'importo_btc': r['importo_btc']} for r in btc_rows],
        'valuta_utente': valuta_pref,
        'simbolo_valuta': simbolo_pref
    })


@app.template_filter('currency_symbol')
def currency_symbol(code):
    info = VALUTE_SUPPORTATE.get(code)
    return info['simbolo'] if info else code


@app.template_filter('format_currency')
def format_currency_filter(importo, valuta=None):
    if valuta is None:
        valuta = getattr(current_user, 'default_currency', 'EUR')
    return formatta_importo(importo, valuta)


if __name__ == '__main__':
    # Registrazione blueprint auth
    try:
        from auth import auth_bp
        app.register_blueprint(auth_bp)
    except Exception as e:
        print(f"⚠️ Nota registrazione Auth: {e}")

    # Registrazione blueprint settings (Nuovo)
    try:
        from settings import settings_bp
        app.register_blueprint(settings_bp)
    except Exception as e:
        print(f"⚠️ Nota registrazione Settings: {e}")

    # Avvio del server Flask
    print("🚀 Avvio di Beesy in corso...")
    app.run(host='0.0.0.0', port=5000, debug=True)
