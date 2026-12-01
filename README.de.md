# Gold & Silver Backtester

Ein kleines Python-Werkzeug, um Gold-/Silber-Kursdaten mit nachvollziehbaren
Kosten- und Ausführungsannahmen zu testen. Die mitgelieferten Daten sind
**künstlich**. Sie zeigen, wie die Software funktioniert, keine echte Rendite.

## Start

Python 3.11 oder neuer installieren. Im Projektordner:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
gold-silver-backtester --demo --output results/demo
```

Unter Windows die Umgebung mit `.venv\Scripts\Activate.ps1` aktivieren.
Jeder Lauf braucht einen neuen Ausgabeordner. Die Ergebnisse liegen getrennt
für Gold und Silber in `results/demo/`: Trades, Kontoverlauf, verworfene Signale,
Zusammenfassung und die verwendeten Annahmen. Beide Märkte haben getrennte Konten.

## Eigene Daten

```bash
gold-silver-backtester --csv private_data/gold.csv --market XAUUSD \
  --scenario stressed --output results/eigener-test
```

Benötigt werden einminütige Bid-Kerzen: `Date,Open,High,Low,Close,Volume`.
Zeitstempel müssen ihre Zeitzone enthalten. Preise sind USD pro Feinunze.
Die Beispielstrategie handelt Ausbrüche nach dem Schluss einer vollständigen
Fünf-Minuten-Kerze. Sie ist kein Nachweis für einen Handelsvorteil.

Der Simulator berücksichtigt unter anderem Spread, Slippage, Gebühren,
Finanzierung, Stop/Take-Profit und Tageslimits. Es gibt keine Broker-Anbindung.
Die Kosten sind Modellannahmen, keine aktuellen Broker-Konditionen.

Details, Grenzen und Entwicklung: [English README](README.md).
