"use strict";
/* ציור הכתובית, הלוגואים והשער. משותף למסך הבדיקה ולסרטון הסופי. */
const Stage = (() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* פסיק או נקודה אחרי מילה מודגשת נשארים לבנים */
  const word = w => { const m = w.h && /^(.*[^.,;:])([.,;:])$/.exec(w.t); return m ? `${esc(m[1])}<i>${m[2]}</i>` : esc(w.t); };

  /* words: [{t, h, g}] – g גבוה = אסור לשבור שורה אחרי המילה הזו */
  function words(ws) {
    let out = "";
    ws.forEach((w, k) => {
      out += `<span class="w${w.h ? " h" : ""}" data-k="${k}">${word(w)}</span>`;
      if (k < ws.length - 1) out += (w.g || 0) >= 8.5 ? "\u00a0" : " ";
    });
    return out;
  }

  /* אחרי איזון השורות – מצמצמים את הרקע לרוחב הטקסט עצמו */
  function fit(cap) {
    const scale = cap.getBoundingClientRect().width / cap.offsetWidth || 1;
    const r = document.createRange();
    r.selectNodeContents(cap);
    const rows = {};
    for (const q of r.getClientRects()) {
      const y = Math.round((q.top + q.bottom) / 2 / scale / 40);
      const o = rows[y] || (rows[y] = [q.left, q.right]);
      o[0] = Math.min(o[0], q.left); o[1] = Math.max(o[1], q.right);
    }
    const w = Math.max(0, ...Object.values(rows).map(o => (o[1] - o[0]) / scale));
    if (w && Object.keys(rows).length > 1) cap.style.width = Math.ceil(w + 84) + "px";
  }

  function caption(box, ws) {
    if (!ws || !ws.length) { box.innerHTML = ""; return; }
    const len = ws.reduce((n, w) => n + w.t.length + 1, 0);
    box.innerHTML = `<div class="cap${len > 34 ? " long" : ""}">${words(ws)}</div>`;
    fit(box.firstChild);
  }

  const corner = (side, src) => `<div class="corner ${side}"><img src="${src}"></div>`;
  const endcard = (side, src) => `<div class="endcard ${side}"><img src="${src}"></div>`;
  const endlogo = (still, clip) => `<div class="endlogo">${still ? `<img src="${still}">` : ""}${clip ? `<video src="${clip}" muted playsinline preload="auto"></video>` : ""}</div>`;

  function cover(el, d) {
    el.innerHTML = `<div class="cover"><div class="photo" style="background-image:url('${d.photo}');background-position:${d.pos || "50% 0"};${d.scale ? `transform:scale(${d.scale});transform-origin:${d.origin || "50% 30%"};` : ""}"></div>
      <div class="shade"></div><div class="nogea ${d.side}"><img src="${d.nogea}"></div>
      <div class="title">${words(d.words)}</div><div class="bar"></div><div class="chabad"><img src="${d.chabad}"></div></div>`;
    const t = el.querySelector(".title");
    let size = 168;
    for (; size > 64; size -= 4) {
      t.style.fontSize = size + "px";
      const lines = Math.round(t.scrollHeight / (size * 1.1));
      if (t.scrollWidth <= t.clientWidth + 1 && t.scrollHeight <= 430 && lines <= 3) break;
    }
  }
  return { words, caption, corner, endcard, endlogo, cover, esc };
})();
