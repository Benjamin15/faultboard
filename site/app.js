// Classement : lit les résultats, trie, et trace ce que chaque panne a provoqué.
//
// Rien ici ne dépend de ce qui est testé. Chaque résultat décrit lui-même sa catégorie, ses
// chiffres et ses compteurs. Tout texte passe par textContent, jamais par du HTML.

// Clé publique, faite pour être lue par le navigateur : elle ne permet que de lire le classement.
const COMMUNITY = "https://itbuwyxwzwtvcppoklqu.supabase.co/rest/v1/results?select=result,source&order=submitted_at.desc&limit=500";
const COMMUNITY_KEY = "sb_publishable_QyRONT-ajX6DAj11TV4QBQ_55rv2ABv";

const number = (value, digits = 0) =>
  value.toLocaleString("fr-CA", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const plural = (count, { one, many }) => `${number(count)} ${count < 2 ? one : many}`;
const withUnit = (value, metric) => `${number(value, metric.digits)} ${metric.unit}`;
const tidy = (text) => text.replace(/ ([?!:])/g, "\u00a0$1");
const faults = (entry) => entry.scenarios.filter((scenario) => scenario.kind === "fault");
const losses = (scenario) => scenario.counts.filter((count) => count.bad).reduce((sum, count) => sum + count.value, 0);

function find(entry, headline) {
  const scenario = entry.scenarios.find(({ id }) => id === headline.scenario);
  const metric = scenario?.metrics.find(({ id }) => id === headline.metric);
  return metric && { ...metric, runs: scenario.runs };
}
const score = (metric) => (metric.ranked_by === "ratio" ? metric.value / metric.reference : metric.value);

/** Les façons de classer une catégorie : la résistance, puis ses propres critères. */
function sortsOf(entries) {
  const lost = (entry) => faults(entry).reduce((sum, scenario) => sum + losses(scenario), 0);
  const { headlines } = entries[0].category;
  const byHeadline = headlines.map((headline) => ({
    label: headline.label,
    compare: (a, b) => {
      const [x, y] = [find(a, headline), find(b, headline)];
      return (x.better === "higher" ? -1 : 1) * (score(x) - score(y));
    },
  }));
  const resistance = {
    label: "Résistance",
    compare: (a, b) => b.kept - a.kept || lost(a) - lost(b) || (byHeadline[0]?.compare(a, b) ?? 0),
  };
  return entries.some((entry) => entry.faults) ? [resistance, ...byHeadline] : byHeadline;
}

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

/** Cumul du travail envoyé et abouti. L'écart qui reste à la fin, ce sont les pertes. */
function trace(scenario, unit) {
  const { done: bins, step_s: step, fault_start_s: start, fault_end_s: end, total, rate } = scenario.timeline;
  const done = [0];
  for (const count of bins) done.push(done.at(-1) + count);
  const sentAt = (time) => Math.min(total, time * rate);
  const span = (done.length - 1) * step;

  // Le dessin suit la largeur de l'écran pour que le texte garde une taille lisible.
  const narrow = window.innerWidth < 700;
  const W = narrow ? 350 : 540, H = narrow ? 200 : 230, left = 40, right = 6, top = 26, bottom = 26;
  const x = (time) => left + (time / span) * (W - left - right);
  const y = (count) => H - bottom - (count / total) * (H - top - bottom);

  const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trace", role: "img" });
  const label = (text, attributes) => {
    const node = svg("text", attributes);
    node.textContent = text;
    return node;
  };

  chart.append(
    svg("rect", { x: x(start), y: top, width: Math.max(x(end) - x(start), 3), height: H - top - bottom, class: "window" }),
    label("panne", { x: x(start), y: top - 9 }),
    svg("line", { x1: left, x2: W - right, y1: y(0), y2: y(0), class: "axis" }),
    label("0", { x: left - 8, y: y(0) + 4, "text-anchor": "end" }),
    label(number(total), { x: left - 8, y: y(total) + 4, "text-anchor": "end" }),
    label("0 s", { x: left, y: H - 6 }),
    label(`${number(span)} s`, { x: W - right, y: H - 6, "text-anchor": "end" }),
    svg("path", { class: "sent", d: `M${x(0)} ${y(0)}L${x(total / rate)} ${y(total)}L${x(span)} ${y(total)}` }),
    svg("path", {
      class: "done",
      d: "M" + done.map((count, index) => `${x(index * step).toFixed(1)} ${y(count).toFixed(1)}`).join("L"),
    }),
  );
  const worst = scenario.counts.find((count) => count.bad && count.value);
  if (worst) {
    chart.append(
      svg("line", { x1: W - right, x2: W - right, y1: y(done.at(-1)), y2: y(total), class: "gap" }),
      label(plural(worst.value, worst), { x: W - right, y: top - 9, "text-anchor": "end", class: "gap-label" }),
    );
  }

  const cursor = svg("line", { y1: top, y2: H - bottom, class: "cursor" });
  chart.append(cursor);
  chart.setAttribute("aria-label",
    `${scenario.title} : ${plural(total, unit)} au départ, ${number(done.at(-1))} à l'arrivée.`);

  const hint = "Pointillé : envoyé. Trait plein : abouti.";
  const readout = el("p", { className: "readout", textContent: hint });
  chart.addEventListener("pointermove", (event) => {
    const box = chart.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * W;
    const index = Math.max(0, Math.min(done.length - 1, Math.round(((position - left) / (W - left - right)) * span / step)));
    const time = index * step;
    cursor.setAttribute("x1", x(time));
    cursor.setAttribute("x2", x(time));
    chart.classList.add("active");
    readout.textContent = `À ${number(time, 1)} s, en ${unit.many} : ${number(sentAt(time))} au départ, ${number(done[index])} à l'arrivée`;
  });
  chart.addEventListener("pointerleave", () => {
    chart.classList.remove("active");
    readout.textContent = hint;
  });
  return [chart, readout];
}

function verdict(scenario) {
  const line = el("p", { className: "verdict" });
  if (!scenario.kept) line.append(el("strong", { className: "failed", textContent: "Promesse rompue. " }));
  const found = scenario.counts.filter((count) => count.value).map((count) => plural(count.value, count));
  if (scenario.restarts) found.push(plural(scenario.restarts, { one: "plantage", many: "plantages" }));
  const facts = [found.join(", ") || "aucune anomalie", `retard rattrapé en ${number(scenario.recovery_s, 1)} s`].join(", ");
  line.append(`${facts[0].toUpperCase()}${facts.slice(1)}.`);
  return line;
}

function figure(entry, headline) {
  const metric = find(entry, headline);
  const relative = metric.ranked_by === "ratio";
  const low = number(metric.low, metric.digits);
  const range = metric.runs > 1 && low !== number(metric.high, metric.digits)
    ? `de ${low} à ${withUnit(metric.high, metric)}`
    : "";
  return el("div", {},
    el("dt", { textContent: relative ? `${headline.label} face à ${entry.reference}` : headline.label }),
    el("dd", {}, relative ? `${number(score(metric), 1)}×` : withUnit(metric.value, metric),
      el("small", { textContent: relative && !range ? withUnit(metric.value, metric) : range })));
}

function row(entry, rank) {
  const { tech, category } = entry;
  const tests = faults(entry);

  const meta = el("p", { className: "meta" },
    [`Version ${tech.version}`, tech.profile].filter(Boolean).join(", "),
    entry.source
      ? el("a", { className: "badge", href: entry.source.run_url, rel: "nofollow noopener", textContent: "Communauté" })
      : el("span", { className: "badge", textContent: "Vérifié" }));
  const title = el("div", { className: "title" },
    el("h3", { className: "name" }, el("a", { href: tech.url, rel: "nofollow noopener", textContent: tech.name })), meta);

  const marks = tests.length ? el("ul", { className: "marks", ariaLabel: `${entry.kept} pannes surmontées sur ${entry.faults}` },
    ...tests.map((scenario) => {
      const lost = losses(scenario);
      return el("li", { className: scenario.kept ? "" : "lost" },
        marker(scenario.kept),
        scenario.short.replace(/ (?=\S{1,2}$)/, "\u00a0"),
        scenario.kept ? null : el("br"),
        scenario.kept ? null : (lost ? `${number(lost)} ${lost < 2 ? "perte" : "pertes"}` : "promesse rompue"));
    })) : null;

  const figures = el("dl", { className: "figures" }, ...category.headlines.map((headline) => figure(entry, headline)));

  const panels = el("div", { className: "faults" });
  const details = el("details", {}, el("summary", { textContent: tests.length ? "Voir les pannes en détail" : "En savoir plus" }), panels);
  details.addEventListener("toggle", () => {
    if (panels.childElementCount) return;
    for (const scenario of tests) {
      panels.append(el("article", { className: "fault" },
        el("h3", { textContent: scenario.title }),
        el("p", { className: "notes", textContent: tidy(scenario.description) }),
        verdict(scenario),
        ...trace(scenario, category.unit)));
    }
    panels.append(el("p", { className: "notes", textContent: `Garantie annoncée : ${tech.guarantee}. ${tech.notes}`.trim() }));
  });

  return el("li", { className: "entry" }, el("div", { className: "rank", textContent: rank }), title, marks, figures, details);
}

/** Un résultat incomplet est écarté au lieu de faire planter toute la page. */
function readable(entry) {
  try {
    row(entry, 0);
    faults(entry).forEach((scenario) => trace(scenario, entry.category.unit));
    return entry.category.headlines.every((headline) => Number.isFinite(score(find(entry, headline))));
  } catch {
    return false;
  }
}

/** Le bandeau montre la panne la plus coûteuse de la catégorie, pas un exemple inventé. */
function feature(entries) {
  const worst = entries
    .flatMap((entry) => faults(entry).map((scenario) => ({ entry, scenario })))
    .sort((a, b) => losses(b.scenario) - losses(a.scenario))[0];
  const holder = document.getElementById("featured");
  holder.hidden = !worst || !losses(worst.scenario);
  if (holder.hidden) return;
  const { entry: { tech, category }, scenario } = worst;
  const count = scenario.counts.find((item) => item.bad && item.value);
  const caption = [`${tech.name} ${tech.version}`, tech.profile, `test « ${scenario.title.toLowerCase()} »`].filter(Boolean).join(", ");
  holder.replaceChildren(...trace(scenario, category.unit),
    el("figcaption", { textContent: `${caption} : ${plural(count.value, count)} sur ${number(scenario.timeline.total)}.` }));
}

function choices(holder, name, options, onPick) {
  holder.replaceChildren(...options.map((label, index) => {
    const input = el("input", { type: "radio", name, checked: index === 0 });
    input.addEventListener("change", () => onPick(index));
    return el("label", {}, input, el("span", { textContent: label }));
  }));
}

function show(entries) {
  const board = document.getElementById("board");
  const sorts = sortsOf(entries);
  const draw = (index) => {
    const sorted = [...entries].sort(sorts[index].compare);
    board.replaceChildren(...sorted.map((entry, position) => row(entry, position + 1)));
  };
  choices(document.getElementById("sorts"), "sort", sorts.map((sort) => sort.label), draw);
  document.getElementById("tagline").textContent = entries[0].category.tagline;
  feature(entries);
  draw(0);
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
  entries.push(...community.map(({ result, source }) => ({ ...result, source })));
  entries = entries.filter(readable);
  status.textContent = entries.length ? "" : "Aucun résultat pour l'instant. Ajoute la première techno !";
  if (!entries.length) return;

  const groups = Map.groupBy(entries, (entry) => entry.category.id);
  const lists = [...groups.values()].sort((a, b) => a[0].category.name.localeCompare(b[0].category.name));
  const wanted = Math.max(0, lists.findIndex((list) => list[0].category.id === location.hash.slice(1)));
  lists.unshift(...lists.splice(wanted, 1));
  if (lists.length > 1) {
    document.getElementById("categories").hidden = false;
    choices(document.getElementById("category-list"), "category", lists.map((list) => list[0].category.name), (index) => {
      history.replaceState(null, "", `#${lists[index][0].category.id}`);
      show(lists[index]);
    });
  }
  document.getElementById("board-title").textContent = lists.length > 1 ? "Classement" : lists[0][0].category.name;
  show(lists[0]);

  const verified = entries.filter((entry) => !entry.source);
  if (verified.length) {
    const machines = new Set(verified.map(({ machine }) => `${machine.cpu}, ${machine.cores} cœurs`));
    const latest = new Date(Math.max(...verified.map((entry) => Date.parse(entry.measured_at))));
    document.getElementById("machine").textContent =
      `Résultats vérifiés du ${latest.toLocaleDateString("fr-CA", { dateStyle: "long" })}. `
      + `${machines.size > 1 ? "Machines" : "Machine"} : ${[...machines].join(" ; ")}.`;
  }
}

start();
