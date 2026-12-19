(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var body = document.body;
  var modalRoot = function () { return $("#modal-root"); };

  function toast(message, type) {
    var host = $("#toasts");
    if (!host || !message) return;
    var el = document.createElement("div");
    el.className = "toast " + (type || "info");
    el.setAttribute("role", "status");
    var bar = document.createElement("div");
    bar.className = "bar";
    var text = document.createElement("div");
    text.textContent = message;
    el.appendChild(bar);
    el.appendChild(text);
    host.appendChild(el);
    var life = type === "error" ? 6500 : 4000;
    setTimeout(function () {
      el.classList.add("out");
      setTimeout(function () { el.remove(); }, 220);
    }, life);
  }

  function closeModal() {
    var root = modalRoot();
    if (root) root.innerHTML = "";
  }

  function syncClergy(scope) {
    $$("[data-clergy-form]", scope).forEach(function (form) {
      var picked = $("input[name=is_clergy]:checked", form);
      if (!picked) return;
      var on = picked.value === "true";
      $$("[data-when=clergy]", form).forEach(function (n) { n.hidden = !on; });
      $$("[data-when=lay]", form).forEach(function (n) { n.hidden = on; });
    });
  }

  function syncFill(scope) {
    $$("[data-fill]", scope).forEach(function (btn) {
      var input = $(btn.getAttribute("data-fill"));
      if (!input) return;
      var same = input.value.trim().toLowerCase() === btn.getAttribute("data-value").toLowerCase();
      btn.classList.toggle("is-on", same);
    });
  }

  function setNewRole(form, open) {
    var box = $("#new-role-box", form), chip = $("[data-new-role]", form);
    if (!box) return;
    box.hidden = !open;
    if (chip) chip.classList.toggle("is-on", open);
    var name = $("input[name=new_role_name]", box);
    if (open) {
      $$("input[name=role]:not([disabled])", form).forEach(function (r) { r.checked = false; });
      if (name) name.focus();
    } else if (name) {
      name.value = "";
    }
  }

  function setConnection() {
    var online = navigator.onLine;
    document.documentElement.classList.toggle("is-offline", !online);
    $$("[data-conn-label]").forEach(function (n) { n.textContent = online ? "Online" : "Offline"; });
  }

  function purgeCaches() {
    if (navigator.serviceWorker && navigator.serviceWorker.controller) {
      navigator.serviceWorker.controller.postMessage("purge");
    }
    if (window.caches) {
      caches.keys().then(function (keys) { keys.forEach(function (k) { caches.delete(k); }); });
    }
  }

  function updateRules(form) {
    var p1 = $("[name=new_password1]", form), p2 = $("[name=new_password2]", form);
    if (!p1) return;
    var v = p1.value;
    var checks = { len: v.length >= 8, num: v.length > 0 && !/^\d+$/.test(v), match: v.length > 0 && v === p2.value };
    Object.keys(checks).forEach(function (k) {
      var li = $("[data-rule=" + k + "]", form);
      if (li) li.classList.toggle("ok", checks[k]);
    });
  }

  document.addEventListener("input", function (e) {
    var form = e.target.closest && e.target.closest("[data-password-rules]");
    if (form) updateRules(form);
  });

  body.addEventListener("toast", function (e) { toast(e.detail.message, e.detail.type); });
  body.addEventListener("closeModal", closeModal);

  body.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "modal-root") {
      syncClergy(e.target);
      syncFill(e.target);
      var first = $("input:not([type=hidden]):not([type=checkbox]):not([disabled]), select:not([disabled])", e.target);
      if (first) first.focus();
    }
  });
  body.addEventListener("htmx:responseError", function () { toast("Something went wrong. Try again.", "error"); });
  body.addEventListener("htmx:sendError", function () { toast("No connection. Check your network and try again.", "error"); });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && modalRoot() && modalRoot().firstElementChild) closeModal();
  });

  document.addEventListener("change", function (e) {
    if (e.target.name === "is_clergy") syncClergy(e.target.closest("form") || document);
    if (e.target.name === "role") setNewRole(e.target.closest("form"), false);
  });

  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[name=position]")) syncFill(document);
  });

  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t.classList && t.classList.contains("modal-backdrop")) return closeModal();
    if (t.closest("[data-close]")) return closeModal();

    var menu = t.closest("[data-menu]");
    if (menu) {
      var side = $("#sidebar"), scrim = $(".scrim");
      var open = !side.classList.contains("open");
      side.classList.toggle("open", open);
      scrim.classList.toggle("show", open);
      return;
    }
    if (t.closest(".nav a")) {
      var s = $("#sidebar");
      if (s) s.classList.remove("open");
      var sc = $(".scrim");
      if (sc) sc.classList.remove("show");
    }

    var fill = t.closest("[data-fill]");
    if (fill) {
      var target = $(fill.getAttribute("data-fill"));
      if (target) {
        target.value = fill.getAttribute("data-value");
        target.dispatchEvent(new Event("input", { bubbles: true }));
        syncFill(document);
      }
      return;
    }

    var newRole = t.closest("[data-new-role]");
    if (newRole) {
      var f = newRole.closest("form"), box = $("#new-role-box", f);
      setNewRole(f, box.hidden);
      return;
    }

    var copy = t.closest("[data-copy]");
    if (copy) {
      var value = copy.getAttribute("data-copy");
      var done = function () { toast("Copied.", "success"); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(value).then(done);
      else {
        var tmp = document.createElement("textarea");
        tmp.value = value;
        document.body.appendChild(tmp);
        tmp.select();
        document.execCommand("copy");
        tmp.remove();
        done();
      }
      return;
    }

    var pass = t.closest("[data-toggle-pass]");
    if (pass) {
      var input = $("input", pass.parentElement);
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      pass.textContent = show ? "Hide" : "Show";
      return;
    }

    var rowToggle = t.closest("[data-row-toggle]");
    if (rowToggle) {
      var boxes = $$("input[type=checkbox]:not([disabled])", rowToggle.parentElement);
      var all = boxes.every(function (b) { return b.checked; });
      boxes.forEach(function (b) { b.checked = !all; });
    }
  });

  document.addEventListener("submit", function (e) {
    if (e.target.matches("[data-logout]")) purgeCaches();
  });

  window.addEventListener("online", function () { setConnection(); toast("Back online.", "success"); });
  window.addEventListener("offline", function () { setConnection(); toast("You are offline. Pages you opened before are still available.", "info"); });

  var flash = $("#flash-data");
  if (flash) {
    try { JSON.parse(flash.textContent).forEach(function (m) { toast(m.message, m.type); }); } catch (err) {}
  }

  setConnection();
  syncClergy(document);
  syncFill(document);

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("[data-theme-toggle]");
    if (!btn) return;
    var dark = document.documentElement.classList.toggle("dark");
    try { localStorage.setItem("ph-theme", dark ? "dark" : "light"); } catch (err) {}
  });
})();
