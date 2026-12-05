
    const PAGE_TITLES = {
      'dashboard': 'Dashboard',
      'applicants': 'All Applicants',
      'interviews': 'Interviews',
      'reports': 'Reports',
      'api': 'API & Webhooks',
      'gmail': 'Gmail Connector',
      'embed': 'Embed Forms',
      'settings': 'Settings'
    };

    // Populated dynamically from /api/v1/dashboard/api-key
    let API_KEYS = {
      dash: { masked: 'Loading…', real: '', shown: false },
      api1: { masked: 'Loading…', real: '', shown: false },
      api2: { masked: '—',        real: '', shown: false }
    };

    let activeNavId = 'dashboard';

    /* ── PAGE SWITCHING ─────────────────────────────────────────── */
    function showPage(pageId, settingsTabOrNav, maybeNav) {
      // Support: showPage('api') | showPage('settings','billing') | showPage('settings','billing','billing')
      // Also: showPage('embed', null, 'embed') from HTML helpers
      let settingsTab = null;
      let navId = pageId;
      if (typeof settingsTabOrNav === 'string') {
        if (pageId === 'settings') {
          settingsTab = settingsTabOrNav;
          navId = maybeNav || settingsTabOrNav || 'settings';
        } else {
          navId = settingsTabOrNav || pageId;
        }
      } else if (settingsTabOrNav && typeof settingsTabOrNav === 'object') {
        settingsTab = settingsTabOrNav.settingsTab || null;
        navId = settingsTabOrNav.nav || pageId;
      }
      if (maybeNav) navId = maybeNav;

      const target = document.getElementById('page-' + pageId);
      if (!target) {
        console.warn('[NeuralHire] Unknown page:', pageId);
        return;
      }
      // Only top-level dashboard pages (avoid nested/broken markup side-effects)
      document.querySelectorAll('.content > .page').forEach(p => {
        p.style.display = 'none';
        p.classList.remove('active');
      });
      target.style.display = 'flex';
      target.classList.add('active');

      const titleEl = document.getElementById('topbarTitle');
      if (titleEl) {
        const navTitles = {
          billing: 'Billing', settings: 'Settings',
          applicants: 'All Applicants', reports: 'Reports',
          gmail: 'Gmail Connector', embed: 'Embed Forms'
        };
        titleEl.textContent = navTitles[navId] || PAGE_TITLES[pageId] || pageId;
      }

      // Highlight ONLY the clicked nav item (unique data-nav)
      activeNavId = navId;
      document.querySelectorAll('.nav-item[data-nav]').forEach(item => {
        item.classList.toggle('nav-active', item.dataset.nav === navId);
      });

      if (pageId === 'settings') {
        const tab = settingsTab || 'profile';
        const tabEl = document.querySelector('.stab[data-stab="' + tab + '"]')
          || document.querySelector('.stab');
        showSettingsTab(tab, tabEl);
        if (typeof loadNotificationPrefs === 'function') loadNotificationPrefs();
      }
      if (pageId === 'embed' && typeof refreshEmbedCode === 'function') refreshEmbedCode();
      closeSidebar();
    }
    /* ââ SETTINGS SUB-TABS ââââââââââââââââââââââââââââââââ */
    function showSettingsTab(tab, el) {
      const allowed = ['profile', 'notifications', 'billing'];
      const safeTab = allowed.includes(tab) ? tab : 'profile';
      document.querySelectorAll('.settings-panel').forEach(p => p.classList.remove('active'));
      const panel = document.getElementById('stab-' + safeTab);
      if (panel) panel.classList.add('active');
      document.querySelectorAll('.stab').forEach(t => t.classList.remove('active'));
      const activeEl = el || document.querySelector('.stab[data-stab="' + safeTab + '"]');
      if (activeEl) activeEl.classList.add('active');
    }

    /* ââ SIDEBAR MOBILE âââââââââââââââââââââââââââââââââââ */
    function toggleSidebar() {
      const sb = document.getElementById('sidebar');
      const ov = document.getElementById('mobileOverlay');
      if (sb) sb.classList.toggle('open');
      if (ov) ov.classList.toggle('open');
    }
    function closeSidebar() {
      const sb = document.getElementById('sidebar');
      const ov = document.getElementById('mobileOverlay');
      if (sb) sb.classList.remove('open');
      if (ov) ov.classList.remove('open');
    }

    // Expose for inline onclick handlers in the HTML template
    window.showPage = showPage;
    window.showSettingsTab = showSettingsTab;
    window.toggleSidebar = toggleSidebar;
    window.closeSidebar = closeSidebar;

    /* ââ API KEY REVEAL âââââââââââââââââââââââââââââââââââ */
    function toggleApiKey(id) {
      const k = API_KEYS[id];
      if (!k) return;
      k.shown = !k.shown;
      const ids = { dash: 'dashApiKey', api1: 'apiKey1', api2: 'apiKey2' };
      const inp = document.getElementById(ids[id]);
      if (inp) inp.value = k.shown ? k.real : k.masked;
    }
    function toggleWHSecret() {
      const inp = document.getElementById('whSecret');
      inp.type = inp.type === 'password' ? 'text' : 'password';
    }
    function regenWhSecret() {
      if (!confirm('Regenerate webhook secret? Old signatures will stop validating.')) return;
      const inp = document.getElementById('whSecret');
      inp.value = 'whs_new_' + Math.random().toString(36).substr(2, 16);
      showToast('Webhook secret regenerated!');
    }

    /* ââ COPY TO CLIPBOARD ââââââââââââââââââââââââââââââââ */
    function copyText(text) {
      navigator.clipboard.writeText(text).then(() => showToast('Copied to clipboard!')).catch(() => showToast('Copy failed'));
    }

    /* ââ REGEN API KEY ââââââââââââââââââââââââââââââââââââ */
    function regenKey() {
      if (!confirm('Regenerate API key? The old key will stop working immediately.')) return;
      const newKey = 'nh_live_sk_' + Math.random().toString(36).substr(2, 12);
      API_KEYS.dash.real = newKey;
      API_KEYS.dash.shown = false;
      const inp = document.getElementById('dashApiKey');
      if (inp) inp.value = newKey.replace(/./g, 'â¢').slice(0, -4) + newKey.slice(-4);
      showToast('API key regenerated!');
    }

    /* ââ TOAST ââââââââââââââââââââââââââââââââââââââââââââ */
    let toastTimer;
    function showToast(msg) {
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.classList.add('show');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => t.classList.remove('show'), 2500);
    }

    /* ââ DASHBOARD TABLE FILTER âââââââââââââââââââââââââââ */
    function filterDash(btn, status) {
      document.querySelectorAll('#dashTable .ftab, .filter-tabs .ftab').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('#dashTable tbody tr').forEach(row => {
        row.style.display = (status === 'all' || row.dataset.status === status) ? '' : 'none';
      });
    }

    /* ââ INTERVIEWS TABLE FILTER ââââââââââââââââââââââââââ */
    function filterInt(btn, status) {
      document.querySelectorAll('#page-interviews .filter-tabs .ftab').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('#intTable tbody tr').forEach(row => {
        row.style.display = (status === 'all' || row.dataset.status === status) ? '' : 'none';
      });
    }

    /* ââ INTERVIEWS SEARCH ââââââââââââââââââââââââââââââââ */
    function searchInt(q) {
      const val = q.toLowerCase();
      document.querySelectorAll('#intTable tbody tr').forEach(row => {
        const name = row.dataset.name || '';
        row.style.display = name.includes(val) ? '' : 'none';
      });
    }

    /* ── TEST WEBHOOK ───────────────────────────────────────────── */
    function sendTestWebhook() {
      const r = document.getElementById('webhookResponse');
      if (!r) return;
      r.innerHTML = '<span style="color:var(--text-dim)">Sending…</span>';
      setTimeout(() => {
        r.innerHTML = '<span class="syn-str">HTTP 200 OK</span>';
        showToast('Test webhook sent!');
      }, 900);
    }

    /* ── TAG EMAIL ──────────────────────────────────────────────── */
    function addTag(e) {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const inp = document.getElementById('tagInput');
      const wrap = document.getElementById('tagWrap');
      if (!inp || !wrap) return;
      const val = inp.value.trim().toLowerCase();
      if (!val || !val.includes('@')) {
        showToast('Enter a valid email');
        return;
      }
      const existing = Array.from(wrap.querySelectorAll('.email-tag')).map(t =>
        (t.dataset.email || t.textContent || '').replace(/×/g, '').trim().toLowerCase()
      );
      if (existing.includes(val)) {
        showToast('Email already added');
        return;
      }
      const tag = document.createElement('div');
      tag.className = 'email-tag';
      tag.dataset.email = val;
      tag.innerHTML = val + ' <button type="button" class="tag-remove" onclick="removeTag(this)">×</button>';
      wrap.insertBefore(tag, inp);
      inp.value = '';
    }
    function removeTag(btn) {
      if (btn && btn.parentElement) btn.parentElement.remove();
    }

    function notifStorageKey() {
      return 'nh_notif_prefs_' + (localStorage.getItem('nh_email') || 'default');
    }

    function getRecipientEmails() {
      return Array.from(document.querySelectorAll('#tagWrap .email-tag'))
        .map(t => (t.dataset.email || '').trim().toLowerCase())
        .filter(Boolean);
    }

    function loadNotificationPrefs() {
      let prefs = null;
      try { prefs = JSON.parse(localStorage.getItem(notifStorageKey()) || 'null'); } catch (_) {}
      const defaults = {
        new_applicant: true,
        interview_done: true,
        daily_digest: false,
        recipients: []
      };
      prefs = Object.assign({}, defaults, prefs || {});
      const setChecked = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.checked = !!val;
      };
      setChecked('notif-new-applicant', prefs.new_applicant);
      setChecked('notif-interview-done', prefs.interview_done);
      setChecked('notif-daily-digest', prefs.daily_digest);

      const wrap = document.getElementById('tagWrap');
      const inp = document.getElementById('tagInput');
      if (wrap && inp) {
        wrap.querySelectorAll('.email-tag').forEach(t => t.remove());
        (prefs.recipients || []).forEach(email => {
          const tag = document.createElement('div');
          tag.className = 'email-tag';
          tag.dataset.email = email;
          tag.innerHTML = email + ' <button type="button" class="tag-remove" onclick="removeTag(this)">×</button>';
          wrap.insertBefore(tag, inp);
        });
      }
    }

    function saveNotificationPrefs() {
      const prefs = {
        new_applicant: !!(document.getElementById('notif-new-applicant') || {}).checked,
        interview_done: !!(document.getElementById('notif-interview-done') || {}).checked,
        daily_digest: !!(document.getElementById('notif-daily-digest') || {}).checked,
        recipients: getRecipientEmails()
      };
      localStorage.setItem(notifStorageKey(), JSON.stringify(prefs));
      showToast('Notification preferences saved');
    }

    async function saveCompanyProfile() {
      const payload = {
        company_name: ((document.getElementById('profile-company-name') || {}).value || '').trim(),
        industry: ((document.getElementById('profile-industry') || {}).value || '').trim() || null,
        website: ((document.getElementById('profile-website') || {}).value || '').trim() || null,
        company_size: ((document.getElementById('profile-company-size') || {}).value || '').trim() || null,
        country: ((document.getElementById('profile-country') || {}).value || '').trim() || null
      };
      if (!payload.company_name) {
        showToast('Company name is required');
        return;
      }
      try {
        const res = await fetch('/api/v1/dashboard/profile', {
          method: 'PUT',
          headers: authTokenHeaders(),
          body: JSON.stringify(payload)
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Save failed');
        localStorage.setItem('nh_company', payload.company_name);
        const email = localStorage.getItem('nh_email') || '';
        const initials = payload.company_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
        const setText = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
        setText('sidebar-company-name', payload.company_name);
        setText('sidebar-avatar', initials || 'NH');
        setText('footer-avatar', initials || 'NH');
        setText('footer-email', email);
        showToast('Profile saved');
      } catch (err) {
        showToast(err.message || 'Profile save failed');
      }
    }

    /* ââ INIT ââââââââââââââââââââââââââââââââââââââââââââââ */
    let embedCustomFields = [];

    function authTokenHeaders() {
      const token = localStorage.getItem('nh_token');
      return { 'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json' };
    }

    async function connectGmail() {
      const name = (document.getElementById('gmail-name') || {}).value || '';
      const email = (document.getElementById('gmail-email') || {}).value || '';
      const password = (document.getElementById('gmail-app-password') || {}).value || '';
      const resultEl = document.getElementById('gmail-test-result');
      if (!name.trim() || !email.trim() || !password.trim()) {
        showToast('Enter Gmail name, email, and app password');
        return;
      }
      if (resultEl) resultEl.textContent = 'Connecting to Gmail IMAP…';
      try {
        const res = await fetch('/api/v1/dashboard/gmail/connect', {
          method: 'POST',
          headers: authTokenHeaders(),
          body: JSON.stringify({ gmail_name: name.trim(), gmail_email: email.trim(), app_password: password.trim() })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Connection failed');
        const badge = document.getElementById('gmail-status-badge');
        if (badge) { badge.textContent = 'Connected'; badge.className = 'badge badge-completed'; }
        if (resultEl) resultEl.textContent = data.message || 'Connected';
        showToast('Gmail connected');
      } catch (err) {
        const badge = document.getElementById('gmail-status-badge');
        if (badge) { badge.textContent = 'Not connected'; badge.className = 'badge badge-queued'; }
        if (resultEl) resultEl.textContent = err.message || 'Gmail connection failed';
        showToast(err.message || 'Gmail connection failed');
      }
    }

    async function testGmail() {
      const resultEl = document.getElementById('gmail-test-result');
      if (resultEl) resultEl.textContent = 'Testing Gmail inbox…';
      try {
        const res = await fetch('/api/v1/dashboard/gmail/test', { method: 'POST', headers: authTokenHeaders() });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Test failed');
        if (resultEl) resultEl.textContent = data.message || 'OK';
        showToast('Gmail test passed');
      } catch (err) {
        if (resultEl) resultEl.textContent = err.message || 'Test failed';
        showToast(err.message || 'Gmail test failed');
      }
    }

    async function loadGmailStatus() {
      try {
        const res = await fetch('/api/v1/dashboard/gmail', { headers: authTokenHeaders() });
        if (!res.ok) return;
        const data = await res.json();
        const nameEl = document.getElementById('gmail-name');
        const emailEl = document.getElementById('gmail-email');
        if (nameEl && data.gmail_name) nameEl.value = data.gmail_name;
        if (emailEl && data.gmail_email) emailEl.value = data.gmail_email;
        const badge = document.getElementById('gmail-status-badge');
        if (badge) {
          badge.textContent = data.connected ? 'Connected' : 'Not connected';
          badge.className = data.connected ? 'badge badge-completed' : 'badge badge-queued';
        }
        const resultEl = document.getElementById('gmail-test-result');
        if (resultEl && data.connected) {
          resultEl.textContent = 'Previously connected as ' + (data.gmail_email || '') +
            (data.last_checked_at ? (' · last checked ' + new Date(data.last_checked_at).toLocaleString()) : '');
        }
      } catch (err) { console.error(err); }
    }

    function openCreateApiKeyModal() {
      const modal = document.getElementById('apiKeyModal');
      if (modal) modal.classList.add('open');
    }

    async function loadApiKeysTable() {
      const tbody = document.getElementById('api-keys-table-body');
      if (!tbody) return;
      try {
        const res = await fetch('/api/v1/dashboard/api-keys', { headers: authTokenHeaders() });
        if (!res.ok) throw new Error('Failed to load keys');
        const data = await res.json();
        const keys = data.keys || [];
        if (!keys.length) {
          tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:28px;color:var(--text-dim)">No API keys</td></tr>';
          return;
        }
        tbody.innerHTML = keys.map(k => `
          <tr>
            <td><strong>${k.name || '—'}</strong>${k.is_primary ? ' <span class="badge badge-completed" style="font-size:8px">Primary</span>' : ''}</td>
            <td>
              <div class="key-input-wrap" style="max-width:280px">
                <input type="text" readonly value="${k.masked || ''}" style="font-size:11px" id="key-mask-${k.id}">
                <button class="key-btn key-btn-copy" onclick="copyText('${(k.key || '').replace(/'/g, "\\'")}')">Copy</button>
              </div>
            </td>
            <td style="font-family:JetBrains Mono,monospace;font-size:11px">${k.created_at ? new Date(k.created_at).toLocaleDateString() : '—'}</td>
            <td style="font-family:JetBrains Mono,monospace;font-size:11px">${k.expires_at ? new Date(k.expires_at).toLocaleDateString() : 'Never'}</td>
            <td><span class="badge ${k.status === 'live' ? 'badge-completed' : 'badge-failed'}">${k.status || 'live'}</span></td>
            <td>${k.is_primary
              ? '<button class="btn btn-ghost btn-xs" onclick="regenKey()">Regenerate</button>'
              : `<button class="btn btn-danger btn-xs" onclick="revokeApiKey('${k.id}')">Revoke</button>`}</td>
          </tr>`).join('');
        if (keys[0] && keys[0].key) {
          window._realApiKey = keys[0].key;
          localStorage.setItem('nh_api_key_hint', keys[0].key);
        }
      } catch (err) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:28px;color:var(--error-red)">${err.message}</td></tr>`;
      }
    }

    async function createApiKey() {
      const name = (document.getElementById('new-key-name') || {}).value || '';
      const days = Number((document.getElementById('new-key-days') || {}).value || 90);
      if (!name.trim()) { showToast('Enter a key name'); return; }
      try {
        const res = await fetch('/api/v1/dashboard/api-keys', {
          method: 'POST',
          headers: authTokenHeaders(),
          body: JSON.stringify({ name: name.trim(), expires_in_days: days || 90 })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Create failed');
        document.getElementById('apiKeyModal').classList.remove('open');
        await loadApiKeysTable();
        if (data.key && data.key.key) {
          alert('API key created (copy now):\n\n' + data.key.key);
          copyText(data.key.key);
        }
        showToast('API key created');
      } catch (err) { showToast(err.message || 'Create failed'); }
    }

    async function revokeApiKey(keyId) {
      if (!confirm('Revoke this API key?')) return;
      try {
        const res = await fetch('/api/v1/dashboard/api-keys/' + encodeURIComponent(keyId), {
          method: 'DELETE',
          headers: authTokenHeaders()
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Revoke failed');
        await loadApiKeysTable();
        showToast('API key revoked');
      } catch (err) { showToast(err.message || 'Revoke failed'); }
    }

    function renderEmbedFieldsList() {
      const list = document.getElementById('embed-fields-list');
      if (!list) return;
      const builtins = [
        { id: 'name', label: 'Full name', type: 'text', required: true, builtin: true },
        { id: 'email', label: 'Email', type: 'email', required: true, builtin: true },
        { id: 'photo', label: 'Photo (for face match)', type: 'photo', required: true, builtin: true },
        { id: 'cv', label: 'CV upload', type: 'file', required: true, builtin: true }
      ];
      const all = builtins.concat(embedCustomFields);
      list.innerHTML = all.map((f, idx) => `
        <div style="display:flex;gap:8px;align-items:center;padding:8px 10px;border:1px solid var(--border-dim);border-radius:8px">
          <div style="flex:1">
            <div style="font-size:13px;font-weight:500;color:var(--text-primary)">${f.label}</div>
            <div style="font-size:11px;color:var(--text-dim)">${f.type}${f.required ? ' · required' : ''}${f.builtin ? ' · built-in' : ''}</div>
          </div>
          ${f.builtin ? '' : `<button class="btn btn-danger btn-xs" onclick="removeEmbedField(${idx - builtins.length})">Remove</button>`}
        </div>`).join('');
      refreshEmbedPreview();
    }

    function addEmbedField() {
      const labelEl = document.getElementById('embed-new-field-label');
      const typeEl = document.getElementById('embed-new-field-type');
      const reqEl = document.getElementById('embed-new-field-required');
      const optEl = document.getElementById('embed-new-field-options');
      const label = (labelEl && labelEl.value || '').trim();
      const type = (typeEl && typeEl.value) || 'text';
      if (!label) {
        showToast('Enter a field label');
        if (labelEl) labelEl.focus();
        return;
      }
      const allowed = ['text', 'email', 'tel', 'textarea', 'select', 'number', 'url', 'date', 'photo', 'file'];
      const field = {
        id: type === 'photo' ? 'photo' : ('f_' + Math.random().toString(36).slice(2, 8)),
        label: label,
        type: allowed.includes(type) ? type : 'text',
        required: !!(reqEl && reqEl.checked),
        options: type === 'select'
          ? ((optEl && optEl.value) || '').split(',').map(s => s.trim()).filter(Boolean)
          : [],
        builtin: false
      };
      if (type === 'photo' && embedCustomFields.some(f => f.id === 'photo' || f.type === 'photo')) {
        showToast('Photo field already added');
        return;
      }
      if (type === 'select' && !field.options.length) {
        showToast('Add at least one dropdown option');
        return;
      }
      embedCustomFields.push(field);
      if (labelEl) labelEl.value = '';
      if (reqEl) reqEl.checked = false;
      if (optEl) optEl.value = '';
      if (typeEl) typeEl.value = 'text';
      const optWrap = document.getElementById('embed-field-select-options');
      if (optWrap) optWrap.style.display = 'none';
      renderEmbedFieldsList();
      showToast('Field added');
    }

    function wireEmbedFieldTypeSelect() {
      const typeEl = document.getElementById('embed-new-field-type');
      const optWrap = document.getElementById('embed-field-select-options');
      if (!typeEl || !optWrap) return;
      typeEl.addEventListener('change', () => {
        optWrap.style.display = typeEl.value === 'select' ? 'block' : 'none';
      });
    }

    function removeEmbedField(i) {
      if (i < 0) return;
      embedCustomFields.splice(i, 1);
      renderEmbedFieldsList();
    }

    function refreshEmbedPreview() {
      const title = (document.getElementById('embed-job-title') || {}).value || 'Application';
      const label = (document.getElementById('embed-btn-label') || {}).value || 'Submit';
      const accent = (document.getElementById('embed-accent') || {}).value || '#C0392B';
      const preview = document.getElementById('embed-preview');
      if (!preview) return;
      const fields = [
        { label: 'Full name', type: 'text' },
        { label: 'Email', type: 'email' },
        { label: 'Photo (for face match)', type: 'photo' },
        { label: 'CV upload', type: 'file' }
      ].concat(embedCustomFields.map(f => ({ label: f.label, type: f.type })));
      preview.innerHTML = `<div class="embed-preview-card">
        <div class="embed-preview-title">${title}</div>
        ${fields.map(f => {
          if (f.type === 'photo' || f.type === 'file') {
            return `<div style="margin-top:8px;font-size:12px;color:var(--text-dim)">${f.label}: <em>${f.type === 'photo' ? 'image upload' : 'file upload'}</em></div>`;
          }
          return `<input class="input" style="margin-top:8px" placeholder="${f.label}" disabled>`;
        }).join('')}
        <button class="btn btn-primary btn-sm" style="margin-top:12px;width:100%;background:${accent}" disabled>${label}</button>
      </div>`;
    }

    function refreshEmbedCode() { refreshEmbedPreview(); }

    async function publishApplyForm() {
      const payload = {
        title: (document.getElementById('embed-job-title') || {}).value || 'Job Application',
        button_label: (document.getElementById('embed-btn-label') || {}).value || 'Submit application',
        accent_color: (document.getElementById('embed-accent') || {}).value || '#C0392B',
        success_message: (document.getElementById('embed-success-msg') || {}).value
          || 'Thank you. You will receive a message shortly for the interview.',
        fields: embedCustomFields
      };
      try {
        const res = await fetch('/api/v1/dashboard/forms', {
          method: 'POST',
          headers: authTokenHeaders(),
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Publish failed');
        const link = data.form && data.form.share_url;
        const linkEl = document.getElementById('embed-share-link');
        if (linkEl && link) linkEl.value = link;
        if (link) copyText(link);
        showToast('Form published — link copied');
        await loadApplyFormsList();
      } catch (err) { showToast(err.message || 'Publish failed'); }
    }

    function copyApplyLink() {
      const linkEl = document.getElementById('embed-share-link');
      if (!linkEl || !linkEl.value) { showToast('Publish a form first'); return; }
      copyText(linkEl.value);
    }

    async function loadApplyFormsList() {
      const wrap = document.getElementById('embed-forms-list');
      if (!wrap) return;
      try {
        const res = await fetch('/api/v1/dashboard/forms', { headers: authTokenHeaders() });
        if (!res.ok) return;
        const data = await res.json();
        const forms = data.forms || [];
        if (!forms.length) {
          wrap.innerHTML = '<p class="integ-hint">No published forms yet.</p>';
          return;
        }
        wrap.innerHTML = '<div class="section-title" style="margin:0 0 10px">Published forms</div>' + forms.map(f => {
          const active = f.is_active !== false;
          return `
          <div style="display:flex;gap:12px;align-items:center;justify-content:space-between;padding:12px 0;border-top:1px solid var(--border-dim);flex-wrap:wrap">
            <div style="min-width:180px;flex:1">
              <div style="font-weight:500;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <span>${f.title || 'Untitled form'}</span>
                <span class="badge ${active ? 'badge-completed' : 'badge-queued'}">${active ? 'On' : 'Off'}</span>
              </div>
              <div style="font-size:12px;color:var(--text-dim);margin-top:4px;word-break:break-all">${f.share_url || ''}</div>
            </div>
            <div style="display:flex;align-items:center;gap:10px">
              <label class="toggle" title="${active ? 'Turn form off' : 'Turn form on'}">
                <input type="checkbox" ${active ? 'checked' : ''} onchange="toggleApplyForm('${f.form_id}', this.checked)">
                <div class="toggle-track"></div>
                <div class="toggle-thumb"></div>
              </label>
              <button class="btn btn-ghost btn-xs" type="button" onclick="copyText('${f.share_url}')">Copy link</button>
            </div>
          </div>`;
        }).join('');
        const activeForm = forms.find(f => f.is_active !== false) || forms[0];
        if (!document.getElementById('embed-share-link').value && activeForm) {
          document.getElementById('embed-share-link').value = activeForm.share_url;
        }
      } catch (err) { console.error(err); }
    }

    async function toggleApplyForm(formId, isActive) {
      try {
        const res = await fetch('/api/v1/dashboard/forms/' + encodeURIComponent(formId) + '/active', {
          method: 'PATCH',
          headers: authTokenHeaders(),
          body: JSON.stringify({ is_active: !!isActive })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Could not update form');
        showToast(isActive ? 'Form turned on' : 'Form turned off');
        await loadApplyFormsList();
      } catch (err) {
        showToast(err.message || 'Update failed');
        await loadApplyFormsList();
      }
    }

    window.connectGmail = connectGmail;
    window.testGmail = testGmail;
    window.openCreateApiKeyModal = openCreateApiKeyModal;
    window.createApiKey = createApiKey;
    window.revokeApiKey = revokeApiKey;
    window.addEmbedField = addEmbedField;
    window.removeEmbedField = removeEmbedField;
    window.wireEmbedFieldTypeSelect = wireEmbedFieldTypeSelect;
    window.refreshEmbedPreview = refreshEmbedPreview;
    window.refreshEmbedCode = refreshEmbedCode;
    window.publishApplyForm = publishApplyForm;

    async function startPlanCheckout(plan) {
      const msg = document.getElementById('billing-checkout-msg');
      if (msg) msg.textContent = 'Creating checkout…';
      try {
        const res = await fetch('/api/v1/billing/checkout', {
          method: 'POST',
          headers: authTokenHeaders(),
          body: JSON.stringify({ plan })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || 'Checkout failed');
        if (msg) msg.textContent = 'Redirecting to payment…';
        window.location.href = data.checkout_url;
      } catch (err) {
        if (msg) msg.textContent = err.message || 'Checkout failed';
        if (window.showToast) showToast(err.message || 'Checkout failed');
      }
    }
    window.startPlanCheckout = startPlanCheckout;
    window.copyApplyLink = copyApplyLink;
    window.toggleApplyForm = toggleApplyForm;

    document.addEventListener('DOMContentLoaded', () => {
      document.querySelectorAll('.nav-item[data-nav]').forEach(item => {
        item.addEventListener('click', () => {
          const page = item.dataset.page;
          const nav = item.dataset.nav;
          const tab = item.dataset.settingsTab || null;
          if (!page) return;
          if (page === 'settings') showPage('settings', tab || 'profile', nav);
          else showPage(page, null, nav);
        });
      });
      showPage('dashboard', null, 'dashboard');

      document.querySelectorAll('.stab[data-stab]').forEach(tab => {
        tab.addEventListener('click', () => showSettingsTab(tab.dataset.stab, tab));
      });

      const saveProfileBtn = document.getElementById('btn-save-profile');
      if (saveProfileBtn) saveProfileBtn.addEventListener('click', saveCompanyProfile);
      const saveNotifBtn = document.getElementById('btn-save-notifications');
      if (saveNotifBtn) saveNotifBtn.addEventListener('click', saveNotificationPrefs);

      renderEmbedFieldsList();
      wireEmbedFieldTypeSelect();
      loadGmailStatus();
      loadApiKeysTable();
      loadApplyFormsList();
    });

    window.addTag = addTag;
    window.removeTag = removeTag;
    window.saveCompanyProfile = saveCompanyProfile;
    window.saveNotificationPrefs = saveNotificationPrefs;
    window.loadNotificationPrefs = loadNotificationPrefs;

    // ── NeuralHire Backend Integration ──────────────────────────────────────────
    // Auth guard, real stats, table data, and API key panel wired to backend.

    (function () {
      const token = localStorage.getItem('nh_token');
      if (!token) { window.location.href = '/signin'; return; }

      const authHeaders = { 'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json' };
      let lastInterviewItems = [];

      function latestPerEmail(items) {
        const map = new Map();
        for (const item of items || []) {
          const key = (item.email || item._id || Math.random().toString(36)).toLowerCase();
          const old = map.get(key);
          const oldTs = old && old.created_at ? new Date(old.created_at).getTime() : 0;
          const nextTs = item && item.created_at ? new Date(item.created_at).getTime() : 0;
          if (!old || nextTs >= oldTs) map.set(key, item);
        }
        return Array.from(map.values()).sort((a, b) => {
          const ta = a && a.created_at ? new Date(a.created_at).getTime() : 0;
          const tb = b && b.created_at ? new Date(b.created_at).getTime() : 0;
          return tb - ta;
        });
      }

      function handleUnauthorized(res) {
        if (res.status === 401) {
          localStorage.removeItem('nh_token');
          window.location.href = '/signin';
          return true;
        }
        return false;
      }

      function setText(id, val) {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      }

      function setValue(id, val) {
        const el = document.getElementById(id);
        if (el) el.value = val ?? '';
      }

      function applyCompanyUI(companyName, email) {
        const initials = (companyName || 'NH').split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
        setText('sidebar-company-name', companyName || 'NeuralHire');
        setText('sidebar-avatar', initials || 'NH');
        setText('footer-avatar', initials || 'NH');
        setText('footer-email', email || localStorage.getItem('nh_email') || '');
      }

      async function loadStats() {
        try {
          const res = await fetch('/api/v1/dashboard/stats', { headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();

          setText('stat-applicants', data.total_applicants ?? 0);
          setText('stat-interviews', data.in_progress ?? 0);
          setText('stat-reports', data.completed ?? 0);
          setText('stat-score', data.avg_score != null ? Math.round(data.avg_score) : '—');

          localStorage.setItem('nh_company', data.company_name || '');
          if (data.email) localStorage.setItem('nh_email', data.email);
          applyCompanyUI(data.company_name, data.email);

          setValue('profile-company-name', data.company_name);
          setValue('profile-industry', data.industry);
          setValue('profile-company-size', data.company_size);
          setValue('profile-country', data.country);
          setValue('profile-website', data.website);
          setValue('profile-email', data.email);
          setValue('profile-plan', data.plan);

          const count = data.monthly_count ?? 0;
          const limit = data.monthly_limit ?? 0;
          const pct = limit > 0 ? Math.round((count / limit) * 100) : 0;
          setText('usage-count', count);
          setText('usage-limit', ' / ' + limit);
          setText('usage-pct', pct + '% of monthly quota');
          const usageBar = document.getElementById('monthlyUsageBar');
          if (usageBar) usageBar.style.width = Math.min(100, pct) + '%';

          const plan = (data.plan || 'starter').toLowerCase();
          setText('sidebar-plan-badge', plan.toUpperCase());
          setText('billing-plan-badge', plan.toUpperCase());
          setText('billing-plan-name', plan.charAt(0).toUpperCase() + plan.slice(1));
          setText('billing-plan-limit', limit + ' interviews / month');
          setText('billing-usage-count', String(count));
          setText('billing-usage-limit', ' / ' + limit);
          setText('billing-usage-pct', pct + '% of monthly quota');
          const billBar = document.getElementById('billing-usage-bar');
          if (billBar) billBar.style.width = Math.min(100, pct) + '%';

          const bannerTitle = document.getElementById('banner-title');
          const bannerSub = document.getElementById('banner-sub');
          const dot = document.getElementById('int-dot-webhook');
          const badge = document.getElementById('int-badge-webhook');
          if (data.webhook_url) {
            if (bannerTitle) bannerTitle.textContent = 'Webhook Active · Receiving applications';
            if (bannerSub) bannerSub.textContent = 'Integration is live. Applicants are flowing in automatically.';
            if (dot) dot.style.background = 'var(--accent-green)';
            if (badge) { badge.textContent = 'Active'; badge.className = 'badge badge-completed'; }
          } else {
            if (bannerTitle) bannerTitle.textContent = 'No webhook configured';
            if (bannerSub) bannerSub.textContent = 'Set up a webhook endpoint to start receiving applicants automatically.';
          }
        } catch (err) { console.error('[NeuralHire] loadStats error:', err); }
      }

      function ensureReportModal() {
        const modalId = 'nh-report-modal';
        let modal = document.getElementById(modalId);
        if (modal) return modal;
        modal = document.createElement('div');
        modal.id = modalId;
        modal.className = 'report-overlay';
        modal.innerHTML = `
          <div class="report-shell">
            <div class="report-head">
              <h3 style="margin:0;font-family:var(--font-ui),sans-serif;">Interview Detailed Report</h3>
              <button id="nh-report-close" class="report-close" type="button">Close</button>
            </div>
            <div id="nh-report-content"></div>
          </div>`;
        document.body.appendChild(modal);
        modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });
        modal.querySelector('#nh-report-close').addEventListener('click', () => { modal.style.display = 'none'; });
        return modal;
      }

      function renderReportContent(report, meta) {
        const face = report.face_report || {};
        const voice = report.voice_report || {};
        const identity = report.identity_report || {};
        const integrity = report.integrity_report || {};
        const samples = (face.sample_images || []).slice(-6);
        const voiceSamples = (voice.per_answer_ser || []).slice(-8);
        const sampleImgsHtml = samples.length
          ? samples.map((s) => `<img src="${s.image || s.image_url || ''}" class="report-img" />`).join('')
          : '<div class="muted-text">No face image samples captured yet.</div>';
        const voiceSignalHtml = voiceSamples.length
          ? voiceSamples.map((s) => `
              <div style="display:inline-flex;flex-direction:column;gap:6px;margin:4px;padding:6px;border:1px solid var(--border-mid);border-radius:8px">
                ${s.signal_image_url ? `<img src="${s.signal_image_url}" style="width:170px;height:86px;object-fit:cover;border-radius:6px;border:1px solid var(--border-mid)" />` : '<div class="muted-text" style="font-size:11px">No voice image</div>'}
                ${s.audio_url ? `<audio controls preload="none" style="width:170px;height:28px"><source src="${s.audio_url}" type="audio/webm" /></audio>` : '<div class="muted-text" style="font-size:11px">No audio clip</div>'}
                <div class="report-meta">Q${(Number(s.question_index) || 0) + 1} · ${s.predicted_emotion || 'neutral'} · conf ${Number(s.confidence || 0).toFixed(2)}</div>
              </div>
            `).join('')
          : '<div class="muted-text">No voice signal artifacts captured yet.</div>';
        const perAnswer = (report.per_answer_breakdown || []).map((a) => {
          const ser = a.voice_emotion || {};
          return `<div class="report-answer">
            <div class="report-answer-q">Q${(a.question_index || 0) + 1}: ${a.question || ''}</div>
            <div class="report-answer-transcript">Transcript: ${a.transcript || '—'}</div>
            <div class="report-meta">Knowledge: ${a.knowledge_score ?? '—'} | Voice emotion: ${ser.predicted_emotion || '—'} (${ser.confidence != null ? Number(ser.confidence).toFixed(2) : '—'})</div>
            <div class="report-answer-reason">Reasoning: ${a.reasoning || '—'}</div>
          </div>`;
        }).join('');
        return `
          ${meta && meta.name ? `<div class="report-section" style="margin-top:0">${meta.name}${meta.email ? ' · ' + meta.email : ''}</div>` : ''}
          <div class="report-grid">
            <div><div class="report-k">Final</div><div class="report-v">${report.final_score ?? '—'}</div></div>
            <div><div class="report-k">Knowledge</div><div class="report-v">${report.knowledge_score ?? '—'}</div></div>
            <div><div class="report-k">Face</div><div class="report-v">${report.face_engagement_score ?? '—'}</div></div>
            <div><div class="report-k">Voice</div><div class="report-v">${report.voice_emotion_score ?? '—'}</div></div>
          </div>
          <div class="report-section">Recommendation: <b>${report.recommendation || '—'}</b></div>
          <div class="report-section">
            <h4 style="margin:0 0 8px 0;font-family:var(--font-ui),sans-serif;font-size:15px;">Identity (face match)</h4>
            <div class="report-meta">Model: ${identity.model || 'SFace'} · Enrolled: ${identity.enrolled ? 'yes' : 'no'}</div>
            <div class="report-meta">Avg match: ${identity.avg_match_pct != null ? identity.avg_match_pct + '%' : '—'} · Latest: ${identity.latest_match_pct != null ? identity.latest_match_pct + '%' : '—'} · Verified: ${identity.verified ? 'yes' : 'no'}</div>
            <div class="report-meta">Checks: ${identity.samples_count || 0}</div>
          </div>
          <div class="report-section">
            <h4 style="margin:0 0 8px 0;font-family:var(--font-ui),sans-serif;font-size:15px;">Integrity (browser focus)</h4>
            <div class="report-meta" style="${integrity.flagged ? 'color:#ef4444;font-weight:600' : ''}">${integrity.summary || 'No integrity data.'}</div>
            <div class="report-meta">Tab/window leaves: ${integrity.tab_leave_count != null ? integrity.tab_leave_count : 0} · Events logged: ${integrity.event_count != null ? integrity.event_count : 0}</div>
            ${(integrity.events || []).slice(-8).map((ev) => `<div class="report-meta">• ${ev.type || 'event'}${ev.detail ? ' — ' + ev.detail : ''}${ev.at ? ' · ' + new Date(ev.at).toLocaleString() : ''}${ev.question_index != null ? ' · Q' + (Number(ev.question_index) + 1) : ''}</div>`).join('')}
          </div>
          <div class="report-section">
            <h4 style="margin:0 0 8px 0;font-family:var(--font-ui),sans-serif;font-size:15px;">Face Emotion Report</h4>
            <div class="report-meta">Timeline points: ${face.timeline_count || 0}</div>
            <div class="report-meta">Distribution: ${JSON.stringify(face.emotion_distribution || {})}</div>
            <div style="margin-top:8px;display:flex;flex-wrap:wrap;">${sampleImgsHtml}</div>
          </div>
          <div class="report-section">
            <h4 style="margin:0 0 8px 0;font-family:var(--font-ui),sans-serif;font-size:15px;">Voice Emotion Report</h4>
            <div class="report-meta">Samples: ${voice.samples_count || 0} | Avg confidence: ${voice.avg_confidence ?? 0} | Avg arousal: ${voice.avg_arousal_proxy ?? 0}</div>
            <div class="report-meta">Distribution: ${JSON.stringify(voice.emotion_distribution || {})}</div>
            <div style="margin-top:8px;display:flex;flex-wrap:wrap;">${voiceSignalHtml}</div>
          </div>
          <div class="report-section">
            <h4 style="margin:0 0 8px 0;font-family:var(--font-ui),sans-serif;font-size:15px;">Per-answer Breakdown</h4>
            ${perAnswer || '<div class="muted-text">No answer breakdown available.</div>'}
          </div>
        `;
      }

      async function showInterviewReport(item) {
        const modal = ensureReportModal();
        const content = modal.querySelector('#nh-report-content');
        content.innerHTML = '<div class="muted-text" style="padding:16px">Loading full report…</div>';
        modal.style.display = 'flex';

        let report = item && item.score_report ? Object.assign({}, item.score_report) : null;
        let meta = { name: item && item.name, email: item && item.email };
        if (report && !report.integrity_report && item.proctoring) {
          const leaves = item.proctoring.tab_leave_count || 0;
          report.integrity_report = {
            tab_leave_count: leaves,
            event_count: item.proctoring.event_count || 0,
            flagged: leaves > 0,
            events: item.proctoring.events || [],
            summary: leaves > 0
              ? `Candidate left the interview tab/window ${leaves} time(s).`
              : 'No tab or window leave events detected.',
          };
        }
        const id = item && item._id;

        if (id) {
          try {
            const res = await fetch('/api/v1/dashboard/interviewees/' + encodeURIComponent(id) + '/report', {
              headers: authHeaders
            });
            if (handleUnauthorized(res)) return;
            if (res.ok) {
              const data = await res.json();
              const payload = data.report || {};
              if (payload.score_report) report = payload.score_report;
              meta = { name: payload.name || meta.name, email: payload.email || meta.email };
            }
          } catch (err) {
            console.error('[NeuralHire] report fetch error:', err);
          }
        }

        if (!report || (report.final_score == null && report.knowledge_score == null && !report.per_answer_breakdown)) {
          content.innerHTML = '<div class="muted-text" style="padding:16px">No detailed report available yet. Complete an interview first.</div>';
          return;
        }
        content.innerHTML = renderReportContent(report, meta);
      }

      function applicantSourceLabel(item) {
        if (!item) return 'API';
        if (item.form_title) return item.form_title;
        if (item.form_id) return item.additional_info || 'Apply form';
        if (item.source === 'embed_form') return item.additional_info || 'Apply form';
        if (item.source === 'gmail') return 'Gmail';
        if (item.source === 'api') return item.additional_info || 'API';
        return item.additional_info || item.source || 'API';
      }

      function renderIntervieweeRows(items) {
        const tbody = document.getElementById('dashTableBody');
        if (!tbody) return;
        if (!items.length) {
          tbody.innerHTML = '<tr><td colspan="5" class="empty-state-cell">No applicants yet — send candidates via the API ingest endpoint.</td></tr>';
          return;
        }
        tbody.innerHTML = '';
        for (const item of items) {
          const status = item.status || 'queued';
          const name = item.name || '—';
          const email = item.email || '';
          const initials = name.split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
          const report = item.score_report || null;
          const score = report && report.final_score != null ? report.final_score : (item.ai_score != null ? item.ai_score : '—');
          const source = applicantSourceLabel(item);
          const row = document.createElement('tr');
          row.dataset.status = status;
          row.dataset.name = name.toLowerCase();
          row.innerHTML = `
            <td><div style="display:flex;align-items:center;gap:10px">
              <div class="row-avatar-soft">${initials}</div>
              <div><div style="font-size:13px;font-weight:500">${name}</div><div class="subtle-mail">${email}</div></div>
            </div></td>
            <td>${source}</td>
            <td><span class="badge badge-${status}" style="font-size:10px">${status.replace('_', ' ').toUpperCase()}</span></td>
            <td>${score}</td>
            <td class="action-cell"></td>`;
          const actionCell = row.querySelector('.action-cell');
          if (status === 'completed') {
            const wrap = document.createElement('div');
            wrap.style.display = 'inline-flex';
            wrap.style.gap = '6px';

            const btn = document.createElement('button');
            btn.className = 'btn btn-xs btn-primary';
            btn.textContent = 'View Report';
            btn.addEventListener('click', () => showInterviewReport(item));

            const playback = document.createElement('a');
            playback.className = 'btn btn-xs btn-ghost';
            playback.textContent = 'Playback';
            playback.href = '/playback?id=' + encodeURIComponent(String(item._id || ''));

            wrap.appendChild(btn);
            wrap.appendChild(playback);
            actionCell.appendChild(wrap);
          } else {
            actionCell.innerHTML = `<a href="${item.interview_link || '#'}" style="font-size:11px;color:var(--accent-ice,#4FC3F7)">Interview Link</a>`;
          }
          tbody.appendChild(row);
        }
      }

      async function loadInterviewees(statusFilter) {
        try {
          const url = statusFilter ? `/api/v1/dashboard/interviewees?status=${statusFilter}&limit=50` : '/api/v1/dashboard/interviewees?limit=50';
          const res = await fetch(url, { headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();
          lastInterviewItems = latestPerEmail(data.interviewees || []);
          renderIntervieweeRows(lastInterviewItems);
          renderInterviewsTable(lastInterviewItems);
          renderApplicantsTable(lastInterviewItems);
          renderReportsTable(lastInterviewItems);
        } catch (err) { console.error('[NeuralHire] loadInterviewees error:', err); }
      }

      function renderApplicantsTable(items) {
        const tbody = document.getElementById('applicants-table-body');
        if (!tbody) return;
        if (!items.length) {
          tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:28px;color:var(--text-dim)">No applicants yet.</td></tr>';
          return;
        }
        tbody.innerHTML = items.map(item => {
          const name = item.name || '—';
          const email = item.email || '—';
          const status = item.status || 'queued';
          const source = applicantSourceLabel(item);
          const when = item.created_at ? new Date(item.created_at).toLocaleString() : '—';
          return `<tr>
            <td style="font-weight:500">${name}</td>
            <td class="subtle-mail">${email}</td>
            <td><span style="font-family:JetBrains Mono,monospace;font-size:11px">${source}</span></td>
            <td><span class="badge badge-${status}">${status.replace('_', ' ')}</span></td>
            <td><span style="font-family:JetBrains Mono,monospace;font-size:11px">${when}</span></td>
            <td>${item.interview_link ? `<a href="${item.interview_link}" style="color:var(--accent-ice);font-size:12px">Open link</a>` : '—'}</td>
          </tr>`;
        }).join('');
      }

      function renderReportsTable(items) {
        const completed = items.filter(i => i.status === 'completed');
        const pending = items.filter(i => i.status !== 'completed' && i.status !== 'failed');
        const scores = completed.map(i => {
          const r = i.score_report || {};
          return r.final_score != null ? Number(r.final_score) : (i.ai_score != null ? Number(i.ai_score) : null);
        }).filter(v => v != null);
        const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : '—';
        setText('reports-completed', completed.length);
        setText('reports-avg', avg);
        setText('reports-pending', pending.length);
        const tbody = document.getElementById('reports-table-body');
        if (!tbody) return;
        if (!completed.length) {
          tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:28px;color:var(--text-dim)">No completed reports yet.</td></tr>';
          return;
        }
        tbody.innerHTML = completed.map(item => {
          const report = item.score_report || {};
          const score = report.final_score != null ? report.final_score : (item.ai_score != null ? item.ai_score : '—');
          const emotion = report.face_engagement_score != null
            ? `face ${report.face_engagement_score} · voice ${report.voice_emotion_score ?? '—'}`
            : (item.emotion_dominant || '—');
          const when = item.updated_at || item.created_at;
          return `<tr>
            <td>
              <div style="font-weight:500">${item.name || '—'}</div>
              <div class="subtle-mail">${item.email || ''}</div>
            </td>
            <td style="font-family:JetBrains Mono,monospace">${score}</td>
            <td style="font-size:12px;color:var(--text-secondary)">${emotion}</td>
            <td style="font-family:JetBrains Mono,monospace;font-size:11px">${when ? new Date(when).toLocaleString() : '—'}</td>
            <td>
              <div style="display:inline-flex;gap:6px">
                <button class="btn btn-primary btn-xs report-open-btn" data-id="${item._id}">View Report</button>
                <a class="btn btn-ghost btn-xs" href="/playback?id=${encodeURIComponent(String(item._id || ''))}">Playback</a>
              </div>
            </td>
          </tr>`;
        }).join('');
        tbody.querySelectorAll('.report-open-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            const item = completed.find(it => String(it._id) === String(btn.dataset.id));
            showInterviewReport(item);
          });
        });
      }

      async function loadRecentActivity() {
        try {
          const res = await fetch('/api/v1/dashboard/activity', { headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();
          const items = data.activity || [];
          const actEl = document.getElementById('activity-list');
          if (!actEl) return;
          if (!items.length) {
            actEl.innerHTML = '<div class="empty-state-cell" style="padding:20px">No activity yet</div>';
            return;
          }
          actEl.innerHTML = items.slice(0, 10).map(it => `
            <div class="activity-item" style="border-left:2px solid var(--accent-blood)">
              <div class="activity-text">• ${it.name || 'Candidate'} (${it.email || '—'}) — ${it.status || 'queued'}</div>
              <div class="activity-time">${it.created_at ? new Date(it.created_at).toLocaleString() : 'just now'}</div>
            </div>
          `).join('');
        } catch (err) { console.error('[NeuralHire] loadRecentActivity error:', err); }
      }

      async function loadWebhookStatus() {
        try {
          const res = await fetch('/api/v1/dashboard/webhook/status', { headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();
          setValue('webhook-endpoint-input', data.webhook_url || '');
          const tbody = document.getElementById('webhook-logs-body');
          if (!tbody) return;
          const events = data.recent_events || [];
          if (!events.length) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;padding:24px;color:var(--text-dim)">No webhook events yet</td></tr>';
            return;
          }
          tbody.innerHTML = events.slice(0, 12).map(evt => `
            <tr>
              <td><span style="font-family:JetBrains Mono,monospace;font-size:10px">applicant.${evt.status || 'event'}</span></td>
              <td><span style="font-size:12px">${evt.name || '—'}</span></td>
              <td><span class="badge badge-completed" style="font-size:8px">${evt.status || 'queued'}</span></td>
              <td><span style="font-family:JetBrains Mono,monospace;font-size:10px">${evt.created_at ? new Date(evt.created_at).toLocaleString() : '--'}</span></td>
            </tr>
          `).join('');
        } catch (err) { console.error('[NeuralHire] loadWebhookStatus error:', err); }
      }

      async function loadApiKey() {
        try {
          const res = await fetch('/api/v1/dashboard/api-key', { headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();
          const key = data.api_key || '';
          window._realApiKey = key;
          if (key) localStorage.setItem('nh_api_key_hint', key);
          const masked = key ? key.slice(0, 8) + '••••••••••••••••' + key.slice(-4) : '—';
          ['dashApiKey', 'apiKey1'].forEach(id => { const el = document.getElementById(id); if (el) el.value = masked; });
          ['apiKey1CopyBtn'].forEach(id => { const btn = document.getElementById(id); if (btn) btn.setAttribute('onclick', `copyText('${key}')`); });
          API_KEYS.dash = { masked, real: key, shown: false };
          API_KEYS.api1 = { masked, real: key, shown: false };
          window.API_KEYS = API_KEYS;
          if (typeof loadApiKeysTable === 'function') loadApiKeysTable();
          if (typeof refreshEmbedCode === 'function') refreshEmbedCode();
        } catch (err) { console.error('[NeuralHire] loadApiKey error:', err); }
      }

      async function regenKeyFromServer() {
        if (!confirm('Regenerate API key? The old key stops working immediately.')) return;
        try {
          const res = await fetch('/api/v1/dashboard/api-key/regenerate', { method: 'POST', headers: authHeaders });
          if (handleUnauthorized(res)) return;
          const data = await res.json();
          if (data.success) {
            window._realApiKey = data.new_api_key;
            const keyInput = document.getElementById('dashApiKey');
            if (keyInput) keyInput.value = data.new_api_key.slice(0, 8) + '••••••••••••••••' + data.new_api_key.slice(-4);
            if (window.showToast) showToast('API key regenerated!');
          }
        } catch (err) { console.error('[NeuralHire] regenKey error:', err); }
      }
      window.regenKey = regenKeyFromServer;

      function renderInterviewsTable(items) {
        const tbody = document.getElementById('intTableBody');
        const pageInfo = document.getElementById('int-page-info');
        const statTotal = document.getElementById('int-stat-total');
        const statTotalSub = document.getElementById('int-stat-total-sub');
        const statScore = document.getElementById('int-stat-score');
        if (statTotal) statTotal.textContent = items.length;
        if (statTotalSub) statTotalSub.textContent = `${items.filter(i => i.status === 'completed').length} completed · ${items.filter(i => i.status === 'scheduled').length} upcoming`;
        const scores = items.filter(i => i.ai_score != null).map(i => i.ai_score);
        if (statScore) statScore.textContent = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : '—';
        if (pageInfo) pageInfo.textContent = items.length ? `Showing 1–${items.length} of ${items.length} interviews` : 'No interviews yet';
        if (!tbody) return;
        if (!items.length) {
          tbody.innerHTML = '<tr><td colspan="8" class="empty-state-cell">No interviews yet — send candidates via the API ingest endpoint.</td></tr>';
          return;
        }
        tbody.innerHTML = items.map(item => {
          const name = item.name || '—';
          const email = item.email || '';
          const initials = name.split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
          const status = item.status || 'queued';
          const report = item.score_report || null;
          const score = report && report.final_score != null ? report.final_score : item.ai_score;
          const emotion = report ? `face:${report.face_engagement_score} voice:${report.voice_emotion_score}` : (item.emotion_dominant || '—');
          const leaveCount = (report && report.integrity_report && report.integrity_report.tab_leave_count != null)
            ? report.integrity_report.tab_leave_count
            : ((item.proctoring && item.proctoring.tab_leave_count) || 0);
          const leaveFlag = leaveCount > 0
            ? `<div class="sub" style="color:#ef4444;font-weight:600">Left tab ${leaveCount}×</div>`
            : '';
          const badgeMap = { completed: 'badge-completed', scheduled: 'badge-scheduled', in_progress: 'badge-progress', queued: 'badge-queued', failed: 'badge-failed' };
          return `<tr data-status="${status}" data-name="${name.toLowerCase()}">
            <td><div class="td-name"><div class="row-avatar" style="background:rgba(79,195,247,0.18);color:var(--accent-ice)">${initials}</div><div class="name-block"><div class="name">${name}</div><div class="sub">${email}</div>${leaveFlag}</div></div></td>
            <td>${applicantSourceLabel(item)}</td>
            <td><span style="font-family:JetBrains Mono,monospace;font-size:11px">${item.created_at ? new Date(item.created_at).toLocaleString() : '—'}</span></td>
            <td>—</td>
            <td>${emotion}</td>
            <td>${score != null ? score : '—'}</td>
            <td><span class="badge ${badgeMap[status] || 'badge-queued'}">${status.replace('_', ' ')}</span></td>
            <td>${status === 'completed'
              ? `<div style="display:inline-flex;gap:6px"><button class="btn btn-primary btn-xs view-report-btn" data-interview-id="${item._id}">View Report</button><a class="btn btn-ghost btn-xs" href="/playback?id=${encodeURIComponent(String(item._id || ''))}">Playback</a></div>`
              : '<span style="color:var(--text-dim)">—</span>'}</td>
          </tr>`;
        }).join('');
        tbody.querySelectorAll('.view-report-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            const item = items.find((it) => String(it._id) === String(btn.dataset.interviewId));
            showInterviewReport(item);
          });
        });
      }

      window.filterDash = function (btn, status) {
        document.querySelectorAll('#page-dashboard .filter-tabs .ftab').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        if (status === 'all') renderIntervieweeRows(lastInterviewItems);
        else renderIntervieweeRows(lastInterviewItems.filter(i => i.status === status));
      };

      window.filterInt = function (btn, status) {
        document.querySelectorAll('#page-interviews .filter-tabs .ftab').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        if (status === 'all') renderInterviewsTable(lastInterviewItems);
        else renderInterviewsTable(lastInterviewItems.filter(i => i.status === status));
      };

      window.searchInt = function (q) {
        const val = (q || '').toLowerCase();
        renderInterviewsTable(lastInterviewItems.filter(i => (i.name || '').toLowerCase().includes(val)));
      };

      document.querySelectorAll('.nav-item[data-page="interviews"]').forEach(el => {
        el.addEventListener('click', () => renderInterviewsTable(lastInterviewItems));
      });

      loadStats();
      loadInterviewees();
      loadRecentActivity();
      loadWebhookStatus();
      setInterval(() => {
        loadStats();
        loadInterviewees();
        loadRecentActivity();
        loadWebhookStatus();
      }, 30000);
    })();

    /* Logout — wired outside auth IIFE so it always works */
    (function wireLogout() {
      function performLogout() {
        try {
          localStorage.removeItem('nh_token');
          localStorage.removeItem('nh_company');
          localStorage.removeItem('nh_email');
          localStorage.removeItem('nh_company_id');
        } catch (_) {}
        const overlay = document.getElementById('logoutOverlay');
        if (overlay) overlay.classList.remove('open');
        window.location.replace('/signin');
      }

      function openLogoutModal() {
        const overlay = document.getElementById('logoutOverlay');
        if (overlay) overlay.classList.add('open');
      }

      function closeLogoutModal() {
        const overlay = document.getElementById('logoutOverlay');
        if (overlay) overlay.classList.remove('open');
      }

      window.logout = openLogoutModal;
      window.performLogout = performLogout;
      window.closeLogoutModal = closeLogoutModal;

      function bind() {
        const logoutBtn = document.getElementById('btn-logout');
        if (logoutBtn) logoutBtn.onclick = openLogoutModal;

        const overlay = document.getElementById('logoutOverlay');
        if (overlay) {
          overlay.onclick = function (e) {
            if (e.target === overlay) closeLogoutModal();
          };
        }
        const cancel = document.getElementById('btn-logout-cancel');
        if (cancel) cancel.onclick = closeLogoutModal;
        const confirmBtn = document.getElementById('btn-logout-confirm');
        if (confirmBtn) confirmBtn.onclick = performLogout;
      }

      if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bind);
      } else {
        bind();
      }
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closeLogoutModal();
      });
    })();
