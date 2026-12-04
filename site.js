// Shared by every page of the dashboard (board, learning map, today's questions):
// one tab bar, one Display menu, and the display options saved in this browser (localStorage "dash-opts").
// Loaded in <head> so the saved style is applied before the page paints (no flash back to the default look).
(function () {
  const OPT_DEF = {style: "board", theme: "auto", width: "wide", density: "comfortable", accent: "brick", scol: "on", sort: "updated", feed: "20"};
  const STYLES = [["board", "Board (default)"], ["terminal", "Terminal"], ["swiss", "Swiss poster"], ["bento", "Bento blocks"],
                  ["journal", "Journal"], ["glass", "Glass"],
                  ["notebook", "Paper notebook"], ["eink", "E-ink"], ["nordic", "Nordic minimal"], ["riso", "Risograph print"],
                  ["memphis", "Memphis (80s)"], ["magazine", "Magazine cover"], ["scope", "Oscilloscope"], ["labpad", "Lab notebook"],
                  ["dataterm", "Data terminal"], ["neumorph", "Neumorphic"], ["pastel", "Pastel cards"], ["aurora", "Aurora"]];
  const OPT_OK = {style: STYLES.map(s => s[0]), theme: ["auto", "light", "dark"], width: ["wide", "standard", "full"],
    density: ["comfortable", "compact"], accent: ["brick", "orange", "blue", "violet", "ink"], scol: ["on", "off"],
    sort: ["updated", "waiting", "name"], feed: ["20", "10", "60"]};
  const opt = {...OPT_DEF};
  try {
    const saved = JSON.parse(localStorage.getItem("dash-opts") || "{}");
    if (saved && typeof saved === "object") for (const k of Object.keys(OPT_DEF)) if (OPT_OK[k].includes(saved[k])) opt[k] = saved[k];
  } catch (e) {}
  const listeners = [];
  const apply = () => {
    const h = document.documentElement;
    if (opt.theme === "auto") h.removeAttribute("data-theme"); else h.dataset.theme = opt.theme;
    for (const k of ["style", "width", "density", "accent", "scol"]) h.dataset[k] = opt[k];
    document.querySelectorAll("[data-opt]").forEach(el => { el.value = opt[el.dataset.opt]; });
  };
  apply();

  const sel = (id, label, pairs) => `<label for="o-${id}">${label}</label><select id="o-${id}" data-opt="${id}">` +
    pairs.map(([v, t]) => `<option value="${v}">${t}</option>`).join("") + `</select>`;

  let mounted = false;
  const mount = () => {
    const nav = document.getElementById("sitenav");
    if (mounted || !nav) return;
    mounted = true;
    const page = nav.dataset.page || "";            // board | files | learning | questions
    const onBoard = page === "board";
    const tabs = [
      ["board", onBoard ? "#board" : "index.html#board", "Board"],
      ["today", onBoard ? "#today" : "index.html#today", "Today"],
      ["rules", onBoard ? "#rules" : "index.html#rules", "Rules"],
      ["tasks", onBoard ? "#tasks" : "index.html#tasks", "Timed tasks"],
      ["files", "files.html", "Files"],
      ["learning", "learning.html", "Learning map"],
      ["questions", "questions.html", "Today's questions"]];
    nav.innerHTML = tabs.map(([k, href, t]) => {
      const cur = onBoard ? k === "board" : k === page;  // on the board, the hash handler moves aria-current between its three views
      return `<a class="tab" href="${href}" data-tab="${k}"${cur ? ' aria-current="page"' : ""}>${t}</a>`;
    }).join("") +
      `<details class="disp"><summary>Display ▾</summary><div class="dmenu" role="group" aria-label="Display options">` +
      sel("style", "Style", STYLES) +
      sel("theme", "Theme", [["auto", "Match system"], ["light", "Light"], ["dark", "Dark"]]) +
      sel("width", "Width", [["wide", "Wide"], ["standard", "Standard"], ["full", "Full screen"]]) +
      sel("density", "Density", [["comfortable", "Comfortable"], ["compact", "Compact"]]) +
      sel("accent", '"You" colour', [["brick", "Style default"], ["orange", "Claude orange"], ["blue", "Blue"], ["violet", "Violet"], ["ink", "Ink"]]) +
      sel("scol", "Session colours", [["on", "On (as in Claude Code)"], ["off", "Off"]]) +
      (onBoard ? sel("sort", "Card order", [["updated", "Recently updated"], ["waiting", "Most waiting on you"], ["name", "A to Z"]]) +
                 sel("feed", "Updates shown", [["20", "20"], ["10", "10"], ["60", "All kept (up to 60)"]]) : "") +
      `<button type="button" id="o-reset">Reset to defaults</button></div></details>`;
    nav.querySelectorAll("[data-opt]").forEach(el => el.addEventListener("change", () => {
      if (!OPT_OK[el.dataset.opt].includes(el.value)) return;
      opt[el.dataset.opt] = el.value;
      try { localStorage.setItem("dash-opts", JSON.stringify(opt)); } catch (e) {}
      apply(); listeners.forEach(f => f());
    }));
    nav.querySelector("#o-reset").addEventListener("click", () => {
      Object.assign(opt, OPT_DEF);
      try { localStorage.removeItem("dash-opts"); } catch (e) {}
      apply(); listeners.forEach(f => f());
    });
    document.addEventListener("click", e => { const m = nav.querySelector(".disp"); if (m.open && !m.contains(e.target)) m.open = false; });
    apply();
  };
  // Another tab changed the options: follow it.
  addEventListener("storage", e => {
    if (e.key !== "dash-opts") return;
    let s = {}; try { s = JSON.parse(e.newValue || "{}") || {}; } catch (x) {}
    for (const k of Object.keys(OPT_DEF)) opt[k] = OPT_OK[k].includes(s[k]) ? s[k] : OPT_DEF[k];
    apply(); listeners.forEach(f => f());
  });
  document.addEventListener("DOMContentLoaded", mount);
  window.SITE = {opt, mount, onChange: f => listeners.push(f)};
})();
