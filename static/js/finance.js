(function () {
  "use strict";

  var $ = function (selector, root) { return (root || document).querySelector(selector); };
  var $$ = function (selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); };

  function openModal(modal, trigger, focusTarget) {
    if (!modal) return;
    modal._finTrigger = trigger || null;
    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    if (focusTarget) {
      window.setTimeout(function () { focusTarget.focus(); }, 30);
    }
  }

  function closeModal(modal) {
    if (!modal) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
    if (!$(".fin-modal-backdrop.open")) document.body.style.overflow = "";
    var trigger = modal._finTrigger;
    modal._finTrigger = null;
    if (trigger && typeof trigger.focus === "function") trigger.focus();
  }

  async function submitAjaxForm(form, errorEl, fallbackMessage, onSuccess) {
    if (form._finBusy) return false;
    form._finBusy = true;
    if (errorEl) errorEl.textContent = "";
    var submit = form.querySelector('button[type="submit"]');
    var original = submit ? submit.innerHTML : "";
    if (submit) {
      submit.disabled = true;
      submit.classList.add("is-submitting");
      submit.setAttribute("aria-busy", "true");
    }
    try {
      var response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" }
      });
      var data = null;
      try { data = await response.json(); } catch (parseError) { data = null; }
      if (!response.ok || !data || data.error) {
        var fallback = response.redirected || response.status === 403
          ? "Your session may have expired. Refresh the page and try again."
          : fallbackMessage;
        if (errorEl) errorEl.textContent = (data && data.error) || fallback;
        return false;
      }
      onSuccess(data);
      form.reset();
      return true;
    } catch (error) {
      if (errorEl) errorEl.textContent = "No connection. Check your network and try again.";
      return false;
    } finally {
      form._finBusy = false;
      if (submit) {
        submit.disabled = false;
        submit.classList.remove("is-submitting");
        submit.removeAttribute("aria-busy");
        submit.innerHTML = original;
      }
    }
  }

  $$(".fin-modal-backdrop").forEach(function (modal) {
    modal.addEventListener("click", function (e) {
      if (e.target === modal) closeModal(modal);
    });
    $$("[data-modal-close]", modal).forEach(function (button) {
      button.addEventListener("click", function () { closeModal(modal); });
    });
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var modals = $$(".fin-modal-backdrop.open");
    if (!modals.length) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    closeModal(modals[modals.length - 1]);
  }, true);

  document.addEventListener("submit", function (e) {
    var form = e.target && e.target.closest ? e.target.closest("form[data-confirm]") : null;
    if (!form) return;
    if (!window.confirm(form.getAttribute("data-confirm"))) {
      e.preventDefault();
      e.stopPropagation();
    }
  }, true);

  document.addEventListener("click", function (e) {
    var printButton = e.target.closest ? e.target.closest("[data-print]") : null;
    if (printButton) {
      e.preventDefault();
      window.print();
    }
  });

  var filterModal = document.getElementById("transaction-filter-modal");
  if (filterModal) {
    $$("[data-filters-open]").forEach(function (button) {
      button.addEventListener("click", function () {
        openModal(filterModal, button, $('input[name="q"]', filterModal) || $("input:not([type=hidden]), select", filterModal));
      });
    });
  }

  var transactionForm = document.getElementById("transaction-form");
  var kindInput = document.getElementById("id_kind");
  var categorySelect = document.getElementById("id_category");
  if (transactionForm && kindInput) {
    var accountSelect = document.getElementById("id_account");
    var typeButtons = $$(".fin-type-btn", transactionForm);
    var typeHint = document.getElementById("fin-type-hint");
    var payeeLabel = $("[data-fin-payee-label]", transactionForm);
    var categoryField = categorySelect ? categorySelect.closest(".fin-field") : null;

    var congregantField = document.getElementById("congregant-field");
    var applyCongregant = function () {
      if (!congregantField || !categorySelect) return;
      var option = categorySelect.options[categorySelect.selectedIndex];
      congregantField.hidden = !(option && option.getAttribute("data-congregant") === "1");
    };
    if (categorySelect) categorySelect.addEventListener("change", applyCongregant);

    var applyKind = function (value) {
      value = value === "expense" ? "expense" : "income";
      kindInput.value = value;
      typeButtons.forEach(function (button) {
        button.setAttribute("aria-pressed", String(button.dataset.kind === value));
      });
      if (typeHint) {
        typeHint.textContent = value === "income"
          ? "Money received by the parish — a receipt."
          : "Money paid out by the parish — a payment.";
      }
      if (payeeLabel) payeeLabel.textContent = value === "income" ? "Received from" : "Paid to";
      if (!categorySelect) return;
      Array.prototype.forEach.call(categorySelect.options, function (option) {
        if (!option.value) return;
        var label = (option.textContent || "").trim().toLowerCase();
        var matches = label.indexOf(value + " \u00b7") === 0;
        option.hidden = !matches;
        option.disabled = !matches;
      });
      var selected = categorySelect.options[categorySelect.selectedIndex];
      if (selected && selected.hidden) categorySelect.value = "";
      applyCongregant();
    };

    typeButtons.forEach(function (button) {
      button.addEventListener("click", function () { applyKind(button.dataset.kind); });
    });
    applyKind(kindInput.value || "income");

    var quickModal = document.getElementById("category-modal");
    var quickForm = document.getElementById("quick-category-form");
    var openCategory = document.getElementById("open-category-modal");
    var quickKind = document.getElementById("quick-category-kind");
    var quickName = document.getElementById("quick-category-name");
    var quickError = document.getElementById("quick-category-error");

    if (quickModal && quickForm && openCategory) {
      openCategory.addEventListener("click", function () {
        quickForm.reset();
        if (quickKind) quickKind.value = kindInput.value || "income";
        if (quickError) quickError.textContent = "";
        openModal(quickModal, openCategory, quickName);
      });

      quickForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        await submitAjaxForm(quickForm, quickError, "Could not create the category. Please try again.", function (data) {
          if (categorySelect) {
            var existing = Array.prototype.find.call(categorySelect.options, function (option) {
              return option.value === String(data.id);
            });
            if (existing) existing.remove();
            var created = new Option(data.label, data.id, false, false);
            categorySelect.add(created);
            applyKind(data.kind || kindInput.value || "income");
            categorySelect.value = String(data.id);
          }
          closeModal(quickModal);
          document.body.dispatchEvent(new CustomEvent("toast", {
            detail: { message: "Category created and selected.", type: "success" }
          }));
          if (categorySelect) {
            categorySelect.focus({ preventScroll: true });
            if (categoryField && categoryField.scrollIntoView) {
              categoryField.scrollIntoView({ block: "nearest", behavior: "smooth" });
            }
          }
        });
      });
    }

    var accountModal = document.getElementById("account-modal");
    var quickAccountForm = document.getElementById("quick-account-form");
    var openAccountButtons = $$("[data-open-account-modal]");
    var quickAccountName = document.getElementById("quick-account-name");
    var quickAccountError = document.getElementById("quick-account-error");

    if (accountModal && quickAccountForm && openAccountButtons.length) {
      openAccountButtons.forEach(function (button) {
        button.addEventListener("click", function () {
          quickAccountForm.reset();
          if (quickAccountError) quickAccountError.textContent = "";
          openModal(accountModal, button, quickAccountName);
        });
      });

      quickAccountForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        await submitAjaxForm(quickAccountForm, quickAccountError, "Could not create the account. Please try again.", function (data) {
          if (accountSelect) {
            var existing = Array.prototype.find.call(accountSelect.options, function (option) {
              return option.value === String(data.id);
            });
            if (existing) existing.remove();
            var created = new Option(data.label, data.id, false, false);
            accountSelect.add(created);
            accountSelect.value = String(data.id);
          }
          var noAccountsAlert = document.getElementById("no-accounts-alert");
          if (noAccountsAlert) noAccountsAlert.hidden = true;
          closeModal(accountModal);
          document.body.dispatchEvent(new CustomEvent("toast", {
            detail: { message: "Account created and selected.", type: "success" }
          }));
          if (accountSelect) {
            accountSelect.focus({ preventScroll: true });
            var accountField = accountSelect.closest(".fin-field");
            if (accountField && accountField.scrollIntoView) {
              accountField.scrollIntoView({ block: "nearest", behavior: "smooth" });
            }
          }
        });
      });
    }
  }
})();
