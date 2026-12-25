/* Visar att förslagen håller på att tas fram (kan ta upp till en halv minut). */
(function () {
    "use strict";

    function setWaiting(form, isWaiting) {
        const button = form.querySelector('button[type="submit"]');
        const notice = form.querySelector(".o_reco_wait");
        button.disabled = isWaiting;
        notice.classList.toggle("d-none", !isWaiting);
    }

    document.addEventListener("submit", (event) => {
        if (event.target.matches("form.o_reco_form")) {
            setWaiting(event.target, true);
        }
    });

    // Bakåtknappen kan återställa sidan ur cachen med knappen fortfarande låst.
    window.addEventListener("pageshow", () => {
        document.querySelectorAll("form.o_reco_form").forEach((form) => setWaiting(form, false));
    });
})();
