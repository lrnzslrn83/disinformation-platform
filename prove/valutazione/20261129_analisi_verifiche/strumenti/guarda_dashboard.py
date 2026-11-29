"""Apre la dashboard locale in Edge senza finestra, legge i grafici disegnati, clicca barre e salva le immagini.

    guarda_dashboard.py <cartella di uscita> <prove.json>
prove.json: [{"nome", "seduta", "clic": null | {"grafico": "minuti" | "categorie" | "provenienza", "indice": n},
              "claim": "<claim_id, facoltativo>", "apri_riga": true, "altezza_immagine": pixel, "immagine": true}]
"""
import asyncio
import base64
import json
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from tornado.websocket import websocket_connect

sys.stdout.reconfigure(encoding="utf-8")
out, tests = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
out.mkdir(parents=True, exist_ok=True)
EDGE = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if Path(p).is_file())
PORT = 9351


def address(seduta, claim=None):
    query = urllib.parse.quote(f'seduta_id : "{seduta}"' + (f' and claim_id : "{claim}"' if claim else ""))
    return ("http://127.0.0.1:5601/app/dashboards#/view/disinfo-senato-claim-correnti"
            f"?_a=(query:(language:kuery,query:'{query}'))")


# Che cosa si vede: per ogni grafico Vega i testi per nome del segno; indicatori; tabelle; filtri attivi.
STATE = r"""(() => {
 const texts = (svg, name) => [...svg.querySelectorAll('g.' + name + ' text')].map(t => t.textContent);
 const charts = {};
 for (const svg of document.querySelectorAll('.vgaVis svg, [data-test-subj="vgaVisualization"] svg')) {
   const total = texts(svg, 'totale')[0] || '';
   const kind = total.startsWith('Totale') ? 'categorie' : total.startsWith('Claim con candidata') ? 'provenienza' : 'minuti';
   const labels = [...svg.querySelectorAll('g.role-axis-label text')].map(t => t.textContent);
   charts[kind] = {totale: total, avviso: texts(svg, 'avviso')[0] || '', valori: texts(svg, 'valori'), assi: labels,
     aree: [...svg.querySelectorAll('g.aree path')].map(p => { const b = p.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })};
 }
 const text = document.body.innerText;
 return JSON.stringify({charts, testo: text, errori: [...document.querySelectorAll('[data-test-subj="embeddableError"], .vgaVis__messages li')].map(e => e.innerText),
   barra: (document.querySelector('[data-test-subj="queryInput"]') || {}).value || '',
   filtri: [...document.querySelectorAll('[data-test-subj^="filter-badge"], [data-test-subj^="filter "]')].map(e => e.innerText.trim()),
   conteggi_tabelle: (text.match(/\b\d+ documents?\b/g) || []),
   caricamento: document.querySelectorAll('[data-render-complete="false"], .euiLoadingChart').length});
})()"""


async def main():
    profile = tempfile.mkdtemp(prefix="edge_kibana_", dir=out)
    process = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
                                "--no-first-run", "--disable-sync", "--window-size=1700,3300", "about:blank"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = []
    try:
        pages = []
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=2) as response:
                    pages = [p for p in json.load(response) if p["type"] == "page"]
                if pages:
                    break
            except OSError:
                pass
            await asyncio.sleep(0.5)
        socket = await websocket_connect(pages[0]["webSocketDebuggerUrl"], max_message_size=200_000_000)
        counter = 0

        async def call(method, **parameters):
            nonlocal counter
            counter += 1
            await socket.write_message(json.dumps({"id": counter, "method": method, "params": parameters}))
            while True:
                message = json.loads(await socket.read_message())
                if message.get("id") == counter:
                    return message.get("result", message)

        async def fresh_tab():
            nonlocal socket
            created = await call("Target.createTarget", url="about:blank")
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=5) as response:
                target = next(p for p in json.load(response) if p["id"] == created["targetId"])
            old_socket = socket
            socket = await websocket_connect(target["webSocketDebuggerUrl"], max_message_size=200_000_000)
            old_socket.close()
            await call("Page.enable")

        async def settle(rounds=90):
            previous, stable, state = None, 0, {}
            for _ in range(rounds):
                await asyncio.sleep(2)
                result = await call("Runtime.evaluate", expression=STATE, returnByValue=True)
                state = json.loads(result["result"]["value"])
                signature = json.dumps([state["charts"], state["conteggi_tabelle"], state["filtri"], len(state["testo"])])
                ready = len(state["charts"]) == 3 and not state["caricamento"] and signature == previous
                stable = stable + 1 if ready else 0
                previous = signature
                if stable >= 3:
                    return state, True
            return state, False

        await call("Page.enable")
        for test in tests:
            await fresh_tab()  # una scheda nuova non eredita la memoria di sessione
            # Kibana ricorda i filtri nella sessione del browser: ogni prova parte da zero.
            await call("Storage.clearDataForOrigin", origin="http://127.0.0.1:5601", storageTypes="all")
            await call("Page.navigate", url=address(test["seduta"], test.get("claim")))
            state, stable = await settle()
            entry = {"nome": test["nome"], "url": address(test["seduta"], test.get("claim")), "stabile": stable}
            if test.get("clic"):
                x, y = state["charts"][test["clic"]["grafico"]]["aree"][test["clic"]["indice"]]
                for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                    await call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
                    await asyncio.sleep(0.2)
                await asyncio.sleep(4)
                state, stable = await settle()
                await call("Input.dispatchMouseEvent", type="mouseMoved", x=5, y=5)
                entry["stabile_dopo_il_clic"] = stable
            if test.get("apri_riga"):
                # Prima riga della tabella di lettura: si apre il dettaglio come farebbe una persona.
                opened = await call("Runtime.evaluate", returnByValue=True, expression="""(() => {
                  const b = document.querySelector('[data-test-subj="docTableExpandToggleColumn"]');
                  if (!b) return false; b.scrollIntoView({block: 'center'}); b.click(); return true; })()""")
                await asyncio.sleep(6)
                flyout = await call("Runtime.evaluate", returnByValue=True, expression="""(() => {
                  const f = document.querySelector('[data-test-subj="docViewerFlyout"], .euiFlyout');
                  return f ? f.innerText : ''; })()""")
                entry["riga_aperta"] = opened["result"]["value"]
                (out / f"{test['nome']}_dettaglio.txt").write_text(flyout["result"]["value"], encoding="utf-8")
            if test.get("immagine"):
                await asyncio.sleep(2)
                options = {"format": "png", "captureBeyondViewport": True}
                if test.get("altezza_immagine"):
                    options["clip"] = {"x": 0, "y": 0, "width": 1700, "height": test["altezza_immagine"], "scale": 1}
                if test.get("apri_riga"):
                    # Il dettaglio è fisso nella finestra: si fotografa la finestra, eventualmente solo in alto.
                    options.pop("captureBeyondViewport")
                shot = await call("Page.captureScreenshot", **options)
                (out / f"{test['nome']}.png").write_bytes(base64.b64decode(shot["data"]))
            text = state.pop("testo")
            (out / f"{test['nome']}.txt").write_text(text, encoding="utf-8")
            for chart in state["charts"].values():
                chart.pop("aree")
            entry.update(state)
            report.append(entry)
            print(f"\n== {test['nome']} | stabile {entry['stabile']} | barra: {entry['barra']}")
            for name, chart in sorted(entry["charts"].items()):
                print(f"   {name}: {chart['totale']} | {chart['avviso']}\n      valori sulle barre: {chart['valori']}\n      assi: {chart['assi'][:48]}")
            print(f"   filtri attivi: {entry['filtri']} | righe nelle tabelle: {entry['conteggi_tabelle']} | errori: {entry['errori']}")
    finally:
        process.terminate()
    (out / "lettura_dashboard.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


asyncio.run(main())
