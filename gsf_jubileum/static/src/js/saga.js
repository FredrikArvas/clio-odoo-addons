/* GSF Jubileum — Sagagodkännande (familjens svar på publiceringsversionen) */
(function () {
    "use strict";

    const root = document.querySelector(".gsf-saga-root");
    if (!root) return;

    const token       = root.dataset.token;
    const btnGodkann  = document.getElementById("gsf-saga-godkann");
    const btnOnska    = document.getElementById("gsf-saga-onska");
    const btnSkicka   = document.getElementById("gsf-saga-skicka-onskemal");
    const onskeBox    = document.getElementById("gsf-saga-onskebox");
    const onskeText   = document.getElementById("gsf-saga-onsketext");
    const msg         = document.getElementById("gsf-saga-msg");
    const actions     = document.getElementById("gsf-saga-actions");
    if (!btnGodkann) return;

    async function jsonRpc(path, params) {
        const resp = await fetch(path, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Requested-With": "XMLHttpRequest",
            },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", id: Date.now(), params: params }),
        });
        const data = await resp.json();
        if (data.error) throw new Error(data.error.data?.message || data.error.message || "Fel");
        return data.result;
    }

    function setBusy(on) {
        [btnGodkann, btnOnska, btnSkicka].forEach(function (b) { if (b) b.disabled = on; });
    }

    async function svara(params) {
        setBusy(true);
        msg.textContent = "";
        try {
            const result = await jsonRpc("/jubileum/" + token + "/saga/svar", params);
            if (result.error) {
                msg.textContent = "⚠️ " + result.error;
                setBusy(false);
                return;
            }
            actions.style.display = "none";
            onskeBox.style.display = "none";
            msg.innerHTML = result.beslut === "godkann"
                ? "<strong>Tack!</strong> Berättelsen är godkänd och tas med i jubileumsskriften."
                : "<strong>Tack!</strong> Era önskemål är sparade — Fredrik justerar texten och hör av sig med en ny version.";
        } catch (e) {
            msg.textContent = "⚠️ Något gick fel. Försök igen om en stund.";
            setBusy(false);
        }
    }

    btnGodkann.addEventListener("click", function () { svara({ beslut: "godkann" }); });
    btnOnska.addEventListener("click", function () {
        onskeBox.style.display = "block";
        onskeText.focus();
    });
    btnSkicka.addEventListener("click", function () {
        const text = (onskeText.value || "").trim();
        if (!text) { msg.textContent = "Skriv vad du vill ändra."; return; }
        svara({ beslut: "onskemal", onskemal: text });
    });
})();
