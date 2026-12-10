// Hover / keyboard-focus tooltip for dashboard charts.
(function () {
  const tip = document.createElement("div");
  tip.className = "viz-tooltip";
  tip.setAttribute("role", "tooltip");
  document.body.appendChild(tip);

  function show(mark, x, y) {
    tip.replaceChildren();
    const title = document.createElement("strong");
    title.textContent = mark.dataset.tipLabel;
    const value = document.createElement("div");
    value.textContent = mark.dataset.tipValue;
    const share = document.createElement("span");
    share.textContent = mark.dataset.tipShare;
    tip.append(title, value, share);

    const pad = 12;
    const w = tip.offsetWidth;
    const h = tip.offsetHeight;
    let left = x + pad;
    let top = y - h - pad;
    if (left + w > window.innerWidth - 8) left = x - w - pad;
    if (top < 8) top = y + pad;
    tip.style.left = left + "px";
    tip.style.top = top + "px";
    tip.classList.add("is-visible");
  }

  function hide() {
    tip.classList.remove("is-visible");
  }

  document.querySelectorAll("[data-tip-label]").forEach(function (mark) {
    mark.addEventListener("mousemove", function (e) { show(mark, e.clientX, e.clientY); });
    mark.addEventListener("mouseleave", hide);
    mark.addEventListener("focus", function () {
      const r = mark.getBoundingClientRect();
      show(mark, r.left + r.width / 2, r.top);
    });
    mark.addEventListener("blur", hide);
  });
})();
