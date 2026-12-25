(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var body = document.body;
  var modalRoot = function () { return $("#modal-root"); };
  var loader = function () { return $("#page-loader"); };
  var loaderDelay = null;
  function showPageLoader() {
    var node = loader();
    if (!node) return;
    window.clearTimeout(loaderDelay);
    loaderDelay = window.setTimeout(function () {
      node.classList.add("is-visible");
      node.setAttribute("aria-hidden", "false");
    }, 90);
  }
  function hidePageLoader() {
    window.clearTimeout(loaderDelay);
    var node = loader();
    if (!node) return;
    node.classList.remove("is-visible");
    node.setAttribute("aria-hidden", "true");
  }

  function toast(message, type) {
    if (!message || !window.Swal) return;
    Swal.fire({
      toast: true, position: "bottom-end", title: message,
      icon: ["success", "error", "warning"].indexOf(type) > -1 ? type : "info",
      showConfirmButton: false, showCloseButton: type === "error",
      timer: type === "error" ? 6000 : 3000, timerProgressBar: true
    });
  }

  function ask(title, text, action) {
    return Swal.fire({
      title: title, text: text, icon: "warning", showCancelButton: true,
      confirmButtonText: action || "Confirm", reverseButtons: true, focusCancel: true
    }).then(function (r) { return r.isConfirmed; });
  }

  function confirmModal(root) {
    var box = $("[data-swal]", root);
    if (!box) return false;
    var button = $(".btn-danger", root), heading = $(".modal-head h2", root);
    var bold = $("b", box), title = bold ? bold.textContent : heading.textContent;
    var copy = $("p", box) || box;
    root.hidden = true;
    ask(title, copy.textContent.trim(), button.textContent.trim()).then(function (ok) {
      if (!ok) return closeModal();
      button.addEventListener("htmx:afterRequest", function (e) {
        if (!e.detail.successful || e.detail.xhr.status === 204) closeModal();
        else root.hidden = false;
      }, { once: true });
      button.click();
    });
    return true;
  }

  document.addEventListener("submit", function (e) {
    var form = e.target.closest && e.target.closest("form[data-confirm]");
    if (!form || !window.Swal) return;
    if (form.dataset.confirmed) { delete form.dataset.confirmed; return; }
    e.preventDefault();
    e.stopImmediatePropagation();
    var submitter = e.submitter;
    ask("Are you sure?", form.getAttribute("data-confirm")).then(function (ok) {
      if (!ok) return;
      form.dataset.confirmed = "1";
      form.requestSubmit(submitter);
    });
  }, true);

  function pickerInputs(root) { return $$('input[type=radio], input[type=checkbox]', root); }
  function syncPicker(root) {
    if (!root) return;
    var multi = root.getAttribute('data-mode') === 'multiple';
    var inputs = pickerInputs(root), values = $('[data-picker-values]', root), search = $('[data-picker-search]', root);
    if (!values || !search) return;
    values.innerHTML = '';
    var selected = inputs.filter(function (i) { return i.checked; });
    selected.forEach(function (input) {
      var label = input.closest('label'), text = label ? $('span', label).textContent.trim() : input.value;
      var token = document.createElement('span'); token.className = 'picker-token'; token.textContent = text;
      if (multi) {
        var remove = document.createElement('button'); remove.type = 'button'; remove.className = 'picker-token-remove'; remove.setAttribute('aria-label', 'Remove ' + text); remove.textContent = '×';
        remove.addEventListener('click', function () { input.checked = false; input.dispatchEvent(new Event('change', { bubbles: true })); });
        token.appendChild(remove);
      }
      values.appendChild(token);
    });
    if (!multi) search.value = selected.length ? (selected[0].closest('label').querySelector('span').textContent.trim()) : (document.activeElement === search ? search.value : '');
    if (multi && document.activeElement !== search) search.value = '';
    search.placeholder = multi ? (selected.length ? 'Add another…' : 'Search and select…') : (selected.length ? 'Change selection…' : 'Search and select…');
  }
  function openPicker(root) {
    var menu = $('[data-picker-menu]', root), search = $('[data-picker-search]', root);
    if (!menu) return;
    menu.hidden = false;
    root.classList.add('is-open');
    if (search && root.getAttribute('data-mode') === 'single') search.value = '';
    filterPicker(root);
  }
  function filterPicker(root) {
    var search = $('[data-picker-search]', root), opts = $$('[data-picker-option]', root), empty = $('[data-picker-empty]', root);
    var q = (search ? search.value : '').trim().toLocaleLowerCase(), count = 0;
    opts.forEach(function (option) {
      var match = option.textContent.toLocaleLowerCase().indexOf(q) !== -1;
      option.hidden = !match; if (match) count++;
    });
    if (empty) empty.hidden = count !== 0;
  }
  function initPickers(scope) {
    $$('[data-picker]', scope || document).forEach(function (root) { syncPicker(root); });
  }

  function closeLookup(root) {
    var menu = $('[data-lookup-menu]', root), search = $('[data-lookup-search]', root);
    if (menu) menu.hidden = true;
    root.classList.remove('is-open');
    if (search) search.setAttribute('aria-expanded', 'false');
  }
  function closeLookups(scope) {
    $$('[data-lookup].is-open', scope || document).forEach(closeLookup);
  }
  function initLookups(scope) {
    $$('[data-lookup]', scope || document).forEach(function (root) {
      if (root.dataset.lookupReady) return;
      root.dataset.lookupReady = '1';
      var hidden = $('[data-lookup-value]', root), search = $('[data-lookup-search]', root),
          menu = $('[data-lookup-menu]', root), results = $('[data-lookup-results]', root),
          empty = $('[data-lookup-empty]', root), more = $('[data-lookup-more]', root),
          selected = $('[data-lookup-selected]', root), label = $('[data-lookup-label]', root),
          avatar = $('[data-lookup-avatar]', root), metaNode = $('[data-lookup-meta]', root),
          control = $('[data-lookup-control]', root);
      if (!hidden || !search) return;
      var timer = null, controller = null, seq = 0, active = -1;
      function positionMenu() {
        if (!menu || menu.hidden || !control) return;
        var rect = control.getBoundingClientRect();
        var width = Math.max(rect.width, 260);
        var left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8));
        var below = rect.bottom + 6, above = rect.top - 6;
        var spaceBelow = window.innerHeight - below - 8, spaceAbove = above - 8;
        menu.style.position = 'fixed';
        menu.style.left = left + 'px';
        menu.style.width = width + 'px';
        menu.style.right = 'auto';
        if (spaceBelow < 190 && spaceAbove > spaceBelow) {
          menu.style.top = 'auto';
          menu.style.bottom = (window.innerHeight - rect.top + 6) + 'px';
          menu.style.maxHeight = Math.max(140, Math.min(300, spaceAbove)) + 'px';
        } else {
          menu.style.bottom = 'auto';
          menu.style.top = below + 'px';
          menu.style.maxHeight = Math.max(140, Math.min(300, spaceBelow)) + 'px';
        }
      }
      function openMenu() {
        if (!menu) return;
        menu.hidden = false;
        root.classList.add('is-open');
        search.setAttribute('aria-expanded', 'true');
        positionMenu();
      }
      function setSelected(id, name, meta, initials) {
        hidden.value = id || '';
        if (selected) {
          if (label) label.textContent = name || '';
          if (metaNode) metaNode.textContent = meta || '';
          if (avatar) avatar.textContent = initials || '';
          selected.hidden = !id;
        }
        search.value = '';
        search.placeholder = id ? 'Change…' : (root.getAttribute('data-lookup-placeholder') || 'Search congregants…');
        hidden.dispatchEvent(new Event('change', { bubbles: true }));
      }
      function options() { return $$('[data-lookup-option]', root).filter(function (o) { return !o.hidden; }); }
      function highlight(index) {
        var list = options();
        if (!list.length) { active = -1; return; }
        active = (index + list.length) % list.length;
        list.forEach(function (option, i) { option.classList.toggle('is-active', i === active); });
        var current = list[active];
        if (current && current.scrollIntoView) current.scrollIntoView({ block: 'nearest' });
      }
      function render(items, hasMore) {
        results.innerHTML = '';
        active = -1;
        items.forEach(function (item) {
          var option = document.createElement('button');
          option.type = 'button';
          option.className = 'lookup-option';
          option.setAttribute('role', 'option');
          option.setAttribute('data-lookup-option', '');
          option.dataset.id = item.id;
          option.dataset.name = item.name || item.label;
          option.dataset.meta = item.meta || '';
          option.dataset.initials = item.initials || '';
          var optionAvatar = document.createElement('span');
          optionAvatar.className = 'lookup-option-avatar';
          optionAvatar.textContent = item.initials || '';
          var text = document.createElement('span');
          text.className = 'lookup-option-text';
          var strong = document.createElement('b');
          strong.textContent = item.name || item.label;
          var small = document.createElement('small');
          small.textContent = item.meta || '';
          text.appendChild(strong);
          text.appendChild(small);
          var check = document.createElement('span');
          check.className = 'lookup-option-check';
          check.setAttribute('aria-hidden', 'true');
          check.textContent = '✓';
          option.appendChild(optionAvatar);
          option.appendChild(text);
          option.appendChild(check);
          if (String(hidden.value) === String(item.id)) option.classList.add('is-selected');
          results.appendChild(option);
        });
        if (empty) empty.hidden = items.length !== 0;
        if (more) more.hidden = !hasMore;
        openMenu();
      }
      function load(query) {
        var url = root.getAttribute('data-lookup-url');
        if (!url) return;
        var params = new URLSearchParams();
        params.set('q', query || '');
        var scope = root.getAttribute('data-lookup-scope');
        if (scope) params.set('scope', scope);
        var include = root.getAttribute('data-lookup-include');
        if (include) params.set('include', include);
        var mine = ++seq;
        if (controller) controller.abort();
        controller = window.AbortController ? new AbortController() : null;
        fetch(url + '?' + params.toString(), {
          credentials: 'same-origin',
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
          signal: controller ? controller.signal : undefined
        }).then(function (response) {
          return response.ok ? response.json() : { results: [], more: false };
        }).then(function (data) {
          if (mine !== seq) return;
          render(data.results || [], !!data.more);
        }).catch(function (err) {
          if (err && err.name === 'AbortError') return;
          render([], false);
        });
      }
      function choose(option) {
        if (!option) return;
        setSelected(option.dataset.id, option.dataset.name, option.dataset.meta, option.dataset.initials);
        closeLookup(root);
        search.blur();
      }
      function queueLoad() {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () { load(search.value.trim()); }, 180);
      }
      search.addEventListener('focus', function () { openMenu(); load(search.value.trim()); });
      search.addEventListener('input', function () { openMenu(); queueLoad(); });
      search.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown') { e.preventDefault(); highlight(active + 1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); highlight(active - 1); }
        else if (e.key === 'Enter' && active >= 0) { e.preventDefault(); choose(options()[active]); }
        else if (e.key === 'Escape') { closeLookup(root); search.blur(); }
      });
      root.addEventListener('click', function (e) {
        var option = e.target.closest && e.target.closest('[data-lookup-option]');
        if (option) { choose(option); return; }
        var clear = e.target.closest && e.target.closest('[data-lookup-clear]');
        if (clear) {
          e.preventDefault();
          setSelected('', '', '', '');
          search.focus();
          openMenu();
          load('');
          return;
        }
        if (control && control.contains(e.target) && e.target !== search) search.focus();
      });
      window.addEventListener('resize', function () { if (menu && !menu.hidden) positionMenu(); });
      document.addEventListener('scroll', function (e) {
        if (!menu || menu.hidden) return;
        if (e.target && e.target.closest && e.target.closest('[data-lookup-menu]')) return;
        closeLookup(root);
      }, true);
    });
  }

  var activeCamera = null;
  function stopCamera() {
    if (!activeCamera) return;
    try { activeCamera.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    if (activeCamera.sheet && activeCamera.sheet.parentNode) activeCamera.sheet.parentNode.removeChild(activeCamera.sheet);
    document.documentElement.classList.remove('camera-open');
    activeCamera = null;
  }

  // Shrinks big phone photos so uploads stay quick on mobile data. Falls back to the original file.
  function shrinkImage(file, done) {
    var isImage = (file.type || '').indexOf('image/') === 0;
    if (!isImage || file.type === 'image/gif' || file.size < 1.5 * 1024 * 1024 || !window.createImageBitmap) { done(file); return; }
    createImageBitmap(file).then(function (bmp) {
      var max = 2200, scale = Math.min(1, max / Math.max(bmp.width, bmp.height));
      var canvas = document.createElement('canvas');
      canvas.width = Math.round(bmp.width * scale); canvas.height = Math.round(bmp.height * scale);
      canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height);
      if (bmp.close) bmp.close();
      canvas.toBlob(function (blob) {
        if (!blob || blob.size >= file.size) { done(file); return; }
        var name = (file.name || 'certificate').replace(/\.[^.]+$/, '') + '.jpg';
        done(new File([blob], name, { type: 'image/jpeg', lastModified: Date.now() }));
      }, 'image/jpeg', 0.85);
    }).catch(function () { done(file); });
  }

  function initUploads(scope) {
    $$('[data-upload]', scope || document).forEach(function (root) {
      if (root.dataset.uploadReady) return;
      root.dataset.uploadReady = '1';
      var input = $('[data-upload-input]', root), cameraInput = $('[data-upload-camera-input]', root),
          cameraBtn = $('[data-upload-camera]', root), nameNode = $('[data-upload-name]', root),
          preview = $('[data-upload-preview]', root), drop = $('[data-upload-drop]', root),
          status = $('[data-upload-status]', root);
      if (!input) return;
      var objectUrl = null, maxBytes = 10 * 1024 * 1024;
      function say(msg) { if (!status) return; status.textContent = msg || ''; status.hidden = !msg; }
      function clearPreviewUrl() { if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; } }
      function showFile(file) {
        if (!preview) return;
        clearPreviewUrl();
        preview.innerHTML = '';
        if (!file) {
          preview.hidden = true;
          if (nameNode) nameNode.textContent = 'Drop the certificate here or choose a file';
          return;
        }
        if (nameNode) nameNode.textContent = file.name || 'Certificate selected';
        preview.hidden = false;
        var row = document.createElement('div');
        row.className = 'upload-file';
        var isPdf = (file.type === 'application/pdf') || /\.pdf$/i.test(file.name || '');
        var isImage = !isPdf && ((file.type || '').indexOf('image/') === 0 || /\.(jpe?g|png|webp|gif|heic|heif)$/i.test(file.name || ''));
        if (isImage) {
          objectUrl = URL.createObjectURL(file);
          var img = document.createElement('img');
          img.src = objectUrl;
          img.alt = 'Selected certificate preview';
          img.addEventListener('error', function () { img.replaceWith(Object.assign(document.createElement('span'), { className: 'upload-file-icon', textContent: 'IMG' })); });
          row.appendChild(img);
        } else {
          var badge = document.createElement('span');
          badge.className = 'upload-file-icon';
          badge.textContent = isPdf ? 'PDF' : 'FILE';
          row.appendChild(badge);
        }
        var meta = document.createElement('div');
        meta.className = 'upload-file-meta';
        var strong = document.createElement('b');
        strong.textContent = file.name || 'Certificate file';
        var small = document.createElement('small');
        var kb = file.size / 1024;
        small.textContent = (isPdf ? 'PDF document' : (isImage ? 'Image' : 'File')) + ' · ' + (kb >= 1024 ? (kb / 1024).toFixed(1) + ' MB' : Math.max(1, Math.round(kb)) + ' KB');
        meta.appendChild(strong);
        meta.appendChild(small);
        var remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'btn btn-ghost btn-sm';
        remove.textContent = 'Remove';
        remove.addEventListener('click', function () { input.value = ''; if (cameraInput) cameraInput.value = ''; say(''); showFile(null); });
        row.appendChild(meta);
        row.appendChild(remove);
        preview.appendChild(row);
      }
      // One file only ever goes into the real input, so the form posts exactly one certificate.
      function accept(file) {
        say('');
        if (!file) return;
        shrinkImage(file, function (final) {
          if (final.size > maxBytes) { input.value = ''; showFile(null); say('That file is larger than 10 MB. Choose a smaller one or retake the photo.'); return; }
          try {
            var transfer = new DataTransfer();
            transfer.items.add(final);
            input.files = transfer.files;
          } catch (err) { say('This browser could not attach the file. Use Choose file instead.'); return; }
          showFile(final);
        });
      }

      input.addEventListener('change', function () { if (input.files && input.files.length) accept(input.files[0]); });
      if (cameraInput) cameraInput.addEventListener('change', function () {
        if (cameraInput.files && cameraInput.files.length) accept(cameraInput.files[0]);
        cameraInput.value = '';
      });

      function nativeCamera() { if (cameraInput) cameraInput.click(); }

      function openCamera() {
        say('');
        var canLive = navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.isSecureContext;
        if (!canLive) { nativeCamera(); return; }
        stopCamera();
        var sheet = document.createElement('div');
        sheet.className = 'camera-sheet';
        sheet.setAttribute('role', 'dialog');
        sheet.setAttribute('aria-modal', 'true');
        sheet.setAttribute('aria-label', 'Take a photo of the certificate');
        sheet.innerHTML = '<div class="camera-stage"><video class="camera-video" autoplay playsinline muted></video>' +
          '<img class="camera-shot" alt="Captured certificate" hidden>' +
          '<p class="camera-msg" data-camera-msg>Starting camera…</p></div>' +
          '<div class="camera-bar"><button type="button" class="btn camera-btn-ghost" data-camera-cancel>Cancel</button>' +
          '<button type="button" class="camera-shutter" data-camera-snap aria-label="Capture photo" disabled></button>' +
          '<button type="button" class="btn camera-btn-ghost" data-camera-retake hidden>Retake</button>' +
          '<button type="button" class="btn btn-primary" data-camera-use hidden>Use photo</button></div>';
        document.body.appendChild(sheet);
        document.documentElement.classList.add('camera-open');
        var video = $('video', sheet), shot = $('.camera-shot', sheet), msg = $('[data-camera-msg]', sheet),
            snap = $('[data-camera-snap]', sheet), retake = $('[data-camera-retake]', sheet), use = $('[data-camera-use]', sheet);
        var captured = null;
        activeCamera = { sheet: sheet, stream: { getTracks: function () { return []; } } };
        $('[data-camera-cancel]', sheet).addEventListener('click', stopCamera);
        navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false })
          .then(function (stream) {
            if (!activeCamera || activeCamera.sheet !== sheet) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
            activeCamera.stream = stream;
            video.srcObject = stream;
            var p = video.play(); if (p && p.catch) p.catch(function () {});
            video.addEventListener('loadedmetadata', function () { msg.hidden = true; snap.disabled = false; });
          })
          .catch(function (err) {
            stopCamera();
            var blocked = err && (err.name === 'NotAllowedError' || err.name === 'SecurityError');
            if (blocked) say('Camera access is blocked. Allow the camera for this site in your browser settings, or use Choose file.');
            else if (err && err.name === 'NotFoundError') say('No camera found on this device. Use Choose file instead.');
            else nativeCamera();
          });
        snap.addEventListener('click', function () {
          var w = video.videoWidth, h = video.videoHeight;
          if (!w || !h) return;
          var scale = Math.min(1, 2200 / Math.max(w, h)), canvas = document.createElement('canvas');
          canvas.width = Math.round(w * scale); canvas.height = Math.round(h * scale);
          canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
          canvas.toBlob(function (blob) {
            if (!blob) return;
            captured = new File([blob], 'certificate-' + Date.now() + '.jpg', { type: 'image/jpeg', lastModified: Date.now() });
            shot.src = URL.createObjectURL(blob); shot.hidden = false; video.hidden = true;
            snap.hidden = true; retake.hidden = false; use.hidden = false;
          }, 'image/jpeg', 0.88);
        });
        retake.addEventListener('click', function () {
          captured = null; if (shot.src) URL.revokeObjectURL(shot.src); shot.hidden = true; video.hidden = false;
          snap.hidden = false; retake.hidden = true; use.hidden = true;
        });
        use.addEventListener('click', function () { var f = captured; stopCamera(); accept(f); });
      }
      if (cameraBtn) cameraBtn.addEventListener('click', openCamera);

      if (drop) {
        ['dragenter', 'dragover'].forEach(function (name) {
          drop.addEventListener(name, function (e) { e.preventDefault(); e.stopPropagation(); drop.classList.add('is-dragging'); });
        });
        ['dragleave', 'dragend'].forEach(function (name) {
          drop.addEventListener(name, function (e) { e.preventDefault(); e.stopPropagation(); drop.classList.remove('is-dragging'); });
        });
        drop.addEventListener('drop', function (e) {
          e.preventDefault(); e.stopPropagation(); drop.classList.remove('is-dragging');
          var files = e.dataTransfer && e.dataTransfer.files;
          if (files && files.length) accept(files[0]);
        });
        drop.addEventListener('click', function (e) {
          if (e.target.closest && e.target.closest('button, label, a')) return;
          input.click();
        });
      }
    });
  }

  function closeModal() {
    var root = modalRoot();
    stopCamera();
    if (root) { root.innerHTML = ""; root.hidden = false; }
  }

  function syncClergy(scope) {
    $$("[data-clergy-form]", scope).forEach(function (form) {
      var picked = $("input[name=user_type]:checked", form);
      if (!picked) return;
      var on = picked.value === "clergy";
      $$("[data-when=clergy]", form).forEach(function (n) { n.hidden = !on; });
      $$("[data-when=position]", form).forEach(function (n) { n.hidden = on; });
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

  function syncSurname(scope) {
    $$("[data-members-form]", scope).forEach(function (form) {
      var name = $("input[name=name]", form);
      if (!name) return;
      var fallback = name.value.trim() || "Same as family";
      $$("[data-member] input[name$=-last_name]", form).forEach(function (i) { i.placeholder = fallback; });
    });
  }

  var activeMemberCard = null;
  var activeMemberSnapshot = null;
  var memberFieldsPlaceholder = null;

  function memberFieldValues(fields) {
    return $$('input, select, textarea', fields).map(function (field) {
      return { name: field.name, type: field.type, value: field.value, checked: !!field.checked };
    });
  }
  function restoreMemberValues(fields, values) {
    values.forEach(function (saved) {
      var field = $$('input, select, textarea', fields).find(function (item) { return item.name === saved.name && item.type === saved.type && (item.type !== 'radio' && item.type !== 'checkbox' || item.value === saved.value); });
      if (!field) return;
      if (field.type === 'checkbox' || field.type === 'radio') field.checked = saved.checked;
      else field.value = saved.value;
    });
  }
  function updateMemberSummary(card) {
    var fields = $('[data-member-fields]', card);
    if (!fields) return;
    var first = $('input[name$="-first_name"]', fields), last = $('input[name$="-last_name"]', fields);
    var relationship = $('input[name$="-relationship"]:checked', fields);
    var gender = $('input[name$="-gender"]:checked', fields);
    var name = [first && first.value.trim(), last && last.value.trim()].filter(Boolean).join(' ');
    var roleLabels = { head: 'Head of family', spouse: 'Spouse', child: 'Child', relative: 'Relative' };
    var genderLabels = { M: 'Male', F: 'Female' };
    var meta = [relationship ? (roleLabels[relationship.value] || relationship.value) : '', gender ? (genderLabels[gender.value] || '') : ''].filter(Boolean).join(' · ');
    var nameNode = $('[data-member-name]', card), metaNode = $('[data-member-meta]', card);
    if (nameNode) nameNode.textContent = name || 'New family member';
    if (metaNode) metaNode.textContent = meta || 'Details not entered yet';
  }
  function finishMemberEditor(save) {
    if (!activeMemberCard) return;
    var card = activeMemberCard, form = card.closest('form'), fields = $('[data-member-fields]', card);
    var removeCard = false;
    if (save) {
      var first = $('input[name$="-first_name"]', fields);
      if (!first || !first.value.trim()) {
        toast('Enter the member’s first name before adding them.', 'error');
        if (first) first.focus();
        return;
      }
    } else {
      restoreMemberValues(fields, activeMemberSnapshot || []);
      removeCard = card.dataset.memberNew === 'true' && !($('input[name$="-first_name"]', fields).value || '').trim();
    }
    if (memberFieldsPlaceholder && memberFieldsPlaceholder.parentNode) {
      memberFieldsPlaceholder.parentNode.insertBefore(fields, memberFieldsPlaceholder);
      memberFieldsPlaceholder.remove();
    }
    fields.hidden = true;
    if (!removeCard) updateMemberSummary(card);
    var editor = form && $('[data-member-editor]', form);
    if (editor) editor.hidden = true;
    activeMemberCard = null;
    activeMemberSnapshot = null;
    memberFieldsPlaceholder = null;
    if (removeCard) card.remove();
    if (form) updateMemberCount(form);
  }
  function updateMemberCount(form) {
    var count = $$('[data-member]', form).filter(function (card) { return !card.hidden && !($('input[name$="-DELETE"]', card) || {}).checked; }).length;
    var node = $('[data-member-count]', form);
    if (node) node.textContent = count + ' added';
  }
  function openMemberEditor(card) {
    var form = card.closest('form'), fields = $('[data-member-fields]', card), editor = $('[data-member-editor]', form);
    if (!fields || !editor) return;
    if (activeMemberCard) finishMemberEditor(false);
    activeMemberCard = card;
    activeMemberSnapshot = memberFieldValues(fields);
    memberFieldsPlaceholder = document.createComment('member-fields');
    fields.parentNode.insertBefore(memberFieldsPlaceholder, fields);
    fields.hidden = false;
    $('[data-member-editor-body]', editor).appendChild(fields);
    initPickers(fields);
    editor.hidden = false;
    var first = $('input[name$="-first_name"]', fields);
    if (first) first.focus();
  }

  function closeAddBox(form, radioName) {
    var chip = $("[data-clear='" + radioName + "']", form);
    if (!chip) return;
    var box = $(chip.getAttribute("data-add-toggle"), form);
    if (box && !box.hidden) {
      box.hidden = true;
      $$("input", box).forEach(function (i) { i.value = ""; });
    }
    chip.classList.remove("is-on");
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

  body.addEventListener("htmx:beforeRequest", showPageLoader);
  body.addEventListener("htmx:afterRequest", hidePageLoader);
  body.addEventListener("htmx:responseError", hidePageLoader);
  body.addEventListener("htmx:sendError", hidePageLoader);
  body.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "modal-root") {
      e.target.hidden = false;
      if (confirmModal(e.target)) return;
      syncClergy(e.target);
      initPickers(e.target);
      initLookups(e.target);
      initUploads(e.target);
      syncFill(e.target);
      syncSurname(e.target);
      $$('[data-members-form]', e.target).forEach(function (form) { $$('[data-member]', form).forEach(updateMemberSummary); updateMemberCount(form); var invalidMember = $('[data-member-fields] .err', form); if (invalidMember) openMemberEditor(invalidMember.closest('[data-member]')); });
      var first = $("input:not([type=hidden]):not([type=checkbox]):not([type=file]):not([disabled]), select:not([disabled])", e.target);
      if (first) first.focus();
    }
  });
  body.addEventListener("htmx:responseError", function () { toast("Something went wrong. Try again.", "error"); });
  body.addEventListener("htmx:sendError", function () { toast("No connection. Check your network and try again.", "error"); });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (window.Swal && Swal.isVisible() && !Swal.getPopup().classList.contains("swal2-toast")) return;
    if (activeCamera) { stopCamera(); return; }
    closeUserMenus();

    var openLookup = $('[data-lookup].is-open');
    if (openLookup) { closeLookup(openLookup); return; }

    // Close the top-most application modal first. Several screens (finance
    // quick-create and family-member editor) use nested, component-level
    // dialogs rather than the shared HTMX modal root.
    var financeModal = $(".fin-modal-backdrop.open");
    if (financeModal) {
      financeModal.classList.remove("open");
      financeModal.setAttribute("aria-hidden", "true");
      document.body.style.overflow = "";
      return;
    }
    var memberEditor = $("[data-member-editor]:not([hidden])");
    if (memberEditor) {
      var cancel = $("[data-member-cancel]", memberEditor);
      if (cancel) cancel.click();
      return;
    }
    if (modalRoot() && modalRoot().firstElementChild) closeModal();
  });

  document.addEventListener("change", function (e) {
    if (e.target.name === "user_type") syncClergy(e.target.closest("form") || document);
    if (e.target.name === "role") setNewRole(e.target.closest("form"), false);
    if (e.target.type === "radio" && e.target.closest("form")) closeAddBox(e.target.closest("form"), e.target.name);
  });

  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[name=position]")) syncFill(document);
    if (e.target.matches && e.target.matches("[data-members-form] input[name=name]")) syncSurname(e.target.closest("form"));
  });

  function closeUserMenus() {
    $$("[data-usermenu] .pop").forEach(function (p) { p.hidden = true; });
    $$("[data-user-toggle]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
  }

  document.addEventListener("focusin", function (e) {
    var search = e.target.closest && e.target.closest('[data-picker-search]');
    if (search) openPicker(search.closest('[data-picker]'));
  });
  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches('[data-picker-search]')) filterPicker(e.target.closest('[data-picker]'));
  });
  document.addEventListener("change", function (e) {
    var root = e.target.closest && e.target.closest('[data-picker]');
    if (root && e.target.matches('input[type=radio], input[type=checkbox]')) {
      syncPicker(root);
      if (root.getAttribute('data-mode') === 'single') {
        var menu = $('[data-picker-menu]', root); if (menu) menu.hidden = true;
        root.classList.remove('is-open');
      }
    }
  });
  document.addEventListener("click", function (e) {
    var t = e.target;
    var navigationLink = t.closest && t.closest("a[href]");
    if (navigationLink && !e.defaultPrevented && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey &&
        (!navigationLink.target || navigationLink.target === "_self") && !navigationLink.hasAttribute("download")) {
      var destination = navigationLink.getAttribute("href") || "";
      if (destination && destination.charAt(0) !== "#" && !/^javascript:/i.test(destination) &&
          navigationLink.getAttribute("aria-disabled") !== "true") showPageLoader();
    }
    var pickerControl = t.closest && t.closest('[data-picker-control]');
    if (pickerControl) { openPicker(pickerControl.closest('[data-picker]')); return; }
    if (!t.closest || !t.closest('[data-picker]')) {
      $$('[data-picker].is-open').forEach(function (root) {
        var menu = $('[data-picker-menu]', root); if (menu) menu.hidden = true;
        root.classList.remove('is-open'); syncPicker(root);
      });
    }
    if (!t.closest || !t.closest('[data-lookup]')) closeLookups();
    var utoggle = t.closest("[data-user-toggle]");
    if (utoggle) {
      var pop = $(".pop", utoggle.parentElement), open = pop.hidden;
      closeUserMenus();
      pop.hidden = !open;
      utoggle.setAttribute("aria-expanded", open ? "true" : "false");
      return;
    }
    if (!t.closest("[data-usermenu]") || t.closest(".pop a, .pop [data-theme-toggle]")) closeUserMenus();
    if (t.classList && t.classList.contains("modal-backdrop")) return closeModal();
    if (t.classList && t.classList.contains("member-editor-backdrop")) {
      var memberCancel = $("[data-member-cancel]", t);
      if (memberCancel) memberCancel.click();
      return;
    }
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

    var addToggle = t.closest("[data-add-toggle]");
    if (addToggle) {
      var af = addToggle.closest("form"), abox = $(addToggle.getAttribute("data-add-toggle"), af);
      var radioName = addToggle.getAttribute("data-clear");
      var opening = abox.hidden;
      if (opening) {
        abox.hidden = false;
        addToggle.classList.add("is-on");
        $$("input[name=" + radioName + "]", af).forEach(function (r) { r.checked = false; });
        var firstInput = $("input", abox);
        if (firstInput) firstInput.focus();
      } else {
        closeAddBox(af, radioName);
        var none = $("input[name=" + radioName + "][value='']", af);
        if (none) none.checked = true;
      }
      return;
    }

    var addMember = t.closest("[data-add-member]");
    if (addMember) {
      var mf = addMember.closest("form"), tpl = $("template[data-member-template]", mf);
      var list = $("[data-member-list]", mf), total = $("input[name$=TOTAL_FORMS]", mf);
      var idx = parseInt(total.value, 10), holder = document.createElement("div");
      holder.innerHTML = tpl.innerHTML.replace(/__prefix__/g, idx).trim();
      var card = holder.firstElementChild;
      card.dataset.memberNew = 'true';
      list.appendChild(card);
      total.value = idx + 1;
      var taken = $$("[data-member] input[name$=-relationship]:checked", list).map(function (r) { return r.value; });
      var pick = taken.indexOf("head") < 0 ? "head" : taken.indexOf("spouse") < 0 ? "spouse" : "child";
      var radio = $("input[name$=-relationship][value=" + pick + "]", card);
      if (radio) radio.checked = true;
      syncSurname(mf);
      openMemberEditor(card);
      return;
    }

    var editMember = t.closest("[data-member-edit]");
    if (editMember) { openMemberEditor(editMember.closest('[data-member]')); return; }
    var saveMember = t.closest("[data-member-save]");
    if (saveMember) { finishMemberEditor(true); return; }
    var cancelMember = t.closest("[data-member-cancel]");
    if (cancelMember) { finishMemberEditor(false); return; }
    var removeMember = t.closest("[data-remove-member]");
    if (removeMember) {
      var mc = removeMember.closest("[data-member]"), memberForm = mc.closest('form');
      var mid = $("input[name$=-id]", mc), del = $("input[name$=-DELETE]", mc);
      if (mid && mid.value && del) { del.checked = true; mc.hidden = true; } else { mc.remove(); }
      if (memberForm) updateMemberCount(memberForm);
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
    var form = e.target;
    if (form.matches("[data-logout]")) purgeCaches();
    if (form.matches('[data-members-form]') && activeMemberCard) {
      e.preventDefault();
      toast('Save or cancel the member currently being edited first.', 'info');
      return;
    }
    if (!e.defaultPrevented) {
      showPageLoader();
      var submit = form.querySelector('button[type="submit"], input[type="submit"]');
      if (submit) { submit.classList.add('is-submitting'); submit.setAttribute('aria-busy', 'true'); }
    }
  });
  body.addEventListener('htmx:afterRequest', function (e) {
    var trigger = e.detail && e.detail.requestConfig && e.detail.requestConfig.elt;
    var form = trigger && (trigger.matches && trigger.matches('form') ? trigger : trigger.closest && trigger.closest('form'));
    var submit = form && form.querySelector('button[type="submit"], input[type="submit"]');
    if (submit) { submit.classList.remove('is-submitting'); submit.removeAttribute('aria-busy'); }
  });
  window.addEventListener("pageshow", hidePageLoader);
  window.addEventListener("pagehide", hidePageLoader);

  window.addEventListener("online", function () { setConnection(); toast("Back online.", "success"); });
  window.addEventListener("offline", function () { setConnection(); toast("You are offline. Pages you opened before are still available.", "info"); });

  var flash = $("#flash-data");
  if (flash) {
    try { JSON.parse(flash.textContent).forEach(function (m) { toast(m.message, m.type); }); } catch (err) {}
  }

  setConnection();
  syncClergy(document);
  initPickers(document);
  initLookups(document);
  initUploads(document);
  syncFill(document);
  $$('[data-members-form]').forEach(function (form) { $$('[data-member]', form).forEach(updateMemberSummary); updateMemberCount(form); });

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
  document.addEventListener("change", function (e) {
    var sel = e.target;
    if (!sel.matches || !sel.matches('select[name="security"]')) return;
    var port = sel.form && sel.form.elements.port;
    var defaults = { tls: "587", ssl: "465", none: "25" };
    if (port && Object.keys(defaults).some(function (k) { return defaults[k] === port.value; })) port.value = defaults[sel.value];
  });
})();

/* Guild advisors only apply to youth guilds */
(function () {
  function sync() {
    var age = document.querySelector("#modal-root #id_age_group, main #id_age_group");
    var input = age && age.form.querySelector("[name=advisors]");
    if (input) input.closest("[data-picker]").hidden = age.value !== "youth";
  }
  document.addEventListener("change", function (e) { if (e.target.id === "id_age_group") sync(); });
  document.addEventListener("htmx:afterSwap", sync);
  sync();
})();
