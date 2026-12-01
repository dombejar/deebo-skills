/* Walkthrough video overlay: the one copy. Injected with add_init_script, so it is drawn INTO the live
   page (text stays sharp) and re-created after every navigation. API: window.__wt.
   Pointer = Dom's pick "option 1" (11/3 options page): classic OS arrow + soft ripple ring on click. */
(() => {
  if (window.__wt || window !== window.top) return;
  const Z = 2147483647;
  const css = `
  #__wt_cur{position:fixed;left:0;top:0;width:17px;height:25px;margin:-1px 0 0 -1px;z-index:${Z};pointer-events:none;
    transition:transform var(--wt-ms,0ms) cubic-bezier(.45,0,.2,1);filter:drop-shadow(0 1px 2px rgba(0,0,0,.35))}
  #__wt_cur svg{display:block;width:100%;height:100%;overflow:visible}
  #__wt_cap{position:fixed;left:24px;right:24px;margin:0 auto;max-width:1100px;box-sizing:border-box;z-index:${Z - 1};
    background:rgba(20,28,38,.94);color:#fff;font:600 32px/1.3 "Segoe UI",system-ui,sans-serif;padding:14px 28px;
    border-radius:16px;text-align:center;pointer-events:none}
  .__wt_ripple{position:fixed;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #1f5fbf;
    box-shadow:0 0 0 2px rgba(255,255,255,.9);z-index:${Z - 2};pointer-events:none;animation:__wt_r .9s ease-out forwards}
  @keyframes __wt_r{0%{opacity:.95;transform:scale(.3)}100%{opacity:0;transform:scale(1.9)}}
  .__wt_ring{position:fixed;border:5px solid #e0662b;border-radius:12px;z-index:${Z - 2};pointer-events:none;
    animation:__wt_g 1.1s ease-out forwards}
  @keyframes __wt_g{0%{opacity:1}70%{opacity:1}100%{opacity:0}}
  body{transition:transform .5s ease}`;
  const el = (tag, id, html) => { const e = document.createElement(tag); if (id) e.id = id; if (html) e.innerHTML = html; return e; };
  let cur, cap, pos = [900, 600];
  try { pos = JSON.parse(sessionStorage.__wtp || "null") || pos; } catch (e) {}
  const mount = () => {
    if (cur && cur.isConnected) return;
    const root = document.documentElement;
    const st = el("style"); st.textContent = css; root.appendChild(st);
    cur = el("div", "__wt_cur",
      '<svg viewBox="0 0 17 25"><path d="M1 1 L1 19 L5.6 15 L8.6 22.4 L11.4 21.2 L8.4 14 L14.4 14 Z" ' +
      'fill="#111418" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>');
    cur.style.transform = `translate(${pos[0]}px,${pos[1]}px)`;
    root.appendChild(cur);
    // fail safe: if the stylesheet could not apply (strict CSP), hide the pointer rather than draw it unstyled
    if (getComputedStyle(cur).position !== "fixed") cur.style.display = "none";
  };
  const flash = (cls, set) => { const d = el("div"); d.className = cls; set(d.style);
    document.documentElement.appendChild(d); setTimeout(() => d.remove(), 1200); };
  window.__wt = {
    // caption box at the bottom, or the top when the target sits in the lower part of the screen
    caption(text, rect) {
      mount();
      if (!cap || !cap.isConnected) { cap = el("div", "__wt_cap"); document.documentElement.appendChild(cap); }
      cap.textContent = text || ""; cap.style.display = text ? "" : "none";
      // bottom unless that covers the target, then top (shortcut: a target covering both is not handled)
      const place = top => { cap.style.top = top ? "24px" : "auto"; cap.style.bottom = top ? "auto" : "28px"; };
      place(false);
      if (rect) { const c = cap.getBoundingClientRect(); if (rect.y < c.bottom && rect.y + rect.height > c.top) place(true); }
      try { sessionStorage.__wtc = JSON.stringify([text, rect]); } catch (e) {}  // survives a navigation the step causes
    },
    // true when the caption box is really drawn (styled, fixed, visible); null when there is no caption to check
    ok() {
      if (!cap || !cap.isConnected || cap.style.display === "none") return null;
      const s = getComputedStyle(cap), r = cap.getBoundingClientRect();
      return s.position === "fixed" && s.visibility !== "hidden" && r.width > 0 && r.height > 0;
    },
    // zoom (CSS transform, crisp) around the target; null/1 resets
    zoom(rect, z) {
      const b = document.body.style;
      if (!rect || !z || z <= 1) { b.transform = ""; return; }
      b.transformOrigin = `${rect.x + rect.width / 2 + scrollX}px ${rect.y + rect.height / 2 + scrollY}px`;
      b.transform = `scale(${z})`;
    },
    move(x, y, ms) {
      mount(); cur.style.setProperty("--wt-ms", ms + "ms");
      cur.style.transform = `translate(${x}px,${y}px)`; pos = [x, y];
      try { sessionStorage.__wtp = JSON.stringify(pos); } catch (e) {}
    },
    click(rect) {  // ripple where the pointer is, ring round the target
      flash("__wt_ripple", s => { s.left = pos[0] + "px"; s.top = pos[1] + "px"; });
      if (rect) flash("__wt_ring", s => { s.left = rect.x - 7 + "px"; s.top = rect.y - 7 + "px";
        s.width = rect.width + 14 + "px"; s.height = rect.height + 14 + "px"; });
    },
    // panel mode: glide to the element, then ring AND the real click in the same moment (a separate tool call lags
    // seconds behind the ring). shortcut: el.click() is an untrusted click; a site that ignores those needs the tool.
    async press(el, ms = 700) {
      const b = el.getBoundingClientRect(), r = { x: b.x, y: b.y, width: b.width, height: b.height };
      this.move(r.x + r.width / 2, r.y + r.height / 2, ms);
      await new Promise(f => setTimeout(f, ms + 300));
      this.click(r);
      el.click();
      return r;
    },
  };
  document.addEventListener("DOMContentLoaded", () => {
    mount();
    try { const c = JSON.parse(sessionStorage.__wtc || "null"); if (c && c[0]) window.__wt.caption(c[0], null); } catch (e) {}
  });
})();
