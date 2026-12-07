// K1 Schede — racconta al Guscio le schede aperte e ne porta davanti una.
// Parla solo con il ponte locale (ponte.py, "it.k1.schede"): niente rete.
// Una porta nativa aperta tiene sveglio il service worker.

const PONTE = "it.k1.schede";
let porta = null;
let timerInvio = null;

function collega() {
  try {
    porta = chrome.runtime.connectNative(PONTE);
  } catch (e) {
    porta = null;
    setTimeout(collega, 5000);
    return;
  }
  porta.onMessage.addListener(suComando);
  porta.onDisconnect.addListener(() => {
    porta = null;
    setTimeout(collega, 5000); // il ponte è caduto: si riprova
  });
  inviaPresto();
}

// Tanti eventi di fila (es. caricamento di una pagina) diventano un invio solo.
function inviaPresto() {
  clearTimeout(timerInvio);
  timerInvio = setTimeout(invia, 300);
}

async function invia() {
  if (!porta) return;
  const finestre = await chrome.windows.getAll({ populate: true, windowTypes: ["normal"] });
  const schede = [];
  for (const w of finestre) {
    for (const t of w.tabs) {
      schede.push({
        id: t.id,
        finestra: w.id,
        titolo: t.title || "",
        url: t.url || t.pendingUrl || "",
        attiva: t.active,
        ridotta: w.state === "minimized",
      });
    }
  }
  porta.postMessage({ schede });
}

async function suComando(msg) {
  if (typeof msg.attiva !== "number") return;
  try {
    const t = await chrome.tabs.update(msg.attiva, { active: true });
    await chrome.windows.update(t.windowId, { focused: true, state: "normal" });
    porta && porta.postMessage({ attivata: t.id, titolo: t.title || "" });
  } catch (e) {
    inviaPresto(); // la scheda non c'è più: il Guscio riceve l'elenco nuovo
  }
}

for (const ev of [chrome.tabs.onCreated, chrome.tabs.onRemoved, chrome.tabs.onUpdated,
                  chrome.tabs.onActivated, chrome.tabs.onMoved, chrome.tabs.onAttached,
                  chrome.tabs.onDetached, chrome.windows.onCreated, chrome.windows.onRemoved,
                  chrome.windows.onBoundsChanged]) {
  if (ev) ev.addListener(inviaPresto); // Firefox non ha tutti gli eventi di Chrome
}

collega();
