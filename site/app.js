// Classement : lit les résultats, trie, et trace ce que chaque panne a provoqué.
// Tout texte venant d'un résultat passe par textContent, jamais par du HTML.

// Clé publique, faite pour être lue par le navigateur : elle ne permet que de lire le classement.
const COMMUNITY = "https://itbuwyxwzwtvcppoklqu.supabase.co/rest/v1/results?select=result,source&order=submitted_at.desc&limit=500";
const COMMUNITY_KEY = "sb_publishable_QyRONT-ajX6DAj11TV4QBQ_55rv2ABv";

const SHORT = {
  "reseau-muet-2s": "Réseau muet 2\u00a0s",
  "reseau-muet-30s": "Réseau muet 30\u00a0s",
  "connexions-coupees": "Connexions coupées",
  "worker-tue": "Worker tué",
  "queue-tuee": "Queue tuée",
};
const GUARANTEE = {
  "at-least-once": "au moins une fois",
  "at-most-once": "au plus une fois",
  "exactly-once": "exactement une fois",
};
const SORTS = {
  resistance: (a, b) =>
    b.kept - a.kept || totalLost(a) - totalLost(b) || ratio(b) - ratio(a),
  debit: (a, b) => ratio(b) - ratio(a),
  latence: (a, b) => latencyRatio(a) - latencyRatio(b),
};

const number = (value, digits = 0) =>
  value.toLocaleString("fr-CA", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const plural = (count, one, many) => `${number(count)} ${count < 2 ? one : many}`;
const faults = (entry) => Object.entries(entry.scenarios).filter(([, s]) => s.kind === "fault");
const totalLost = (entry) => faults(entry).reduce((sum, [, s]) => sum + s.lost, 0);
const ratio = ({ scenarios: { debit } }) => debit.throughput / debit.reference.throughput;
const latencyRatio = ({ scenarios: { latence } }) => latence.p50_ms / latence.reference.p50_ms;

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children.filter((child) => child != null));
  return node;
}

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

/** Repère de crash-test : intact si la promesse est tenue, barré sinon. */
function marker(kept) {
  const ring = { cx: 16, cy: 16, r: 14, fill: "none", stroke: "currentColor", "stroke-width": 2.5 };
  const shape = kept
    ? svg("path", { d: "M16 2a14 14 0 0 1 14 14H16zM16 30A14 14 0 0 1 2 16h14z", fill: "currentColor" })
    : svg("path", { d: "M10 10l12 12M22 10L10 22", stroke: "currentColor", "stroke-width": 3.5, "stroke-linecap": "round" });
  return svg("svg", { viewBox: "0 0 32 32", "aria-hidden": "true" }, svg("circle", ring), shape);
}

/** Cumul des tâches envoyées et traitées. L'écart qui reste à la fin, ce sont les pertes. */
function trace(scenario) {
  const { timeline, step_s: step, fault_start_s: start, fault_end_s: end } = scenario.worst;
  const done = [0];
  for (const count of timeline) done.push(done.at(-1) + count);
  const sentAt = (time) => Math.min(scenario.jobs, time * scenario.rate);
  const span = (done.length - 1) * step;

  // Le dessin suit la largeur de l'écran pour que le texte garde une taille lisible.
  const narrow = window.innerWidth < 700;
  const W = narrow ? 350 : 540, H = narrow ? 200 : 230, left = 40, right = 6, top = 26, bottom = 26;
  const x = (time) => left + (time / span) * (W - left - right);
  const y = (count) => H - bottom - (count / scenario.jobs) * (H - top - bottom);

  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trace", role: "img" });
  const label = (text, attributes) => {
    const node = svg("text", attributes);
    node.textContent = text;
    return node;
  };

  const width = Math.max(x(end) - x(start), 3);
  chart.append(
    svg("rect", { x: x(start), y: top, width, height: H - top - bottom, class: "window" }),
    label(scenario.fault === "worker_kill" ? "worker tué" : "panne", {
      x: x(start), y: top - 9,
    }),
    svg("line", { x1: left, x2: W - right, y1: y(0), y2: y(0), class: "axis" }),
    label("0", { x: left - 8, y: y(0) + 4, "text-anchor": "end" }),
    label(number(scenario.jobs), { x: left - 8, y: y(scenario.jobs) + 4, "text-anchor": "end" }),
    label("0 s", { x: left, y: H - 6 }),
    label(`${number(span)} s`, { x: W - right, y: H - 6, "text-anchor": "end" }),
    svg("path", {
      class: "sent",
      d: `M${x(0)} ${y(0)}L${x(scenario.jobs / scenario.rate)} ${y(scenario.jobs)}L${x(span)} ${y(scenario.jobs)}`,
    }),
    svg("path", {
      class: "done",
      d: "M" + done.map((count, index) => `${x(index * step).toFixed(1)} ${y(count).toFixed(1)}`).join("L"),
    }),
  );
  if (scenario.lost) {
    chart.append(
      svg("line", { x1: W - right, x2: W - right, y1: y(done.at(-1)), y2: y(scenario.jobs), class: "gap" }),
      label(plural(scenario.lost, "tâche perdue", "tâches perdues"), {
        x: W - right, y: top - 9, "text-anchor": "end", class: "gap-label",
      }),
    );
  }

  const cursor = svg("line", { y1: top, y2: H - bottom, class: "cursor" });
  chart.append(cursor);
  chart.setAttribute("aria-label",
    `${scenario.title} : ${number(scenario.jobs)} tâches envoyées, ${number(done.at(-1))} traitées à la fin.`);

  const hint = "Trait plein : tâches traitées. Pointillé : tâches envoyées.";
  const readout = el("p", { className: "readout", textContent: hint });
  chart.addEventListener("pointermove", (event) => {
    const box = chart.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * W;
    const index = Math.max(0, Math.min(done.length - 1, Math.round(((position - left) / (W - left - right)) * span / step)));
    const time = index * step;
    cursor.setAttribute("x1", x(time));
    cursor.setAttribute("x2", x(time));
    chart.classList.add("active");
    readout.textContent = `À ${number(time, 1)} s : ${number(sentAt(time))} envoyées, ${number(done[index])} traitées`;
  });
  chart.addEventListener("pointerleave", () => {
    chart.classList.remove("active");
    readout.textContent = hint;
  });
  return [chart, readout];
}

function verdict(scenario) {
  const facts = [
    scenario.lost ? null : "aucune perte",
    scenario.duplicates ? plural(scenario.duplicates, "doublon", "doublons") : "aucun doublon",
    `retard rattrapé en ${number(scenario.recovery_s, 1)} s`,
    scenario.restarts ? plural(scenario.restarts, "plantage", "plantages") : null,
  ].filter(Boolean);
  const lost = scenario.lost
    ? el("strong", { className: "failed", textContent: `${plural(scenario.lost, "tâche perdue", "tâches perdues")} sur ${number(scenario.sent)}, ` })
    : null;
  const text = facts.join(", ") + ".";
  return el("p", { className: "verdict" }, lost, lost ? text : text[0].toUpperCase() + text.slice(1));
}

function figure(title, value, unit) {
  return el("div", {},
    el("dt", { textContent: title }),
    el("dd", {}, value, el("small", { textContent: unit })));
}

function row(entry, rank) {
  const { queue, scenarios: { debit, latence } } = entry;
  const tests = faults(entry);
  const reference = entry.reference.split(" ")[0];

  const heading = el("h3", { className: "name" },
    el("a", { href: queue.url, rel: "nofollow noopener", textContent: queue.name }));
  const meta = el("p", { className: "meta" },
    `Version ${queue.version}, ${queue.profile}`,
    entry.source
      ? el("a", { className: "badge", href: entry.source.run_url, rel: "nofollow noopener", textContent: "Communauté" })
      : el("span", { className: "badge", textContent: "Vérifié" }));

  const marks = el("ul", { className: "marks", ariaLabel: `${entry.kept} pannes surmontées sur ${entry.faults}` },
    ...tests.map(([id, scenario]) =>
      el("li", { className: scenario.kept ? "" : "lost" },
        marker(scenario.kept),
        SHORT[id] ?? scenario.title,
        scenario.kept ? null : el("br"),
        scenario.kept ? null : (scenario.lost ? plural(scenario.lost, "perdue", "perdues") : "promesse rompue"))));

  const figures = el("dl", { className: "figures" },
    figure(`Débit face à ${reference}`, `${number(ratio(entry), 1)}×`,
      `de ${number(debit.spread.throughput[0])} à ${number(debit.spread.throughput[1])} tâches/s`),
    figure("Latence médiane", `${number(latence.p50_ms, 1)} ms`, `99 % sous ${number(latence.p99_ms, 1)} ms`));

  const panels = el("div", { className: "faults" });
  const details = el("details", {}, el("summary", { textContent: "Voir les pannes en détail" }), panels);
  details.addEventListener("toggle", () => {
    if (panels.childElementCount) return;
    for (const [, scenario] of tests) {
      panels.append(el("article", { className: "fault" },
        el("h3", { textContent: scenario.title }),
        el("p", { className: "notes", textContent: scenario.description.replace(/ ([?!:])/g, "\u00a0$1") }),
        verdict(scenario),
        ...trace(scenario)));
    }
    const about = [`Garantie annoncée : ${GUARANTEE[queue.guarantee] ?? queue.guarantee}.`, queue.notes].filter(Boolean).join(" ");
    panels.append(el("p", { className: "notes", textContent: about }));
  });

  return el("li", { className: "entry" },
    el("div", { className: "rank", textContent: rank }),
    el("div", { className: "title" }, heading, meta), marks, figures, details);
}

function draw(entries, key) {
  const sorted = [...entries].sort(SORTS[key]);
  document.getElementById("board").replaceChildren(...sorted.map((entry, index) => row(entry, index + 1)));
}

/** Un résultat incomplet est écarté au lieu de faire planter toute la page. */
function readable(entry) {
  try {
    row(entry, 0);
    return Number.isFinite(ratio(entry)) && Number.isFinite(latencyRatio(entry));
  } catch {
    return false;
  }
}

/** Le bandeau montre la panne la plus coûteuse du classement, pas un exemple inventé. */
function feature(entries) {
  const worst = entries
    .flatMap((entry) => faults(entry).map(([, scenario]) => ({ entry, scenario })))
    .sort((a, b) => b.scenario.lost - a.scenario.lost)[0];
  if (!worst?.scenario.lost) return;
  const { entry: { queue }, scenario } = worst;
  const holder = document.getElementById("featured");
  const [chart, readout] = trace(scenario);
  holder.replaceChildren(chart, readout, el("figcaption", {
    textContent: `${queue.name} ${queue.version}, ${queue.profile}, test « ${scenario.title.toLowerCase()} » : `
      + `${plural(scenario.lost, "tâche acceptée n'est jamais revenue", "tâches acceptées ne sont jamais revenues")}.`,
  }));
  holder.hidden = false;
}

async function fetchList(url, headers = {}) {
  const response = await fetch(url, { headers });
  if (!response.ok) throw new Error(`${url} a répondu ${response.status}`);
  return response.json();
}

async function start() {
  const status = document.getElementById("status");
  let entries;
  try {
    entries = await fetchList("data/results.json");
  } catch {
    status.textContent = "Les résultats n'ont pas pu être chargés. Recharge la page pour réessayer.";
    return;
  }
  // Les résultats de la communauté s'ajoutent s'ils sont disponibles ; leur absence ne casse rien.
  const community = await fetchList(COMMUNITY, { apikey: COMMUNITY_KEY }).catch(() => []);
  entries.push(...community.map(({ result, source }) => ({ ...result, source })).filter(readable));
  status.textContent = entries.length ? "" : "Aucun résultat pour l'instant. Ajoute la première queue !";
  if (!entries.length) return;

  feature(entries);
  const { machine, measured_at: date } = entries[0];
  document.getElementById("machine").textContent =
    `Les résultats vérifiés viennent d'une machine à ${machine.cores} cœurs (${machine.cpu}), le `
    + `${new Date(date).toLocaleDateString("fr-CA", { dateStyle: "long" })}. Compare les ratios plutôt que les chiffres absolus : `
    + "la queue de référence est toujours mesurée sur la même machine, juste après.";

  const update = () => draw(entries, document.querySelector("input[name=sort]:checked").value);
  document.querySelectorAll("input[name=sort]").forEach((input) => input.addEventListener("change", update));
  update();
}

start();
