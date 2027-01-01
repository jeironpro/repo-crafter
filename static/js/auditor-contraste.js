/* Repo Crafter · auditor de contraste WCAG AA para la interfaz
 *
 * Uso (con la consola de DevTools abierta en la página local):
 *   fetch('/static/js/auditor-contraste.js').then(r => r.text()).then(code => eval(code));
 *   __auditar();
 *
 * Devuelve { fallos, vw, sw, overflow }:
 *  - fallos: textos, iconos, placeholders y pseudo-elementos por debajo de AA
 *    (4.5:1 normal, 3:1 texto grande). Los controles deshabilitados se omiten.
 *  - sw/vw: ancho desplazable frente al ancho de ventana (desbordes).
 *  - overflow: elementos de la barra lateral, barra superior y contenido principal
 *    que salen horizontalmente de la ventana.
 * No modifica la página ni hace peticiones de red.
 */
(function () {
  function rgba(ctx, color) {
    if (!color || color === "transparent") return [0, 0, 0, 0];
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = "#000";
    ctx.fillStyle = color;
    ctx.fillRect(0, 0, 1, 1);
    const d = ctx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  }

  function blend(fg, bg) {
    const a = fg[3] + bg[3] * (1 - fg[3]);
    if (a === 0) return [0, 0, 0, 0];
    return [
      (fg[0] * fg[3] + bg[0] * bg[3] * (1 - fg[3])) / a,
      (fg[1] * fg[3] + bg[1] * bg[3] * (1 - fg[3])) / a,
      (fg[2] * fg[3] + bg[2] * bg[3] * (1 - fg[3])) / a,
      a,
    ];
  }

  function lum(c) {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
  }

  function ratio(a, b) {
    const l1 = lum(a), l2 = lum(b);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  const cv = document.createElement("canvas");
  cv.width = cv.height = 1;
  const ctx = cv.getContext("2d", { willReadFrequently: true });

  function effBg(el) {
    const stack = [];
    let n = el;
    while (n && n.nodeType === 1) {
      stack.push(rgba(ctx, getComputedStyle(n).backgroundColor));
      n = n.parentElement;
    }
    let base = rgba(ctx, getComputedStyle(document.body).backgroundColor) || [255, 255, 255, 1];
    if (base[3] === 0) base = [255, 255, 255, 1];
    for (let i = stack.length - 1; i >= 0; i--) base = blend(stack[i], base);
    return base;
  }

  function opacidad(el) {
    let p = 1, n = el;
    while (n && n.nodeType === 1) { p *= parseFloat(getComputedStyle(n).opacity); n = n.parentElement; }
    return p;
  }

  window.__auditar = function () {
    const out = [], seen = new Set();

    function add(el, pseudo, colorStr, content, txt, fs, bold) {
      const fgRaw = rgba(ctx, colorStr);
      if (fgRaw[3] === 0) return;
      const bg = effBg(el);
      const fg = blend([fgRaw[0], fgRaw[1], fgRaw[2], fgRaw[3] * opacidad(el)], bg);
      const cr = ratio(fg, bg);
      const need = (fs >= 24 || (bold && fs >= 18.66)) ? 3 : 4.5;
      if (cr < need) {
        const key = (pseudo || "") + String(el.className) + colorStr + Math.round(fs);
        if (seen.has(key)) return;
        seen.add(key);
        out.push({
          tag: el.tagName,
          cls: String(el.className).slice(0, 40),
          pseudo: pseudo || undefined,
          txt: (txt || content || "").slice(0, 26),
          cr: +cr.toFixed(2),
          need,
          fs: +fs.toFixed(1),
        });
      }
    }

    for (const el of document.querySelectorAll("body *")) {
      if (el.closest("[disabled]")) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === "hidden" || cs.display === "none") continue;

      const hasText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 0)
        || (el.tagName === "INPUT" && el.type === "search") || el.tagName === "SELECT";
      if (hasText) add(el, null, cs.color, "", (el.textContent || el.value || "").trim(), parseFloat(cs.fontSize), parseInt(cs.fontWeight) >= 600);

      if (el.tagName === "INPUT" && el.placeholder && el.value === "") {
        const pcs = getComputedStyle(el, "::placeholder");
        if (rgba(ctx, pcs.color)[3] > 0) add(el, "::placeholder", pcs.color, "", el.placeholder, parseFloat(cs.fontSize), false);
      }
      for (const ps of ["::before", "::after"]) {
        const pcs = getComputedStyle(el, ps);
        const c = (pcs.content || "").replace(/^"|"$/g, "");
        if (c && c !== "none" && c !== "normal" && pcs.display !== "none") add(el, ps, pcs.color, c, c, parseFloat(pcs.fontSize), parseInt(pcs.fontWeight) >= 600);
      }
    }

    const overflow = [...document.querySelectorAll(".sidebar *, .topbar *, main > *")]
      .filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1);
      })
      .map((e) => e.tagName + "." + String(e.className).slice(0, 30));

    return { fallos: out.slice(0, 30), vw: innerWidth, sw: document.documentElement.scrollWidth, overflow };
  };
})();
