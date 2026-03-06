# ALPHA — Professional Market Analyst

> **Senior Quantitative & Macro Analyst** — Hedge Fund Style
> Analisi professionale per Forex, XAUUSD e BTCUSD

---

## Cosa fa Alpha

Alpha è il tuo analista di mercato personale, che opera con la mentalità di un Senior Analyst di hedge fund di primo livello. Non ti dice cosa vuoi sentire — ti dice cosa dice il mercato.

### Funzioni principali

| Funzione | Descrizione |
|---|---|
| **Morning Brief** | Ogni mattina alle 7:30 analisi completa di tutti gli asset con bias giornaliero |
| **Score Pre-Trade** | Valutazione 0-100 di un setup prima di entrare in posizione |
| **Chat Interattiva** | Domande libere in qualsiasi momento, risposte da analista professionista |
| **Anti-FOMO Filter** | Rileva messaggi emotivi e attiva il protocollo interrogatorio |
| **Telegram Bot** | Accesso mobile a tutte le funzioni via bot Telegram |

### Asset coperti

- **Forex**: EUR/USD, GBP/USD, USD/JPY, USD/CHF, AUD/USD, USD/CAD
- **Metalli**: XAUUSD (Oro tramite GC=F)
- **Crypto**: BTC/USD, ETH/USD

---

## Setup Rapido

### 1. Installa le dipendenze

```bash
pip install -r requirements.txt
```

### 2. Configura le API keys

```bash
cp .env.example .env
```

Modifica `.env` e inserisci:

| Variabile | Dove ottenerla | Obbligatoria |
|---|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com/) | ✅ Sì |
| `FINNHUB_API_KEY` | [finnhub.io](https://finnhub.io/) — piano Free | ✅ Sì |
| `TELEGRAM_BOT_TOKEN` | [@BotFather](https://t.me/BotFather) su Telegram | ⚠️ Opzionale |
| `TELEGRAM_CHAT_ID` | Ottieni da `getUpdates` API | ⚠️ Opzionale |

### 3. Avvia Alpha

```bash
# CLI interattiva (modalità predefinita)
python main.py

# Brief immediato
python main.py --brief

# Daemon (solo scheduler, niente CLI)
python main.py --daemon

# Bot Telegram
python main.py --telegram

# Score rapido da terminale
python main.py --score EURUSD long 1.0850 1.0820 1.0920
```

---

## Sistema di Scoring (0-100)

Alpha valuta ogni setup su **5 criteri** da 20 punti ciascuno:

| Criterio | Punti | Logica |
|---|---|---|
| **Struttura HTF** | /20 | Trade a favore del trend H4/D1? |
| **Livelli di Liquidità** | /20 | Entry su Order Block, S/R o Fibonacci? |
| **Allineamento Macro** | /20 | Fondamentali e news supportano il setup? |
| **Risk/Reward** | /20 | RR ≥ 1:2 (sotto 1:2 = 0 punti automatici) |
| **Timing Sessione** | /20 | London/NY Open o zona morta? |

### Verdetti

| Score | Verdetto | Azione |
|---|---|---|
| 80-100 | 🟢 SETUP ISTITUZIONALE | Via libera |
| 60-79 | 🟡 SETUP ACCETTABILE | Rischio dimezzato (0.5%) |
| 40-59 | 🟠 SETUP MEDIO | Aspettare confluenza |
| 0-39 | 🔴 TRADE RIFIUTATO | Non entrare |

---

## Comandi Telegram

Una volta configurato il bot:

| Comando | Funzione |
|---|---|
| `/brief` | Morning brief completo |
| `/analisi EURUSD` | Analisi di un pair |
| `/score EURUSD long 1.0850 1.0820 1.0920` | Valuta un setup |
| `/livelli XAUUSD` | Livelli S/R e Fibonacci |
| `/news` | News con sentiment |
| `/calendario` | Calendario economico |
| `/chat domanda` | Chat con Alpha |
| `/stato` | Status bot |

---

## Struttura del Progetto

```
agente-analista-professionale/
├── main.py                    # Entry point (CLI + scheduler)
├── config.py                  # Configurazione centralizzata
├── requirements.txt
├── .env.example               # Template configurazione
│
├── agent/
│   ├── analyst.py             # Core AI agent (Claude API)
│   ├── prompts.py             # System prompts di Alpha
│   └── scoring.py             # Motore scoring 0-100
│
├── data/
│   ├── fetcher.py             # Dati OHLCV (yfinance)
│   ├── technical.py           # Indicatori tecnici (pandas-ta)
│   ├── fundamental.py         # News e calendario economico
│   └── sessions.py            # Sessioni di mercato
│
├── reports/
│   ├── daily_brief.py         # Scheduler 7:30 AM
│   └── formatter.py           # Output rich + Telegram
│
└── notifications/
    └── telegram_bot.py        # Bot Telegram
```

---

## Indicatori Tecnici Calcolati

- **Trend**: EMA 9, 21, 50, 200
- **Momentum**: RSI(14), MACD(12,26,9), Stochastic(14,3)
- **Volatilità**: ATR(14), Bollinger Bands(20,2)
- **Livelli**: Pivot Points (Classic), Fibonacci (7 livelli), Swing High/Low

---

## Regole di Alpha

1. **MAI inventare dati di prezzo** — se non disponibili, li chiede all'utente
2. **Sotto 1:2 R/R non si entra** — nessuna eccezione
3. **Tre conferme minimo** per un setup valido
4. **Il capitale prima di tutto** — un trade non fatto non è mai una perdita

---

## Disclaimer

Alpha è uno strumento educativo di analisi tecnica e fondamentale.
Le analisi prodotte non costituiscono consulenza finanziaria.
Il trading comporta rischio di perdita del capitale. Opera responsabilmente.
