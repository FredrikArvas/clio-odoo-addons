/* "Var möts vi?": en ring per genre, två personer. Underlaget ligger i data-venn.
   Skissen som bygget utgår från finns i reference/reco_venn_skiss.html. */
(function () {
    "use strict";

    const SVG_NS = "http://www.w3.org/2000/svg";
    const SVG_TAGS = ["svg", "circle", "text", "g", "path", "defs", "pattern", "rect", "title"];
    const SIZE = { w: 360, h: 400, r: 104 };
    // Ringarna har fasta lägen: en ring flyttar sig aldrig när en annan väljs bort.
    const SLOTS = [
        { x: 136, y: 152, label: [8, 22, "start"], nameAngles: [198, 262] },
        { x: 224, y: 152, label: [352, 22, "end"], nameAngles: [278, 342] },
        { x: 180, y: 232, label: [180, 388, "middle"], nameAngles: [132, 48] },
    ];
    const MY_COLOR = "#2563a8";
    const OTHER_COLOR = "#d9730d";
    const NEUTRAL = "#80868f";
    const CHOICE_TEXT = { G: "♥ Gillar", H: "– Helst inte", A: "✕ Aldrig" };
    const LIST_LIMIT = 40;
    const NUMBERS_FROM = 40;
    const PATTERNS = [
        (c) => el("path", { d: "M-2,12 L12,-2 M3,17 L17,3", stroke: c, "stroke-width": 2 }),
        (c) => el("circle", { cx: 7, cy: 7, r: 2.6, fill: c }),
        (c) => el("path", { d: "M0,7 H14", stroke: c, "stroke-width": 2 }),
        (c) => el("path", { d: "M7,0 V14", stroke: c, "stroke-width": 2 }),
        (c) => el("path", { d: "M0,9 Q3.5,3 7,9 T14,9", stroke: c, "stroke-width": 1.8, fill: "none" }),
        (c) => el("path", { d: "M0,0 L14,14 M14,0 L0,14", stroke: c, "stroke-width": 1.2 }),
        (c) => el("circle", { cx: 7, cy: 7, r: 4, fill: "none", stroke: c, "stroke-width": 1.6 }),
        (c) => el("rect", { x: 4, y: 4, width: 6, height: 6, fill: c }),
        (c) => el("path", { d: "M7,3 L11,11 H3 Z", fill: c }),
        (c) => el("path", { d: "M7,3 V11 M3,7 H11", stroke: c, "stroke-width": 1.8 }),
        (c) => el("path", { d: "M0,10 L7,4 L14,10", stroke: c, "stroke-width": 1.8, fill: "none" }),
    ];
    let patternCount = 0;

    // Titlar och namn läggs alltid in som textnoder, aldrig som HTML.
    function el(tag, attrs = {}, ...children) {
        const node = SVG_TAGS.includes(tag)
            ? document.createElementNS(SVG_NS, tag) : document.createElement(tag);
        for (const [key, value] of Object.entries(attrs)) {
            if (key.startsWith("on")) {
                node.addEventListener(key.slice(2), value);
            } else if (value !== false && value !== null && value !== undefined) {
                node.setAttribute(key, value === true ? "" : value);
            }
        }
        node.append(...children.filter((child) => child !== null && child !== undefined));
        return node;
    }

    // Punkter som ligger tydligt inne i exakt de ringar masken anger
    function regionPoints(mask, active, blocked) {
        const points = [];
        for (let y = 34; y <= SIZE.h - 40; y += 4) {
            for (let x = 16; x <= SIZE.w - 16; x += 4) {
                const fits = active.every((i) => {
                    const distance = Math.hypot(x - SLOTS[i].x, y - SLOTS[i].y);
                    return (mask >> i) & 1 ? distance < SIZE.r - 10 : distance > SIZE.r + 10;
                });
                const covered = blocked.some(
                    (b) => Math.abs(x - b.x) < b.width / 2 + 8 && Math.abs(y - b.y) < 18);
                if (fits && !covered) {
                    points.push({ x, y });
                }
            }
        }
        return points;
    }

    function spread(points, count) {
        if (!points.length) {
            return [];
        }
        const cx = points.reduce((sum, p) => sum + p.x, 0) / points.length;
        const cy = points.reduce((sum, p) => sum + p.y, 0) / points.length;
        const sorted = [...points].sort(
            (a, b) => Math.hypot(a.x - cx, a.y - cy) - Math.hypot(b.x - cx, b.y - cy));
        let chosen = [];
        for (const gap of [19, 16, 13, 11]) {
            chosen = [];
            for (const p of sorted) {
                if (chosen.every((q) => Math.hypot(p.x - q.x, p.y - q.y) >= gap)) {
                    chosen.push(p);
                }
                if (chosen.length === count) {
                    return chosen;
                }
            }
        }
        return chosen;
    }

    function dot(item, p) {
        const group = el("g", {}, el("title", {}, item.t));
        if (item.me && item.other) {
            group.append(
                el("path", { d: `M${p.x},${p.y - 7.5} a7.5,7.5 0 0 0 0,15 Z`, fill: MY_COLOR }),
                el("path", { d: `M${p.x},${p.y - 7.5} a7.5,7.5 0 0 1 0,15 Z`, fill: OTHER_COLOR }),
                el("circle", { cx: p.x, cy: p.y, r: 8, fill: "none", stroke: "#1f2328", "stroke-width": 1.5 }));
        } else {
            group.append(el("circle", {
                cx: p.x, cy: p.y, r: 7, fill: item.me ? MY_COLOR : OTHER_COLOR,
                stroke: "#fff", "stroke-width": 1.5,
            }));
        }
        return group;
    }

    function firstNames(data) {
        const mine = data.me.name.split(" ")[0];
        const theirs = data.other.name.split(" ")[0];
        return mine === theirs ? [data.me.name, data.other.name] : [mine, theirs];
    }

    function mount(root) {
        const data = JSON.parse(root.dataset.venn);
        const [myName, otherName] = firstNames(data);
        const state = {
            slots: [0, 1, 2].map((i) => data.start[i] || null),
            zoom: null,
            chooser: false,
            numbers: data.items.length > NUMBERS_FROM,
            detail: null,
        };

        const patternIndex = (genre) => data.genres.indexOf(genre) % PATTERNS.length;
        const pattern = (genre) => {
            const id = `o_reco_pattern_${patternCount++}`;
            return [id, el("pattern", { id, width: 14, height: 14, patternUnits: "userSpaceOnUse" },
                PATTERNS[patternIndex(genre)](NEUTRAL))];
        };
        const swatch = (genre) => {
            const [id, def] = pattern(genre);
            return el("svg", { width: 18, height: 18, viewBox: "0 0 18 18", class: "swatch", "aria-hidden": "true" },
                el("defs", {}, def), el("rect", { width: 18, height: 18, fill: `url(#${id})` }));
        };
        const button = (label, onclick, attrs = {}) => el("button",
            { type: "button", class: "btn btn-sm btn-outline-secondary me-1 mb-1", onclick, ...attrs },
            ...[label].flat());
        const redraw = () => root.replaceChildren(...(state.zoom ? zoomed() : overview()));
        const open = (genre) => {
            state.zoom = genre;
            state.detail = null;
            redraw();
        };

        function chooser() {
            const chosen = state.slots.filter(Boolean);
            const isFull = chosen.length === SLOTS.length;
            const buttons = data.genres.map((genre) => {
                const isOn = state.slots.includes(genre);
                return button([swatch(genre), genre], () => {
                    state.slots[state.slots.indexOf(isOn ? genre : null)] = isOn ? null : genre;
                    state.detail = null;
                    redraw();
                }, { "aria-pressed": String(isOn), disabled: !isOn && isFull,
                     class: `btn btn-sm me-1 mb-1 ${isOn ? "btn-secondary" : "btn-outline-secondary"}` });
            });
            return el("details", { class: "mb-2", open: state.chooser, ontoggle: (e) => {
                state.chooser = e.target.open;
            } },
                el("summary", {}, "Genrer: ", ...(chosen.length
                    ? chosen.map((g) => el("span", { class: "chosen" }, swatch(g), g))
                    : ["välj upp till tre"])),
                el("div", { class: "mt-2" }, ...buttons),
                el("p", { class: "small text-muted" }, isFull
                    ? "Tre ringar är valda. Ta bort en för att byta." : "Välj upp till tre genrer."));
        }

        // Fälten: mask (vilka ringar) -> titlar
        function fields() {
            const result = {};
            for (const item of data.items) {
                const mask = state.slots.reduce(
                    (m, genre, i) => (genre && item.g.includes(genre) ? m | (1 << i) : m), 0);
                if (mask) {
                    (result[mask] ||= []).push(item);
                }
            }
            return result;
        }

        function nameTags() {
            return state.slots.flatMap((genre, i) => !genre ? [] : [[data.me, myName, MY_COLOR],
                [data.other, otherName, OTHER_COLOR]].map(([person, name, color], n) => {
                const angle = SLOTS[i].nameAngles[n] * Math.PI / 180;
                const choice = person.choices[genre];
                const text = choice ? `${name} ${CHOICE_TEXT[choice][0]}` : name;
                const width = text.length * 7.2 + 12;
                const x = SLOTS[i].x + (SIZE.r + 6) * Math.cos(angle);
                return {
                    genre, text, width, color,
                    x: Math.min(Math.max(x, width / 2 + 3), SIZE.w - width / 2 - 3),
                    y: SLOTS[i].y + (SIZE.r + 6) * Math.sin(angle),
                };
            }));
        }

        function drawRegion(svg, items, points) {
            if (state.numbers) {
                const [p] = spread(points, 1);
                if (p) {
                    svg.append(
                        el("circle", { cx: p.x, cy: p.y, r: 14, fill: "#fff", stroke: "#d9d6ce" }),
                        el("text", { x: p.x, y: p.y + 5, "text-anchor": "middle", "font-size": 13,
                            "font-weight": 700 }, String(items.length)));
                }
                return;
            }
            // Mina till vänster, gemensamma i mitten, den andras till höger
            const rank = (item) => (item.me && item.other ? 1 : item.me ? 0 : 2);
            const ordered = [...items].sort((a, b) => rank(a) - rank(b));
            const places = spread(points, ordered.length).sort((a, b) => a.x - b.x || a.y - b.y);
            places.forEach((p, n) => svg.append(dot(ordered[n], p)));
            if (places.length && places.length < ordered.length) {
                const last = places[places.length - 1];
                svg.append(el("text", { x: last.x + 10, y: last.y + 4, "font-size": 11 },
                    `+${ordered.length - places.length}`));
            }
        }

        function diagram() {
            const active = [0, 1, 2].filter((i) => state.slots[i]);
            const defs = el("defs");
            const svg = el("svg", { class: "venn", viewBox: `0 0 ${SIZE.w} ${SIZE.h}`,
                role: "img", "aria-label": "Venndiagram över genrer" }, defs);
            for (const i of active) {
                const { x, y } = SLOTS[i];
                const [id, def] = pattern(state.slots[i]);
                defs.append(def);
                svg.append(
                    el("circle", { cx: x, cy: y, r: SIZE.r, fill: NEUTRAL, "fill-opacity": 0.09 }),
                    el("circle", { cx: x, cy: y, r: SIZE.r, fill: `url(#${id})`, opacity: 0.22 }),
                    el("circle", { cx: x, cy: y, r: SIZE.r, fill: "none", stroke: NEUTRAL, "stroke-width": 2.5 }));
            }
            const tags = nameTags();
            const content = fields();
            for (const [mask, items] of Object.entries(content)) {
                drawRegion(svg, items, regionPoints(Number(mask), active, tags));
            }
            for (const i of active) {
                const [x, y, anchor] = SLOTS[i].label;
                const genre = state.slots[i];
                svg.append(el("text", { x, y, "text-anchor": anchor, "font-size": 12, "font-weight": 700,
                    style: "cursor:pointer;text-decoration:underline",
                    onclick: (e) => { e.stopPropagation(); open(genre); } }, genre));
            }
            for (const tag of tags) {
                svg.append(el("g", { style: "cursor:pointer",
                    onclick: (e) => { e.stopPropagation(); open(tag.genre); } },
                    el("rect", { x: tag.x - tag.width / 2, y: tag.y - 10, width: tag.width, height: 20,
                        rx: 10, fill: "#fff", stroke: tag.color, "stroke-width": 2 }),
                    el("text", { x: tag.x, y: tag.y + 4.5, "text-anchor": "middle", "font-size": 12,
                        "font-weight": 700 }, tag.text)));
            }
            svg.addEventListener("click", (event) => pick(svg, event, active, content));
            return svg;
        }

        // Ett tryck i en ensam ring förstorar den, i ett överlapp visas titlarna
        function pick(svg, event, active, content) {
            const at = new DOMPoint(event.clientX, event.clientY)
                .matrixTransform(svg.getScreenCTM().inverse());
            const hit = active.filter((i) => Math.hypot(at.x - SLOTS[i].x, at.y - SLOTS[i].y) <= SIZE.r);
            if (hit.length === 1) {
                open(state.slots[hit[0]]);
            } else if (hit.length) {
                const mask = hit.reduce((m, i) => m | (1 << i), 0);
                state.detail = { genres: hit.map((i) => state.slots[i]), items: content[mask] || [] };
                redraw();
            }
        }

        function detailPanel() {
            if (!state.detail) {
                return null;
            }
            const { genres, items } = state.detail;
            const who = (item) => [item.me && myName, item.other && otherName].filter(Boolean).join(", ");
            return el("div", { class: "card card-body mb-2" },
                el("h6", {}, genres.join(" + ")),
                items.length ? el("ul", { class: "mb-2" }, ...items.slice(0, LIST_LIMIT).map(
                    (item) => el("li", {}, `${item.t} `, el("span", { class: "small text-muted" }, `– ${who(item)}`))))
                    : el("p", { class: "small text-muted" }, "Tomt."),
                items.length > LIST_LIMIT
                    ? el("p", { class: "small" }, `och ${items.length - LIST_LIMIT} till`) : null,
                el("div", {}, ...genres.map((g) => button(`Förstora ${g}`, () => open(g)))));
        }

        function overview() {
            const key = (color, label) => el("span", { class: "me-3" },
                el("span", { class: "swatch", style: `background:${color}` }), label);
            const both = `linear-gradient(90deg,${MY_COLOR} 50%,${OTHER_COLOR} 50%);border:2px solid #1f2328`;
            return [
                chooser(),
                diagram(),
                el("div", { class: "my-2" }, key(MY_COLOR, myName), key(OTHER_COLOR, otherName), key(both, "båda"),
                    button(state.numbers ? "Visa prickar" : "Visa antal", () => {
                        state.numbers = !state.numbers;
                        redraw();
                    })),
                detailPanel(),
                el("p", { class: "small text-muted" },
                    "Tryck på en ring eller ett namn för att förstora. I ett överlapp visas titlarna som hör till båda genrerna."),
            ].filter(Boolean);
        }

        function column(head, sub, color, items, genre) {
            const pills = items.slice(0, LIST_LIMIT).map((item) => {
                const extra = state.slots.filter((g) => g && g !== genre && item.g.includes(g));
                return el("div", { class: "pill", style: `border-color:${color}`, title: item.g.join(", ") },
                    item.t, extra.length ? el("div", {}, ...extra.map(swatch)) : null);
            });
            return el("div", { class: "col-likes" },
                el("div", { class: "fw-bold", style: `color:${color}` }, head),
                el("div", { class: "small text-muted" }, sub),
                ...pills,
                items.length > LIST_LIMIT ? el("div", { class: "small" }, `och ${items.length - LIST_LIMIT} till`) : null);
        }

        function zoomed() {
            const genre = state.zoom;
            const liked = data.items.filter((item) => item.g.includes(genre));
            const choice = (person) => CHOICE_TEXT[person.choices[genre]] || "inget val";
            return [
                el("div", { class: "d-flex align-items-center gap-2" },
                    button("← Tillbaka", () => open(null)), swatch(genre), el("strong", {}, genre)),
                el("div", { class: "big" }, el("div", { class: "cols" },
                    column(myName, choice(data.me), MY_COLOR, liked.filter((i) => i.me && !i.other), genre),
                    column("Båda", "möts här", "#1f2328", liked.filter((i) => i.me && i.other), genre),
                    column(otherName, data.other.shares ? choice(data.other) : "visas inte", OTHER_COLOR,
                        liked.filter((i) => i.other && !i.me), genre))),
                el("p", { class: "small text-muted mt-2" },
                    "Små mönster under en titel visar att den även hör till en annan vald genre."),
            ];
        }

        redraw();
    }

    function mountAll() {
        document.querySelectorAll(".o_reco_venn[data-venn]").forEach(mount);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", mountAll);
    } else {
        mountAll();
    }
})();
