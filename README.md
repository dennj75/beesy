# <strong style="color: #f39c12">₿eesy</strong> Bitcoin Expense Tracker 🐝⚡

> **"Your Node, Your Rules. Your Data, Your Privacy."**

[![GitHub license](https://img.shields.io/github/license/dennj75/beesy?style=flat-square)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/dennj75/beesy?style=flat-square)](https://github.com/dennj75/beesy/stargazers)

---

## ⚠️ IMPORTANT DISCLAIMER (READ BEFORE USE)

This project is an **EXPERIMENTAL EDUCATIONAL LABORATORY**.

- **NOT** production-ready software.
- **DO NOT** entrust critical financial data to this system without external backups.
- The author is **NOT** responsible for any data loss or security vulnerabilities.
- **PRIVACY:** By running this software locally, your data stays in your SQLite database (`.db`). You are solely responsible for its custody.

---

## 🌟 Key Features (v0.4.0)

### 📊 Advanced Analytics & Historical Valuation

- **Interactive Dashboards (Chart.js):** Track income, expenses, and savings efficiency with category-level drill-down modal views across Fiat, Lightning, and On-Chain transactions.
- **Historical Trend Charts:** Line charts for **Lightning** and **On-Chain** balances converted into your **preferred fiat currency** (EUR, USD, CHF, etc.) rather than raw sats/BTC, using historical BTC prices (`prezzi_btc`) and cached exchange rates.

### ⚡ Lightning & On-Chain Precision

- **Net On-Chain Balance & Ledger Alignment:** Accurate BTC balance and live countervalue calculations that properly account for transaction fees on inflows vs. net outflows, keeping Beesy aligned with external hardware wallets (e.g. Ledger).
- **Unified Transaction UI & Bulk Actions:** Responsive horizontal balance cards, pill-style CSV export buttons, and checkbox-driven quick actions for bulk editing and deleting across Fiat, Lightning, and On-Chain views.

  ### ⚙️ Modular Architecture & Dedicated Settings
  - **Clean Separation of Concerns:** Core identity & security (`auth_bp`) are cleanly decoupled from application preferences (`settings_bp`).
  - **Dedicated Settings Panel (`/impostazioni`):** Autonomous management of default currency (AUD, USD, GBP, JPY, CHF, BRL, EUR, etc.) and upcoming interface preferences.

  ### 💱 Foreign Currency and Exchange Rate Management
  - **Automatic Conversion:** Support for historical and real-time exchange rates for fiduciary and savings transactions (e.g., pension funds, securities).
  - **Multi-Currency Integration:** Transaction entry and automatic calculation of equivalent value in EUR and Bitcoin (both On-Chain and Lightning).

  - 🌍 **Internationalization (i18n):** Multi-language localization engine powered by Flask-Babel / GNU gettext. Fully supports English, Chinese, and Italian language profiles.
  - 📊 **Advanced Analytics & Drill-Down:** Integrated dashboards powered by Chart.js. Track income, expenses, and savings efficiency with category-level drill-down modal views across Fiat, Lightning, and On-Chain transactions.
  - **📱 Mobile Success & Portability:** Full mobile compatibility tested via ngrok. 100% success rate on mobile database restoration, allowing you to manage your finances on the go without a central server.
  - **🔑 Nostr Native Auth:**
    - **Desktop:** Password-less login via NIP-07 extensions (Alby, nos2x).
    - **Mobile:** Experimental login via Amber (Nostr Signer) on Android using the intent protocol.
  - ⚡ **Lightning & On-Chain:** Multi-asset management with Satoshi-precision transaction tracking.
  - **🛡️ Zero-Knowledge Encrypted Backups:** Backup files (`.json.enc`) encrypted locally via **Fernet (AES-128-CBC + HMAC SHA-256)** using a Master Key derived with **PBKDF2HMAC (SHA-256)**.
  - **🪂 Parachute Test (Disaster Recovery):** Standalone CLI script (`test_backup.py`) located in the root directory. Decrypt and inspect your `.json.enc` backups completely offline without running the main application server.

  ***

  ## 📸 Screenshots

  |                    Dashboard                     |                  Analytics                  |
  | :----------------------------------------------: | :-----------------------------------------: |
  | ![Dashboard](/static/img/Dashboard_20260502.png) | ![Analytics](static/img/Chart_20260502.png) |

  ***

  ### 🛠️ Tech Stack

  | Component        | Technology                    | Role                                                      |
  | :--------------- | :---------------------------- | :-------------------------------------------------------- |
  | **Backend**      | Flask (Python) / Blueprints   | Modular server-side logic & API management                |
  | **Data Viz**     | **Chart.js**                  | Interactive bar and doughnut charts with modal drill-down |
  | **Database**     | SQLite                        | Local-first, private data storage                         |
  | **Security**     | Fernet (PBKDF2HMAC + SHA-256) | Zero-knowledge local encryption for backups               |
  | **Localization** | **Flask-Babel / gettext**     | Server-side i18n translation framework (IT, EN, ZH)       |
  | **Auth**         | Nostr (Amber / NIP-07)        | Decentralized, password-less authentication               |
  | **Dev Method**   | **Vibe Coding**               | Building with passion and real-time iteration             |

  ***

  ## 🚀 Quick Start (Self-Hosted)

  ### 1. Prerequisites
  - Python 3.9+
  - [Visual Studio Code (VSC)](https://code.visualstudio.com/) recommended.
  - Active internet connection (for BTC price APIs).

  ### 2. Setup

  #### 1. Clone the repository

  ```bash
  git clone https://github.com/dennj75/beesy.git
  cd beesy
  ```

  #### 2. Create and activate virtual environment(first time only)

  Windows (PowerShell / CMD)

  ```bash
  py -m venv .venv
  .\.venv\Scripts\activate
  ```

  Linux / macOS

  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

  💡 Troubleshooting: If py -m venv .venv hangs or fails during setup, run:

  ```bash
  py -m venv .venv --without-pip
  .\.venv\Scripts\activate
  python -m ensurepip
  ```

  3. Install dependencies

  ```bash
  pip install -r requirements.txt
  ```

  4. Compile translation files (i18n)

  ```bash
  pybabel compile -d translations
  ```

  5. Launch Beesy

  ```bash
  python app.py
  ```

  Open your browser and go to:

  👉 http://localhost:5000

  ## 🧪 "Nostr" & Mobile Laboratory

  ⚡ **Nostr Authentication: The Magic of Amber**
  <strong style="color: #f39c12">₿eesy</strong> leverages the power of the Nostr protocol to provide a secure, password-less experience.
  - **Desktop:** Use any NIP-07 browser extension (like nos2x or Alby).
  - **Mobile (Amber):** On Android, <strong style="color: #f39c12">₿eesy</strong> triggers an Android Intent. Amber pops up, you approve the signature, and you are logged in. Your private key never touches our code.

  ***

  ## 🔏 Privacy-First Architecture & Disaster Recovery

  🛡️ **Zero-Knowledge Backup System**

  We implemented a robust backup system to ensure you never lose your data:
  - **Passphrase Derived Encryption: Local** .json.enc files are protected by a key generated via PBKDF2HMAC with SHA-256.
  - **Fernet Specification**: Data payload encryption utilizes 128-bit AES in CBC mode with PKCS7 padding and HMAC authentication using SHA-256. -**Standalone Recovery**: Run python test_backup.py from any terminal to decrypt your backups directly using your passphrase. Guaranteed data sovereignty even if the application server is unreachable.
  - **Traditional Users:** Your backup is encrypted using a Master Key derived from your password. Even if someone steals your backup file, they cannot read it without your Beesy password.
  - **Nostr Users:** Quick JSON export/import for seamless identity portability.
  - **Mobile Ready:** Restore your history directly from your smartphone browser with 100% success rate on traditional accounts.

  ***

  ## 🛠️ Roadmap & Contributions
  - [x] **Encrypted Backup & Restore:** Fully functional on PC and Mobile.
  - [x] **Advanced Analytics:** Real-time visual dashboards (Chart.js).
  - [x] **Plug & Play DB:** Automatic database and table creation on first run.
  - [x] Parachute Offline Test: Independent recovery CLI tool (test_backup.py).
  - [x] **Multi-language Support (i18n):** Translating the interface into English and Chinese to reach the global Bitcoin community. 🌍
  - [x] **Detailed History:** Transaction drill-down within the Analytics page.
  - [x] **Multi-currency support:** Beyond EUR (USD, CHF, etc.).
  - [x] **Historical Crypto Valuation:** Line charts in user-selected fiat currency using local BTC price history.
  - [x] **Net On-Chain Balance:** Fee handling aligned with external hardware wallets.
  - [ ] **Docker Support:** One-click deployment for Umbrel/Raspberry Pi.

  ***

  ## 👨‍💻 Behind the Code: A "Vibe Coding" Story

  This project is a labor of love by a **self-taught developer**.
  - **Learning by doing:** ₿eesy is my first major project shared on GitHub.
  - **Bitcoin in my heart:** I built this because Bitcoin is a fundamental part of my journey.
  - **Vibe Coding:** I believe in building software that feels right, iterating quickly, and learning through the "vibe" of the development process.

  ***

  ## 💜 Connect on Nostr

  If you want to follow the development or get in touch in a decentralized way:
  - **Developer (@Dennj75):** [dennj75@nostr.red](https://primal.net/p/npub1lejpu7ms5j6y7srv32ndxw4m9j5vp7tgdjpsxw32h3r2y7zpqtdsdumyk0)
    - `npub1lejpu7ms5j6y7srv32ndxw4m9j5vp7tgdjpsxw32h3r2y7zpqtdsdumyk0`
  - **Beesy Project:** [beesy@nostrcheck.me](https://primal.net/p/npub1k8dfux202k788vm955rn4wrckvavuxxr3202wlpsa2h97d4tlkrsp57qcv)
    - `npub1k8dfux202k788vm955rn4wrckvavuxxr3202wlpsa2h97d4tlkrsp57qcv`

  ***

  ## 🇮🇹 Versione Italiana

  <strong style="color: #f39c12">₿eesy</strong> è un tracker di spese "Bitcoin-first" progettato per la privacy totale.
  - **Analytics Avanzate:** Grafici interattivi (in tempo reale per Bitcoin Onchain e Lightning) per monitorare entrate, uscite e tasso di risparmio.
  - **Backup Cifrato:** Esporta i tuoi dati in formato AES-256 sicuro.
  - **Senza Password:** Prova il login Nostr tramite estensioni browser o Amber su Android.
  - **Ripristino Mobile:** Funzionante al 100% per account tradizionali.
  - **Analytics Avanzate:** Grafici interattivi (barre, torta e andamento storico in valuta fiat per On-chain e Lightning) per monitorare entrate, uscite e tasso di risparmio.
  - **Precisione On-chain:** Saldo netto BTC e controvalore live allineati ai wallet hardware (es. Ledger) con gestione delle fee.

  | <strong style="color: #f39c12">₿eesy</strong> | Building in public 🚀 | Stay humble, stack sats ⚡

  ## 🛠️ Useful Commands for Development

  ### Updating dependencies (must be done if you install new packages)

  ```bash
  pip freeze > requirements.txt
  ```
