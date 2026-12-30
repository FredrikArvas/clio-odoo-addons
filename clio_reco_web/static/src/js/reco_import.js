/* Förhandsvisar utan att ladda om sidan, så att den valda filen ligger kvar till "Läs in". */
(function () {
    "use strict";

    const RESULT = "#o_reco_import_result";

    function setWaiting(form, isWaiting) {
        form.querySelector('button[type="submit"]').disabled = isWaiting;
        form.querySelector(".o_reco_wait").classList.toggle("d-none", !isWaiting);
    }

    async function preview(form, button) {
        const body = new FormData(form);
        body.set("action", button.value);
        setWaiting(form, true);
        try {
            const response = await fetch(form.action, {method: "POST", body: body});
            const page = new DOMParser().parseFromString(await response.text(), "text/html");
            const result = page.querySelector(RESULT);
            if (!response.ok || !result) {
                throw new Error("Oväntat svar");
            }
            document.querySelector(RESULT).replaceWith(result);
        } catch (error) {
            console.warn("Förhandsvisningen misslyckades", error);
            const notice = document.createElement("div");
            notice.className = "alert alert-danger";
            notice.textContent = "Något gick fel. Ladda om sidan och försök igen.";
            document.querySelector(RESULT).replaceChildren(notice);
        } finally {
            setWaiting(form, false);
        }
    }

    document.addEventListener("submit", (event) => {
        const form = event.target;
        if (!form.matches("form.o_reco_import")) {
            return;
        }
        if (event.submitter && event.submitter.value === "preview") {
            event.preventDefault();
            preview(form, event.submitter);
        } else if (event.submitter) {
            // Skydd mot dubbelklick; knappens värde har redan följt med.
            setTimeout(() => { event.submitter.disabled = true; }, 0);
        }
    });

    // Ny fil: gammal förhandsvisning gäller inte längre.
    document.addEventListener("change", (event) => {
        if (event.target.matches("form.o_reco_import input[type=file]")) {
            document.querySelector(RESULT).replaceChildren();
        }
    });
})();
