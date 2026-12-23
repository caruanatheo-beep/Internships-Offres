"use strict";
const $ = (id) => document.getElementById(id);
const controls = ["search", "category", "place", "family", "period", "start"];
const selects = controls.slice(1);
// Short, shareable query keys for each control.
const urlKeys = {search: "q", category: "contrat", place: "lieu", family: "metier", period: "publication", start: "debut"};
// "Paris 8e · France / Londres · Royaume-Uni" -> [{city:"Paris", country:"France"}, …]
function places(location) {
  return String(location || "").split(" / ").map(part => part.split(" · "))
    .filter(bits => bits[0] && bits[0] !== "Non précisé")
    .map(bits => ({city: bits[0].replace(/^Paris \d{1,2}(?:er|e)$/, "Paris"), country: bits[bits.length - 1]}));
}
function placeOptions(list) {
  const countries = new Map();
  for (const job of list) {
    const seen = new Set();
    for (const {city, country} of places(job.location)) {
      if (!countries.has(country)) countries.set(country, {count: 0, cities: new Map()});
      const entry = countries.get(country);
      if (!seen.has("p:" + country)) { entry.count++; seen.add("p:" + country); }
      if (city !== country && !seen.has("c:" + city)) { entry.cities.set(city, (entry.cities.get(city) || 0) + 1); seen.add("c:" + city); }
    }
  }
  const options = [], ranked = list => [...list].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "fr"));
  for (const [country, entry] of [...countries].sort((a, b) => b[1].count - a[1].count || a[0].localeCompare(b[0], "fr"))) {
    options.push({value: "p:" + country, name: country, child: false, rare: false});
    const cities = ranked(entry.cities);
    if (cities.length > 1 || cities.length === 1 && cities[0][1] < entry.count) {
      // A city with a single offer only shows up when it is searched for.
      for (const [city, count] of cities) options.push({value: "c:" + city, name: city, child: true, rare: count < 2});
    }
  }
  return options;
}
function matchesPlace(job, value) {
  if (!value) return true;
  const [kind, name] = [value.slice(0, 2), value.slice(2)];
  return places(job.location).some(place => kind === "c:" ? place.city === name : place.country === name);
}
const normalize = (s) => String(s || "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
let offers = [], shown = 0;
let sortMode = "rank";
let resultsAnimation;
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const touchScreen = matchMedia("(pointer: coarse)").matches;
const phoneLayout = matchMedia("(max-width: 760px)");
const size = 60; // Fills the last row with two to five columns.
const filterViews = new Map();
let openFilter = null;
const initialQuery = new URLSearchParams(location.search);
// Links shared before the contract filter stopped mixing in the city.
if (/^Stages (Paris|International)$/.test(initialQuery.get("contrat") || "")) {
  if (initialQuery.get("contrat") === "Stages Paris" && !initialQuery.has("lieu")) initialQuery.set("lieu", "c:Paris");
  initialQuery.set("contrat", "Stage");
}
let pendingQuery = initialQuery;
const glide = "cubic-bezier(.22,1,.36,1)";
function animate(node, frames, options) {
  if (reduceMotion.matches || !node.animate) return null;
  return node.animate(frames, {easing: glide, fill: "backwards", ...options});
}
function enhanceFilter(select) {
  const field = select.parentElement, veil = $("menu-veil"), short = $(select.id + "-label").textContent;
  const trigger = document.createElement("button"), value = document.createElement("span");
  const chevron = document.createElement("span"), menu = document.createElement("div"), list = document.createElement("div");
  trigger.type = "button"; trigger.id = select.id + "-trigger"; trigger.className = "filter-trigger";
  value.id = select.id + "-value"; chevron.className = "filter-chevron"; chevron.setAttribute("aria-hidden", "true");
  trigger.append(value, chevron);
  menu.id = select.id + "-menu"; menu.className = "filter-menu"; menu.hidden = true;
  list.id = select.id + "-list"; list.className = "filter-options";
  list.setAttribute("role", "listbox"); list.setAttribute("aria-label", short);
  let finder = null;
  if (select.id === "place") {
    const row = document.createElement("label"), icon = document.querySelector("#offers-view .search-icon").cloneNode(true);
    finder = document.createElement("input"); finder.type = "text"; finder.autocomplete = "off";
    finder.placeholder = "Pays ou ville"; finder.setAttribute("aria-label", "Chercher un pays ou une ville");
    finder.setAttribute("aria-controls", list.id); row.className = "filter-finder"; icon.classList.remove("search-icon");
    row.append(icon, finder); menu.append(row);
    finder.addEventListener("input", () => { narrow(); highlight(shownItems()[0]); });
  }
  const none = document.createElement("p"); none.className = "filter-none"; none.textContent = "Aucun lieu trouvé"; none.hidden = true;
  menu.append(list, none);
  trigger.setAttribute("role", "combobox"); trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false"); trigger.setAttribute("aria-controls", list.id);
  $(select.id + "-label").htmlFor = trigger.id;
  field.append(trigger, menu); select.hidden = true;
  let active = null, typed = "", typedAt = 0, opened = false, leaving = null, counts = new Map();
  const items = () => [...list.children], shownItems = () => items().filter(item => !item.hidden);
  const holder = () => finder && document.activeElement === finder ? finder : trigger;
  function highlight(item, scroll = true) {
    active = item || null;
    for (const option of items()) option.classList.toggle("is-highlighted", option === active);
    for (const node of [trigger, finder]) node?.removeAttribute("aria-activedescendant");
    if (opened && active) {
      holder().setAttribute("aria-activedescendant", active.id);
      if (scroll) list.scrollTop = Math.max(Math.min(list.scrollTop, active.offsetTop), active.offsetTop + active.offsetHeight - list.clientHeight);
    }
  }
  // Choices without any offer for the other active filters stay out of the way.
  function narrow() {
    const query = finder ? normalize(finder.value) : "";
    items().forEach((item, index) => {
      const option = select.options[index], count = counts.get(option.value) || 0;
      item.querySelector(".option-count").textContent = count;
      item.setAttribute("aria-label", `${item.firstElementChild.textContent}, ${count} offre${count > 1 ? "s" : ""}`);
      item.hidden = query ? !index || !count || !normalize(item.firstElementChild.textContent).includes(query)
        : Boolean(index) && index !== select.selectedIndex && (!count || Boolean(option.dataset.rare));
    });
    none.hidden = shownItems().length > 0;
  }
  function close({instant = false, delay = 0} = {}) {
    if (!opened) return;
    opened = false; trigger.setAttribute("aria-expanded", "false");
    trigger.removeAttribute("aria-activedescendant"); field.classList.remove("is-open");
    if (openFilter === api) openFilter = null;
    typed = "";
    const phone = phoneLayout.matches, done = () => { leaving = null; menu.hidden = true; if (!openFilter) { veil.hidden = true; document.body.classList.remove("menu-open"); } };
    leaving = instant ? null : animate(menu, [{opacity: 1, transform: "none"}, phone ? {opacity: 1, transform: "translateY(100%)"} : {opacity: 0, transform: "translateY(-8px)"}],
      {duration: phone ? 240 : 150, delay, easing: "ease-in", fill: "both"});
    if (!leaving) return done();
    const motion = leaving;
    if (phone) animate(veil, [{opacity: 1}, {opacity: 0}], {duration: 240, delay, fill: "both"});
    motion.onfinish = () => { if (leaving === motion) { done(); motion.cancel(); for (const item of veil.getAnimations()) item.cancel(); } };
  }
  function sync() {
    value.textContent = select.value ? select.selectedOptions[0].dataset.name || select.selectedOptions[0].textContent : short;
    trigger.setAttribute("aria-label", `${short} : ${select.selectedOptions[0]?.textContent || ""}`);
    trigger.title = select.value ? value.textContent : "";
    trigger.classList.toggle("is-selected", Boolean(select.value));
    items().forEach((item, index) => item.setAttribute("aria-selected", String(index === select.selectedIndex)));
  }
  function choose(item) {
    if (!item) return;
    select.selectedIndex = items().indexOf(item); sync();
    select.dispatchEvent(new Event("change", {bubbles: true}));
    // Leave the tick on screen for a moment, then fold the panel away.
    close({delay: 110}); trigger.focus({preventScroll: true});
  }
  function open() {
    const previous = openFilter, before = previous?.box();
    if (previous) previous.close({instant: true});
    if (leaving) { leaving.cancel(); leaving = null; for (const item of veil.getAnimations()) item.cancel(); }
    const phone = phoneLayout.matches;
    counts = facetCounts(select); if (finder) finder.value = "";
    menu.hidden = false; opened = true; openFilter = api;
    trigger.setAttribute("aria-expanded", "true"); field.classList.add("is-open");
    narrow();
    veil.hidden = !phone; document.body.classList.toggle("menu-open", phone);
    list.style.maxHeight = "";
    const box = field.getBoundingClientRect();
    menu.classList.toggle("opens-right", box.right - menu.offsetWidth < 12);
    if (!phone) list.style.maxHeight = Math.max(120, Math.min(384, innerHeight - box.bottom - 44 - (finder ? 52 : 0))) + "px";
    if (finder && !touchScreen) finder.focus({preventScroll: true});
    highlight(items()[select.selectedIndex]);
    const now = menu.getBoundingClientRect(), moving = before && !phone;
    if (phone) {
      animate(menu, [{transform: "translateY(100%)"}, {transform: "none"}], {duration: 340});
      animate(veil, [{opacity: 0}, {opacity: 1}], {duration: 220});
    } else if (moving) {
      // Switching filters slides the same panel to its new place and size.
      animate(menu, [{transform: `translateX(${before.left - now.left}px)`, height: before.height + "px"}, {transform: "none", height: now.height + "px"}], {duration: 320});
    } else {
      animate(menu, [{opacity: 0, height: "56px", transform: "translateY(-10px)"}, {opacity: 1, offset: .45}, {opacity: 1, height: now.height + "px", transform: "none"}], {duration: 320});
    }
    const first = shownItems().filter(item => item.offsetTop + item.offsetHeight > list.scrollTop).slice(0, 10);
    first.forEach((item, index) => animate(item, [{opacity: 0, transform: `translateY(${phone ? 14 : -8}px)`}, {opacity: 1, transform: "none"}],
      {duration: 260, delay: (phone ? 90 : moving ? 30 : 50) + index * 18}));
  }
  function refresh() {
    close({instant: true}); list.replaceChildren();
    for (const [i, option] of [...select.options].entries()) {
      const item = document.createElement("div"), name = document.createElement("span"), count = document.createElement("span");
      item.id = select.id + "-option-" + i;
      item.className = "filter-option" + (option.dataset.child ? " is-child" : ""); item.setAttribute("role", "option");
      name.className = "option-name"; name.textContent = option.textContent; count.className = "option-count";
      item.append(name, count);
      item.addEventListener("click", () => choose(item));
      item.addEventListener("pointermove", () => { if (opened && active !== item) highlight(item, false); }); list.append(item);
    }
    sync();
  }
  const api = {close, sync, refresh, box: () => menu.getBoundingClientRect()};
  trigger.addEventListener("click", () => opened ? close() : open());
  // The search field of the panel shares the keyboard behaviour of the button.
  function keys(event) {
    const typing = event.target === finder;
    if (event.key === "Tab") { if (typing) trigger.focus({preventScroll: true}); close(); return; }
    if (event.key === "Escape") { if (opened) event.preventDefault(); close(); trigger.focus({preventScroll: true}); return; }
    if (["ArrowDown", "ArrowUp", "Enter"].includes(event.key) || !typing && ["Home", "End", " "].includes(event.key)) {
      event.preventDefault();
      const wasOpen = opened; if (!wasOpen) open();
      const list = shownItems(), at = list.indexOf(active);
      if (event.key === "Home") highlight(list[0]);
      else if (event.key === "End") highlight(list[list.length - 1]);
      else if (wasOpen && ["Enter", " "].includes(event.key)) choose(active);
      else if (wasOpen) highlight(list[Math.max(0, Math.min(list.length - 1, at + (event.key === "ArrowDown" ? 1 : -1)))]);
    } else if (!typing && event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault(); if (!opened) open();
      if (finder) { finder.focus({preventScroll: true}); finder.value += event.key; narrow(); highlight(shownItems()[0]); return; }
      typed = Date.now() - typedAt > 700 ? event.key : typed + event.key; typedAt = Date.now();
      const match = shownItems().find(item => normalize(item.firstElementChild.textContent).startsWith(normalize(typed)));
      if (match) highlight(match);
    }
  }
  trigger.addEventListener("keydown", keys); finder?.addEventListener("keydown", keys);
  filterViews.set(select.id, api); refresh();
}
document.addEventListener("pointerdown", (event) => {
  // Pressing another filter hands the panel over instead of closing it first.
  if (openFilter && !event.target.closest(".filter-field.is-open, .filter-trigger")) openFilter.close();
});
phoneLayout.addEventListener("change", () => openFilter?.close({instant: true}));
function safeLink(value) {
  try { const u = new URL(value); return u.protocol === "https:" && !u.username && !u.password ? u.href : null; }
  catch { return null; }
}
function parisToday() {
  return new Intl.DateTimeFormat("en-CA", {timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit"}).format(new Date());
}
function relativeDate(published, today) {
  const days = Math.round((Date.parse(today + "T12:00:00Z") - Date.parse(published + "T12:00:00Z")) / 86400000);
  if (!Number.isFinite(days) || days < 0) return {text: "", fresh: false};
  if (days === 0) return {text: "Nouveau · aujourd’hui", fresh: true};
  if (days === 1) return {text: "Nouveau · hier", fresh: true};
  if (days < 60) return {text: `Il y a ${days} j`, fresh: false};
  if (days < 365) return {text: `Il y a ${Math.floor(days / 30)} mois`, fresh: false};
  const years = Math.floor(days / 365);
  return {text: `Il y a ${years} an${years > 1 ? "s" : ""}`, fresh: false};
}
// Variants differ only by a trailing parenthesis (language, class…); everything else must match.
const baseTitle = (title) => {
  const base = title.replace(/\s*\([^()]*\)\s*$/u, "").replace(/[\s,;:–-]+$/u, "").trim();
  return base !== title.trim() && base.length >= 8 ? base : "";
};
// Text used on every keystroke and count, computed once per loaded offer.
const prepared = new WeakMap();
function prepare(job) {
  if (!prepared.has(job)) {
    const base = baseTitle(job.title);
    prepared.set(job, {base, key: [job.company, normalize(base), job.location, job.start, job.kind].join("|"),
      text: normalize(job.title + " " + job.company + " " + job.location + " " + (job.location_source || ""))});
  }
  return prepared.get(job);
}
function groupVariants(list) {
  const groups = new Map(), result = [];
  for (const job of list) {
    const {base, key} = prepare(job);
    const group = base && groups.get(key);
    if (group) { group.variants.push(job); continue; }
    const entry = {job, base, variants: [job]};
    if (base) groups.set(key, entry);
    result.push(entry);
  }
  return result;
}
function daysBefore(today, days) {
  const date = new Date(today + "T12:00:00Z"); date.setUTCDate(date.getUTCDate() - days);
  return date.toISOString().slice(0, 10);
}
const periods = {daily: 0, weekly: 6, monthly: 29};
// One rule per control, shared by the list and by the numbers shown in the menus.
const rules = {
  search: value => { const terms = normalize(value).split(/\s+/).filter(Boolean); return job => terms.every(term => prepare(job).text.includes(term)); },
  category: value => job => job.kind === value,
  place: value => job => matchesPlace(job, value),
  family: value => job => job.family === value,
  period: value => { const today = parisToday(), first = daysBefore(today, periods[value] ?? 0); return job => job.published >= first && job.published <= today; },
  start: value => job => Boolean(job.start_month) && job.start_month >= value,
};
function matching(except) {
  const tests = controls.filter(id => id !== except && $(id).value.trim()).map(id => rules[id]($(id).value));
  return offers.filter(job => tests.every(test => test(job)));
}
// Offers behind each choice given the other filters, variants grouped as in the list.
function facetCounts(select) {
  const pool = matching(select.id);
  return new Map([...select.options].map(({value}) => [value, groupVariants(value ? pool.filter(rules[select.id](value)) : pool).length]));
}
function filteredOffers() {
  const selected = matching();
  if (sortMode === "recent") selected.sort((a,b) => b.published.localeCompare(a.published));
  return groupVariants(selected);
}
function clearControl(id) {
  if (id === "search") $("search").value = "";
  else $(id).selectedIndex = 0;
}
function writeUrl() {
  const params = new URLSearchParams();
  for (const id of controls) { const value = $(id).value.trim(); if (value) params.set(urlKeys[id], value); }
  if (sortMode !== "rank") params.set("tri", "recent");
  const query = params.toString();
  const target = location.pathname + (query ? "?" + query : "") + location.hash;
  if (target !== location.pathname + location.search + location.hash) {
    try { history.replaceState(history.state, "", target); } catch { /* Sandboxed previews may refuse URL updates. */ }
  }
}
function resetFilters() {
  for (const id of controls) clearControl(id);
  changed(true);
}
const tints = new Map();
// The dominant vivid colour of a logo; black and white logos keep the neutral band.
// Black, white or missing logos give no colour: these employers get a fixed one, any other
// one a colour drawn from its name, so that bands stay distinct and never change.
const plainLogos = {
  "Goldman Sachs": "#7399c6", "Bloomberg": "#f08a24", "J.P. Morgan": "#9a6b45", "Point72": "#5b4bc4",
  "Five Rings": "#c9a227", "Candriam": "#d0567f", "BlackRock": "#8a9a2f", "Maven Securities": "#b08d57",
  "Lazard": "#3f5fa8", "DRW": "#2f9e8f", "UBS": "#e60000", "S&P Global Market Intelligence": "#d6002a",
  "Hudson River Trading": "#7a3fb0"
};
const spareTints = ["#c2603a", "#2f9e8f", "#7a3fb0", "#8a9a2f", "#d0567f", "#3f6fc4", "#c9a227", "#4f9a4a"];
function nameTint(company) {
  let sum = 0; for (const letter of company) sum = (sum * 31 + letter.codePointAt(0)) >>> 0;
  return plainLogos[company] || spareTints[sum % spareTints.length];
}
function companyTint(img) {
  if (tints.has(img.src)) return tints.get(img.src);
  let tint = "";
  try {
    const side = 32, canvas = document.createElement("canvas"); canvas.width = canvas.height = side;
    const context = canvas.getContext("2d", {willReadFrequently: true}); context.drawImage(img, 0, 0, side, side);
    const data = context.getImageData(0, 0, side, side).data, groups = new Map();
    for (let i = 0; i < data.length; i += 4) {
      const rgb = [data[i], data[i + 1], data[i + 2]];
      if (data[i + 3] < 200 || Math.max(...rgb) - Math.min(...rgb) < 50) continue;
      const key = rgb.map(value => value >> 5).join(), group = groups.get(key) || [0, 0, 0, 0];
      rgb.forEach((value, index) => { group[index] += value; }); group[3] += 1; groups.set(key, group);
    }
    const vivid = ([r, g, b, n]) => (Math.max(r, g, b) - Math.min(r, g, b)) / n * Math.sqrt(n);
    const best = [...groups.values()].filter(group => group[3] > 12).sort((a, b) => vivid(b) - vivid(a))[0];
    if (best) tint = `rgb(${best.slice(0, 3).map(sum => Math.round(sum / best[3])).join(",")})`;
  } catch { /* The neutral band stays. */ }
  tints.set(img.src, tint);
  return tint;
}
function fillCard(entry, today) {
  const j = entry.job, href = safeLink(j.url); if (!href) return null;
  const card = $("offer-template").content.firstElementChild.cloneNode(true);
  const grouped = entry.variants.length > 1;
  const title = grouped ? entry.base : j.title;
  const link = card.querySelector(".card-link"); link.href = href; link.textContent = title;
  card.querySelector("h3").title = title;
  const kindLabel = j.kind === "Graduate" && /\b(?:junior|jr)\b/i.test(j.title) && !/\bgraduates?\b/i.test(j.title) ? "Junior" : j.kind;
  for (const [selector, value] of [[".company",j.company],[".kind",kindLabel],[".location",j.location],[".start",j.start],[".family",j.family]]) {
    const node = card.querySelector(selector); node.textContent = value; node.title = value;
  }
  // Phones hide the country part (CSS) so the city stays readable.
  const location = card.querySelector(".location"), parts = String(j.location).split(" / ");
  if (parts.some(part => part.includes(" · "))) {
    location.replaceChildren();
    parts.forEach((part, index) => {
      const [city, ...country] = part.split(" · ");
      if (index) location.append(" / ");
      location.append(city);
      if (country.length) {
        const suffix = document.createElement("span"); suffix.className = "loc-country";
        suffix.textContent = " · " + country.join(" · "); location.append(suffix);
      }
    });
  }
  if (j.start === "Non précisé") {
    const start = card.querySelector(".start");
    start.textContent = "à confirmer"; start.title = "Date de début non précisée par l’employeur";
    start.classList.add("is-unknown");
  }
  card.querySelector(".kind").dataset.kind = kindLabel;
  card.style.setProperty("--company", nameTint(String(j.company)));
  const date = card.querySelector(".date"), relative = relativeDate(j.published, today);
  date.textContent = relative.text || j.date_label; date.title = j.date_label;
  date.classList.toggle("is-new", relative.fresh);
  const img = card.querySelector("img"), initials = card.querySelector(".initials");
  initials.textContent = j.company.split(/\s+/).slice(0,2).map(s=>s[0] || "").join("").toUpperCase();
  img.hidden = true;
  if (/^logos\/[a-zA-Z0-9._-]+\.png$/.test(j.logo)) {
    img.loading = "eager";
    img.onload = () => {
      img.hidden = false; initials.hidden = true;
      const tint = plainLogos[j.company] ? "" : companyTint(img); if (tint) card.style.setProperty("--company", tint);
    };
    img.src = j.logo;
  }
  if (grouped) {
    const details = card.querySelector(".card-variants"), list = details.querySelector("ul");
    details.hidden = false;
    const summary = details.querySelector("summary");
    summary.textContent = "+" + (entry.variants.length - 1);
    summary.title = entry.variants.length + " variantes de cette offre";
    summary.setAttribute("aria-label", "Voir les " + entry.variants.length + " variantes de " + title);
    for (const variant of entry.variants) {
      const url = safeLink(variant.url); if (!url) continue;
      const item = document.createElement("li"), anchor = document.createElement("a");
      anchor.href = url; anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; anchor.referrerPolicy = "no-referrer";
      anchor.textContent = variant.title.slice(entry.base.length).replace(/^[\s,;:–-]+/u, "").replace(/^\((.*)\)$/s, "$1") || variant.title;
      anchor.title = variant.title;
      item.append(anchor); list.append(item);
    }
    details.addEventListener("toggle", () => {
      if (details.open) for (const other of document.querySelectorAll(".card-variants[open]")) if (other !== details) other.open = false;
    });
  }
  return card;
}
function render(animateResults = false, append = false) {
  for (const view of filterViews.values()) view.sync();
  for (const button of $("sort-options").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.sort === sortMode));
  }
  const entries = filteredOffers(), today = parisToday();
  const previous = append ? shown : 0;
  shown = Math.min(entries.length, Math.max(size, append ? shown + size : shown || size));
  const fragment = document.createDocumentFragment();
  for (const entry of entries.slice(previous, shown)) {
    const card = fillCard(entry, today); if (card) fragment.append(card);
  }
  const grid = $("offers");
  resultsAnimation?.cancel();
  resultsAnimation = undefined;
  if (append) grid.append(fragment); else grid.replaceChildren(fragment);
  grid.removeAttribute("aria-busy");
  if (animateResults && !append && !reduceMotion.matches && grid.firstElementChild && grid.animate) {
    resultsAnimation = grid.animate(
      [{opacity: .72, transform: "translateY(3px)"}, {opacity: 1, transform: "none"}],
      {duration: 170, easing: "ease-out"},
    );
  }
  const total = entries.length;
  $("count").textContent = total ? `${total} offre${total > 1 ? "s" : ""}` : "Aucune offre pour ces critères";
  $("shown").textContent = total > shown ? `${shown} affichées sur ${total}` : "";
  $("more").hidden = total <= shown;
  $("more").textContent = `Afficher ${Math.min(size, total - shown)} offres de plus`;
  $("reset").hidden = !controls.some(id => $(id).value.trim());
  writeUrl();
}
function changed(animate) {
  shown = 0;
  render(animate);
}
function options(id, pairs) {
  $(id).replaceChildren($(id).options[0]);
  for (const [value,label] of pairs) { const o = document.createElement("option"); o.value = value; o.textContent = label; $(id).append(o); }
  filterViews.get(id)?.refresh();
}
function applyQuery(ids) {
  for (const id of ids) {
    const value = pendingQuery.get(urlKeys[id]);
    if (value === null) continue;
    if (id === "search") $("search").value = value.slice(0, 120);
    else if ([...$(id).options].some(option => option.value === value)) $(id).value = value;
  }
}
let loading = false;
async function load() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch("offers.json", {cache: "no-cache", credentials: "omit"});
    if (!response.ok) throw new Error("load");
    const data = await response.json();
    if (!Array.isArray(data.offers)) throw new Error("schema");
    offers = data.offers;
    const family = $("family").value, start = $("start").value, place = $("place").value;
    const families = new Map();
    for (const job of offers) if (job.family) families.set(job.family, (families.get(job.family) || 0) + 1);
    options("family", [...families].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "fr")).map(([name]) => [name, name]));
    $("place").replaceChildren($("place").options[0]);
    for (const item of placeOptions(offers)) {
      const option = document.createElement("option");
      option.value = item.value; option.dataset.name = item.name;
      if (item.child) option.dataset.child = "1";
      if (item.rare) option.dataset.rare = "1";
      option.textContent = item.name;
      $("place").append(option);
    }
    filterViews.get("place")?.refresh();
    $("place").value = place;
    if ($("place").selectedIndex < 0) $("place").selectedIndex = 0;
    const months = new Set(offers.map(j=>j.start_month).filter(Boolean)), used = new Set(months);
    const now = new Date();
    for (let n=0;n<24;n++) months.add(new Date(Date.UTC(now.getFullYear(),now.getMonth()+n,1)).toISOString().slice(0,7));
    options("start", [...months].sort().map(v=>[v,"Dès " + new Intl.DateTimeFormat("fr-FR",{month:"long",year:"numeric",timeZone:"UTC"}).format(new Date(v+"-01T12:00:00Z"))]));
    // Months in which no offer starts are only kept for shared links.
    for (const option of $("start").options) if (option.value && !used.has(option.value)) option.dataset.rare = "1";
    $("family").value = family; $("start").value = start;
    if ($("family").selectedIndex < 0) $("family").selectedIndex = 0;
    if ($("start").selectedIndex < 0) $("start").selectedIndex = 0;
    if (pendingQuery) { applyQuery(["place", "family", "start"]); pendingQuery = null; }
    const s = data.sources;
    $("updated").textContent = "Actualisé le " + new Intl.DateTimeFormat("fr-FR", {day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",timeZone:"Europe/Paris"}).format(new Date(data.updated)) + (s.unavailable || s.partial || s.retained ? " · Certaines sources à vérifier" : "");
    $("updated").title = `Heure de Paris · ${s.checked} sources · ${s.unavailable} sources indisponibles · ${s.partial || 0} collectes partielles · ${s.retained} sources avec offres conservées`;
    $("message").textContent = ""; render();
  } catch {
    $("message").textContent = "Impossible de charger les nouvelles données. Réessaie dans un instant. Les offres déjà affichées sont conservées.";
    if (!offers.length) { $("offers").replaceChildren(); $("offers").removeAttribute("aria-busy"); }
  }
  finally { loading = false; }
}
$("reset").addEventListener("click", () => { resetFilters(); $("search").focus({preventScroll: true}); });
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.defaultPrevented) return;
  const variants = document.querySelector(".card-variants[open]");
  if (variants) { variants.open = false; variants.querySelector("summary").focus(); }
});
document.addEventListener("click", (event) => {
  for (const details of document.querySelectorAll(".card-variants[open]")) if (!details.contains(event.target)) details.open = false;
});
for (const id of controls) {
  $(id).addEventListener(id === "search" ? "input" : "change", () => changed(id !== "search"));
}
for (const button of $("sort-options").querySelectorAll("button")) {
  button.addEventListener("click", () => {sortMode=button.dataset.sort;changed(true);});
}
$("more").addEventListener("click", () => {
  const next = $("offers").children.length;
  render(false, true);
  $("offers").children[next]?.querySelector(".card-link")?.focus({preventScroll:true});
});
applyQuery(["search", "category", "period"]);
if (initialQuery.get("tri") === "recent") sortMode = "recent";
for (const id of selects) enhanceFilter($(id));
load();
setInterval(() => { if (!document.hidden) load(); }, 5 * 60 * 1000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
window.addEventListener("pageshow", event => { if (event.persisted) load(); });
