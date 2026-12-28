/* Trädet på /my/food: spara utan att sidan laddas om, och sök.
 * Utan skript fungerar formulären ändå; då ritas hela sidan om. */
(function () {
    "use strict";

    const CONTENT = "#o_food_content";
    const ROUTES = ["/my/food/set", "/my/food/add", "/my/food/delete"];
    let busy = false;

    const openIds = () =>
        Array.from(document.querySelectorAll(CONTENT + " details[open][id]"), (el) => el.id);

    function filterTree(query) {
        const wanted = query.trim().toLocaleLowerCase("sv");
        const nodes = Array.from(document.querySelectorAll(CONTENT + " .o_food_node"));
        // Bakifrån: barnen avgörs före sina familjer.
        nodes.reverse().forEach((node) => {
            const hit = !wanted || node.dataset.search.includes(wanted);
            const group = node.querySelector(":scope > .o_food_group");
            const childHit = !!group && !!group.querySelector(".o_food_node:not(.d-none)");
            node.classList.toggle("d-none", !hit && !childHit);
            if (group && wanted && childHit) {
                group.open = true;
            }
        });
    }

    function showSearch() {
        document.querySelectorAll(CONTENT + " .o_food_search").forEach((input) => {
            input.classList.remove("d-none");
        });
    }

    async function replaceContent(url, options) {
        const open = openIds();
        const query = document.querySelector(CONTENT + " .o_food_search")?.value || "";
        const scroll = window.scrollY;
        const response = await fetch(url, options);
        if (!response.ok) {
            throw new Error("HTTP " + response.status);
        }
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const fresh = page.querySelector(CONTENT);
        if (!fresh) {
            window.location.reload(); // till exempel utloggad
            return;
        }
        document.querySelector(CONTENT).replaceWith(fresh);
        open.forEach((id) => {
            const details = document.getElementById(id);
            if (details) {
                details.open = true;
            }
        });
        showSearch();
        const search = fresh.querySelector(".o_food_search");
        if (search && query) {
            search.value = query;
            filterTree(query);
        }
        window.scrollTo(0, scroll);
    }

    async function run(url, options) {
        if (busy) {
            return;
        }
        busy = true;
        try {
            await replaceContent(url, options);
        } catch {
            window.alert("Det gick inte att spara. Ladda om sidan och försök igen.");
        } finally {
            busy = false;
        }
    }

    document.addEventListener("submit", (event) => {
        const form = event.target;
        const action = form.getAttribute("action");
        if (!form.closest(CONTENT) || !ROUTES.includes(action)) {
            return;
        }
        event.preventDefault();
        const body = new FormData(form);
        if (event.submitter?.name) {
            body.set(event.submitter.name, event.submitter.value);
        }
        run(action, { method: "POST", body });
    });

    document.addEventListener("click", (event) => {
        const cancel = event.target.closest(CONTENT + " .o_food_cancel");
        if (cancel) {
            event.preventDefault();
            run(cancel.getAttribute("href"), {});
        }
    });

    document.addEventListener("input", (event) => {
        if (event.target.matches(CONTENT + " .o_food_search")) {
            filterTree(event.target.value);
        }
    });

    // Ett förslag fyller i familjen, men skriver inte över ett eget val.
    document.addEventListener("input", (event) => {
        if (!event.target.matches(CONTENT + " #new_name")) {
            return;
        }
        const wanted = event.target.value.trim().toLocaleLowerCase("sv");
        const hit = Array.from(event.target.list?.options || [])
            .find((option) => option.value.toLocaleLowerCase("sv") === wanted);
        const family = event.target.form.elements.parent_id;
        if (hit && (!family.value || family.dataset.suggested)) {
            family.value = hit.dataset.parent;
            family.dataset.suggested = "1";
        } else if (!hit && family.dataset.suggested) {
            family.value = "";
            delete family.dataset.suggested;
        }
    });

    document.addEventListener("change", (event) => {
        if (event.target.matches(CONTENT + " #parent_id")) {
            delete event.target.dataset.suggested;
        }
    });

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", showSearch);
    } else {
        showSearch();
    }
})();
