// Classement : lit les résultats, trie, et trace ce que chaque panne a provoqué.
//
// Rien ici ne dépend de ce qui est testé. Chaque résultat décrit lui-même sa catégorie, ses
// chiffres et ses compteurs. Tout texte passe par textContent, jamais par du HTML.

// Clé publique, faite pour être lue par le navigateur : elle ne permet que de lire le classement.
const COMMUNITY = "https://itbuwyxwzwtvcppoklqu.supabase.co/rest/v1/results?select=result,source&order=submitted_at.desc&limit=500";
const COMMUNITY_KEY = "sb_publishable_QyRONT-ajX6DAj11TV4QBQ_55rv2ABv";

const language = document.documentElement.lang;
const locale = { en: "en-CA", fr: "fr-CA" }[language];
const ui = {
  en: {
    resistance: "Resilience",
    fault: "fault",
    trace: (title, total, done) => `${title}: ${total} sent, ${done} came through.`,
    hint: "Dashed: sent. Solid: came through.",
    readout: (time, unit, sent, done) => `At ${time} s, in ${unit}: ${sent} sent, ${done} came through`,
    broken: "Promise broken. ",
    crash: { one: "crash", many: "crashes" },
    clean: "no anomaly",
    recovery: (seconds) => `caught up in ${seconds} s`,
    range: (low, high) => `${low} to ${high}`,
    ratio: (reference) => `Speed is a ratio against ${reference}, measured on the same machine.`,
    order: (titles) => `Tests, in order: ${titles}.`,
    version: "Version",
    community: "Community",
    verified: "Verified",
    survived: (kept, total) => `Passed ${kept} of ${total} tests`,
    brokenShort: "promise broken",
    untested: "not tested",
    details: "See the details",
    times: "Every operation",
    more: "Learn more",
    guarantee: (guarantee, notes) => `Announced guarantee: ${guarantee}. ${notes}`,
    test: (title) => `“${title}” test`,
    featured: (caption, lost, total) => (total ? `${caption}: ${lost} out of ${total}.` : `${caption}: ${lost}.`),
    failed: "The results could not be loaded. Reload the page to try again.",
    empty: "No result yet. Add the first technology!",
    board: "Leaderboard",
    cores: "cores",
    machines: (date, list) => `Verified results from ${date}. ${list.length > 1 ? "Machines" : "Machine"}: ${list.join("; ")}.`,
  },
  fr: {
    resistance: "Résistance",
    fault: "panne",
    trace: (title, total, done) => `${title} : ${total} au départ, ${done} à l'arrivée.`,
    hint: "Pointillé : envoyé. Trait plein : abouti.",
    readout: (time, unit, sent, done) => `À ${time} s, en ${unit} : ${sent} au départ, ${done} à l'arrivée`,
    broken: "Promesse rompue. ",
    crash: { one: "plantage", many: "plantages" },
    clean: "aucune anomalie",
    recovery: (seconds) => `retard rattrapé en ${seconds} s`,
    range: (low, high) => `de ${low} à ${high}`,
    ratio: (reference) => `La vitesse est un ratio face à ${reference}, mesuré sur la même machine.`,
    order: (titles) => `Les tests, dans l'ordre : ${titles}.`,
    version: "Version",
    community: "Communauté",
    verified: "Vérifié",
    survived: (kept, total) => `${kept} épreuves réussies sur ${total}`,
    brokenShort: "promesse rompue",
    untested: "pas testé",
    details: "Voir les détails",
    times: "Chaque opération",
    more: "En savoir plus",
    guarantee: (guarantee, notes) => `Garantie annoncée : ${guarantee}. ${notes}`,
    test: (title) => `test « ${uncapitalize(title)} »`,
    featured: (caption, lost, total) => (total ? `${caption} : ${lost} sur ${total}.` : `${caption} : ${lost}.`),
    failed: "Les résultats n'ont pas pu être chargés. Recharge la page pour réessayer.",
    empty: "Aucun résultat pour l'instant. Ajoute la première techno !",
    board: "Classement",
    cores: "cœurs",
    machines: (date, list) => `Résultats vérifiés du ${date}. ${list.length > 1 ? "Machines" : "Machine"} : ${list.join(" ; ")}.`,
  },
}[language];

/** Un texte est une chaîne, ou une table avec une entrée par langue. */
const pick = (text) => (typeof text === "string" ? text : text[language] ?? Object.values(text)[0] ?? "");
const number = (value, digits = 0) =>
  value.toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
const singular = (count) => (language === "fr" ? count < 2 : count === 1);
const plural = (count, { one, many }) => `${number(count)} ${pick(singular(count) ? one : many)}`;
const withUnit = (value, metric) => `${number(value, metric.digits)} ${pick(metric.unit)}`;
const tidy = (text) => text.replace(/ ([?!:])/g, "\u00a0$1");
// Les pannes et les épreuves : tout ce qui vérifie une promesse, par opposition aux mesures.
const faults = (entry) => entry.scenarios.filter((scenario) => scenario.kind !== "measure");
const losses = (scenario) => scenario.counts.filter((count) => count.bad).reduce((sum, count) => sum + count.value, 0);

function find(entry, headline) {
  const scenario = entry.scenarios.find(({ id }) => id === headline.scenario);
  const metric = scenario?.metrics?.find(({ id }) => id === headline.metric);
  return metric && { ...metric, runs: scenario.runs };
}
/** Seulement la première lettre : « 1 Go » ne doit pas devenir « 1 go ». */
const uncapitalize = (title) => title.charAt(0).toLowerCase() + title.slice(1);
const score = (metric) => (metric.ranked_by === "ratio" ? metric.value / metric.reference : metric.value);
/** Deux décimales sous 1 : « 0,0× » ne dirait rien. */
const ratio = (metric, digits = score(metric) < 1 ? 2 : 1) => `${number(score(metric), digits)}×`;

/** Les façons de classer une catégorie : la résistance, puis ses propres critères. */
function sortsOf(entries) {
  const lost = (entry) => faults(entry).reduce((sum, scenario) => sum + losses(scenario), 0);
  const { headlines } = entries[0].category;
  const byHeadline = headlines.map((headline) => ({
    label: pick(headline.label),
    compare: (a, b) => {
      const [x, y] = [find(a, headline), find(b, headline)];
      return (x.better === "higher" ? -1 : 1) * (score(x) - score(y));
    },
  }));
  const resistance = {
    label: ui.resistance,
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

/** Repère de crash-test : intact si la promesse est tenue, barré sinon, vide si le test n'a pas eu lieu. */
function marker(kept) {
  const ring = { cx: 16, cy: 16, r: 14, fill: "none", stroke: "currentColor", "stroke-width": 2.5 };
  if (kept === null) {
    return svg("svg", { viewBox: "0 0 32 32", "aria-hidden": "true" }, svg("circle", { ...ring, "stroke-dasharray": "4 4" }));
  }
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
    label(ui.fault, { x: x(start), y: top - 9 }),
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
    ui.trace(pick(scenario.title), plural(total, unit), number(done.at(-1))));

  const readout = el("p", { className: "readout", textContent: ui.hint });
  chart.addEventListener("pointermove", (event) => {
    const box = chart.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * W;
    const index = Math.max(0, Math.min(done.length - 1, Math.round(((position - left) / (W - left - right)) * span / step)));
    const time = index * step;
    cursor.setAttribute("x1", x(time));
    cursor.setAttribute("x2", x(time));
    chart.classList.add("active");
    readout.textContent = ui.readout(number(time, 1), pick(unit.many), number(sentAt(time)), number(done[index]));
  });
  chart.addEventListener("pointerleave", () => {
    chart.classList.remove("active");
    readout.textContent = ui.hint;
  });
  return [chart, readout];
}

function verdict(scenario) {
  const line = el("p", { className: "verdict" });
  if (!scenario.kept) line.append(el("strong", { className: "failed", textContent: ui.broken }));
  const found = scenario.counts.filter((count) => count.value).map((count) => plural(count.value, count));
  if (scenario.restarts) found.push(plural(scenario.restarts, ui.crash));
  const facts = [found.join(", ") || ui.clean];
  if (scenario.recovery_s !== undefined) facts.push(ui.recovery(number(scenario.recovery_s, 1)));
  const sentence = facts.join(", ");
  line.append(`${sentence[0].toUpperCase()}${sentence.slice(1)}.`);
  return line;
}

function figure(entry, headline) {
  const metric = find(entry, headline);
  const relative = metric.ranked_by === "ratio";
  const low = number(metric.low, metric.digits);
  const range = metric.runs > 1 && low !== number(metric.high, metric.digits)
    ? ui.range(low, withUnit(metric.high, metric))
    : "";
  return el("div", {},
    el("dt", { textContent: pick(headline.label) }),
    el("dd", {}, relative ? ratio(metric) : withUnit(metric.value, metric),
      el("small", { textContent: relative && !range ? withUnit(metric.value, metric) : range })));
}

/** Les chiffres mesurés dans plusieurs scénarios, par exemple une opération à plusieurs tailles. */
function breakdown(entry) {
  const measures = entry.scenarios.filter((scenario) => scenario.kind === "measure");
  const rows = new Map();
  for (const { metrics } of measures) {
    for (const metric of metrics) rows.set(metric.id, [...(rows.get(metric.id) ?? []), metric]);
  }
  const shared = [...rows.values()].filter((metrics) => measures.length > 1 && metrics.length === measures.length);
  if (!shared.length) return null;
  const cell = (metric) => el("td", {}, withUnit(metric.value, metric),
    metric.ranked_by === "ratio" ? el("small", { textContent: ratio(metric, 2) }) : null);
  return el("div", { className: "breakdown" },
    el("h3", { textContent: ui.times }),
    el("table", {},
      el("thead", {}, el("tr", {}, el("th"), ...measures.map(({ title }) => el("th", { scope: "col", textContent: pick(title) })))),
      el("tbody", {}, ...shared.map((metrics) => el("tr", {},
        el("th", { scope: "row", textContent: pick(metrics[0].label) }), ...metrics.map(cell))))));
}

/** `expected` : toutes les pannes de la catégorie. Celle qui manque se voit, au lieu de passer inaperçue. */
function row(entry, rank, expected = faults(entry)) {
  const { tech, category } = entry;
  const tests = faults(entry);

  const meta = el("p", { className: "meta" },
    [`${ui.version} ${tech.version}`, pick(tech.profile)].filter(Boolean).join(", "),
    entry.source
      ? el("a", { className: "badge", href: entry.source.run_url, rel: "nofollow noopener", textContent: ui.community })
      : el("span", { className: "badge", textContent: ui.verified }));
  const title = el("div", { className: "title" },
    el("h3", { className: "name" }, el("a", { href: tech.url, rel: "nofollow noopener", textContent: tech.name })), meta);

  const marks = tests.length ? el("ul", { className: "marks", ariaLabel: ui.survived(entry.kept, expected.length) },
    ...expected.map(({ id, title }) => {
      const scenario = tests.find((test) => test.id === id);
      if (!scenario) {
        return el("li", { className: "untested" }, marker(null), el("span", {}, pick(title), el("br"), ui.untested));
      }
      const worst = scenario.counts.find((count) => count.bad && count.value);
      return el("li", { className: scenario.kept ? "" : "lost" },
        marker(scenario.kept),
        el("span", {},
          pick(scenario.title).replace(/ (?=\S{1,2}$)/, "\u00a0"),
          scenario.kept ? null : el("br"),
          scenario.kept ? null : (worst ? plural(worst.value, worst) : ui.brokenShort)));
    })) : null;

  const figures = el("dl", { className: "figures" }, ...category.headlines.map((headline) => figure(entry, headline)));

  const panels = el("div", { className: "faults" });
  const details = el("details", {}, el("summary", { textContent: tests.length ? ui.details : ui.more }), panels);
  details.addEventListener("toggle", () => {
    if (panels.childElementCount) return;
    for (const scenario of tests) {
      panels.append(el("article", { className: "fault" },
        el("h3", { textContent: pick(scenario.title) }),
        el("p", { className: "notes", textContent: tidy(pick(scenario.description)) }),
        verdict(scenario),
        ...(scenario.timeline ? trace(scenario, category.unit) : [])));
    }
    const table = breakdown(entry);
    if (table) panels.append(table);
    panels.append(el("p", { className: "notes", textContent: ui.guarantee(pick(tech.guarantee), pick(tech.notes)).trim() }));
  });

  return el("li", { className: "entry" }, el("div", { className: "rank", textContent: rank }), title, marks, figures, details);
}

/** Un résultat incomplet est écarté au lieu de faire planter toute la page. */
function readable(entry) {
  try {
    row(entry, 0);
    faults(entry).filter((scenario) => scenario.timeline).forEach((scenario) => trace(scenario, entry.category.unit));
    breakdown(entry);
    return entry.category.headlines.every((headline) => Number.isFinite(score(find(entry, headline))));
  } catch {
    return false;
  }
}

/**
 * Le bandeau montre un vrai résultat : la techno qui rompt le plus de promesses, dans sa pire panne.
 * Trier par pertes seules désignerait au hasard une techno pour quelques unités d'écart.
 */
function feature(entries) {
  const worst = entries
    .flatMap((entry) => faults(entry).map((scenario) => ({ entry, scenario })))
    .filter(({ scenario }) => losses(scenario))
    .sort((a, b) => a.entry.kept - b.entry.kept || losses(b.scenario) - losses(a.scenario))[0];
  const holder = document.getElementById("featured");
  holder.hidden = !worst;
  if (holder.hidden) return;
  const { entry: { tech, category }, scenario } = worst;
  const count = scenario.counts.find((item) => item.bad && item.value);
  const caption = [`${tech.name} ${tech.version}`, pick(tech.profile), ui.test(pick(scenario.title))].filter(Boolean).join(", ");
  const total = scenario.timeline && number(scenario.timeline.total);
  holder.replaceChildren(...(scenario.timeline ? trace(scenario, category.unit) : []),
    el("figcaption", { textContent: ui.featured(caption, plural(count.value, count), total) }));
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
  const expected = [...new Map(entries.flatMap(faults).map((scenario) => [scenario.id, scenario])).values()];
  const draw = (index) => {
    const sorted = [...entries].sort(sorts[index].compare);
    board.replaceChildren(...sorted.map((entry, position) => row(entry, position + 1, expected)));
  };
  choices(document.getElementById("sorts"), "sort", sorts.map((sort) => sort.label), draw);
  const { category, reference } = entries[0];
  const relative = category.headlines.some((headline) => find(entries[0], headline).ranked_by === "ratio");
  document.getElementById("tagline").textContent = [pick(category.tagline), relative && ui.ratio(reference)].filter(Boolean).join(" ");
  document.getElementById("order").textContent = expected.length
    ? ui.order(expected.map(({ title }) => uncapitalize(pick(title))).join(", "))
    : "";
  feature(entries);
  draw(0);
}

async function fetchList(url, headers = {}) {
  const response = await fetch(url, { headers });
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

async function start() {
  const status = document.getElementById("status");
  let entries;
  try {
    entries = await fetchList("/data/results.json");
  } catch {
    status.textContent = ui.failed;
    return;
  }
  // Les résultats de la communauté s'ajoutent s'ils sont disponibles ; leur absence ne casse rien.
  const community = await fetchList(COMMUNITY, { apikey: COMMUNITY_KEY }).catch(() => []);
  entries.push(...community.map(({ result, source }) => ({ ...result, source })));
  entries = entries.filter(readable);
  status.textContent = entries.length ? "" : ui.empty;
  if (!entries.length) return;

  const groups = Map.groupBy(entries, (entry) => entry.category.id);
  const lists = [...groups.values()].sort((a, b) => b.length - a.length || pick(a[0].category.name).localeCompare(pick(b[0].category.name)));
  const wanted = Math.max(0, lists.findIndex((list) => list[0].category.id === location.hash.slice(1)));
  lists.unshift(...lists.splice(wanted, 1));
  if (lists.length > 1) {
    document.getElementById("categories").hidden = false;
    choices(document.getElementById("category-list"), "category", lists.map((list) => pick(list[0].category.name)), (index) => {
      history.replaceState(null, "", `#${lists[index][0].category.id}`);
      show(lists[index]);
    });
  }
  document.getElementById("board-title").textContent = lists.length > 1 ? ui.board : pick(lists[0][0].category.name);
  show(lists[0]);

  const verified = entries.filter((entry) => !entry.source);
  if (verified.length) {
    const machines = new Set(verified.map(({ machine }) => `${machine.cpu}, ${machine.cores} ${ui.cores}`));
    const latest = new Date(Math.max(...verified.map((entry) => Date.parse(entry.measured_at))));
    document.getElementById("machine").textContent =
      ui.machines(latest.toLocaleDateString(locale, { dateStyle: "long" }), [...machines]);
  }
}

start();
