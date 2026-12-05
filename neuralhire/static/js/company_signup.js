
    const TERM_LINES = [
      `<span class="syn-com">POST </span><span class="syn-key">/v1/ingest</span>`,
      `<span class="syn-com">Authorization: </span><span class="syn-val">Bearer {YOUR_API_KEY}</span>`,
      ``,
      `<span class="syn-dim">{</span>`,
      `  <span class="syn-key">"name"</span><span class="syn-dim">: </span><span class="syn-str">"Sara Khan"</span><span class="syn-dim">,</span>`,
      `  <span class="syn-key">"email"</span><span class="syn-dim">: </span><span class="syn-str">"sara@email.com"</span><span class="syn-dim">,</span>`,
      `  <span class="syn-key">"cv_url"</span><span class="syn-dim">: </span><span class="syn-str">"https://..."</span>`,
      `<span class="syn-dim">}</span>`,
      ``,
      `<span class="syn-com">→ </span><span class="syn-str">Interview scheduled ✓</span>`,
      `<span class="syn-com">→ </span><span class="syn-str">CV indexed via RAG ✓</span>`,
      `<span class="syn-com">→ </span><span class="syn-key">Awaiting candidate...</span><span class="blink-cursor"></span>`,
    ];

    const termBody = document.getElementById('term-body');

    function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

    async function typewriter() {
      await sleep(400);
      for (let i = 0; i < TERM_LINES.length; i++) {
        const lineEl = document.createElement('div');
        lineEl.className = 'term-line';
        const raw = TERM_LINES[i];

        if (raw === '') {
          // Empty spacer line — just append blank
          lineEl.innerHTML = '&nbsp;';
          termBody.appendChild(lineEl);
          await sleep(120);
          continue;
        }

        // Strip HTML tags to get plain text for character counting
        const temp = document.createElement('div');
        temp.innerHTML = raw;
        const plainText = temp.textContent;

        // Append element with empty content first
        lineEl.innerHTML = '';
        termBody.appendChild(lineEl);

        // Type character by character using DOM manipulation on plain text
        // then at end set full HTML
        const chars = plainText.split('');
        let typed = '';
        for (const ch of chars) {
          typed += ch;
          lineEl.textContent = typed;
          await sleep(18);
        }
        // Once plain text done, replace with rich HTML
        lineEl.innerHTML = raw;
        await sleep(120);
      }
    }

    /* ══════════════════════════════════════════════════════════════
       WIZARD LOGIC
    ══════════════════════════════════════════════════════════════ */
    let currentStep = 1;
    const TOTAL_STEPS = 3;

    const titles = ['Create your account', 'Your company', 'Set your password'];
    const hints = ['Start with your personal details.', 'Tell us where you hire.', 'Last step — then you\'re in.'];
    const btnLabels = ['Continue →', 'Continue →', 'Create Account →'];

    const pills = [document.getElementById('pill-1'), document.getElementById('pill-2'), document.getElementById('pill-3')];
    const labelEl = document.getElementById('step-label');
    const titleEl = document.getElementById('step-title');
    const hintEl = document.getElementById('step-hint');
    const btnBack = document.getElementById('btn-back');
    const btnNext = document.getElementById('btn-next');

    function updateUI(step, dir) {
      // Update text
      labelEl.textContent = `// STEP ${step} OF 3`;
      titleEl.textContent = titles[step - 1];
      hintEl.textContent = hints[step - 1];
      btnNext.textContent = btnLabels[step - 1];

      // Pill states
      pills.forEach((p, i) => {
        p.className = 'progress-pill ' + (i < step - 1 ? 'step-done' : i === step - 1 ? 'step-active' : 'step-future');
      });

      // Back button
      btnBack.classList.toggle('hidden', step === 1);

      // Step panels
      document.querySelectorAll('.step-content').forEach(el => el.classList.remove('active'));
      const next = document.getElementById(`step-${step}`);
      next.classList.add('active');

      // Slide animation
      const slideDir = dir === 'forward' ? '30px' : '-30px';
      next.style.setProperty('--dir', slideDir);
      next.style.animation = 'none';
      void next.offsetWidth; // reflow
      next.style.animation = 'stepIn 280ms ease both';
    }

    /* ── Validators ── */
    function showError(id, show) {
      const el = document.getElementById(id);
      if (!el) return;
      el.classList.toggle('visible', show);
    }
    function setErr(inputId, show) {
      const inp = document.getElementById(inputId);
      if (inp) inp.classList.toggle('has-error', show);
    }
    function clearOnInput(inputId, errId) {
      const inp = document.getElementById(inputId);
      if (!inp) return;
      inp.addEventListener('input', () => {
        inp.classList.remove('has-error');
        showError(errId, false);
      });
    }

    // Bind clear-on-type
    [['first-name', 'err-first-name'], ['last-name', 'err-last-name'], ['email', 'err-email'],
    ['company-name', 'err-company-name'], ['industry', 'err-industry'], ['company-size', 'err-company-size'],
    ['country', 'err-country'], ['password', 'err-password'], ['confirm-pw', 'err-confirm-pw']
    ].forEach(([a, b]) => clearOnInput(a, b));

    function validateStep1() {
      const fn = document.getElementById('first-name').value.trim();
      const ln = document.getElementById('last-name').value.trim();
      const em = document.getElementById('email').value.trim();
      const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em);
      let ok = true;

      if (fn.length < 2) { setErr('first-name', true); showError('err-first-name', true); ok = false; }
      if (ln.length < 2) { setErr('last-name', true); showError('err-last-name', true); ok = false; }
      if (!emailOk) { setErr('email', true); showError('err-email', true); ok = false; }
      return ok;
    }

    function validateStep2() {
      const cn = document.getElementById('company-name').value.trim();
      const ind = document.getElementById('industry').value.trim();
      const sz = document.getElementById('company-size').value.trim();
      const ct = document.getElementById('country').value.trim();
      let ok = true;

      if (!cn) { setErr('company-name', true); showError('err-company-name', true); ok = false; }
      if (!ind) { setErr('industry', true); showError('err-industry', true); ok = false; }
      if (!sz) { setErr('company-size', true); showError('err-company-size', true); ok = false; }
      if (!ct) { setErr('country', true); showError('err-country', true); ok = false; }
      return ok;
    }

    function validateStep3() {
      const pw = document.getElementById('password').value;
      const cpw = document.getElementById('confirm-pw').value;
      const terms = document.getElementById('cb-terms').checked;
      const pwOk = pw.length >= 8 && /\d/.test(pw);
      let ok = true;

      if (!pwOk) { setErr('password', true); showError('err-password', true); ok = false; }
      if (pw !== cpw) { setErr('confirm-pw', true); showError('err-confirm-pw', true); ok = false; }
      if (!terms) {
        document.getElementById('cb-terms-wrap').classList.add('cb-error');
        showError('err-terms', true); ok = false;
      }
      return ok;
    }

    function shakeBtn() {
      btnNext.classList.remove('btn-shake');
      void btnNext.offsetWidth;
      btnNext.classList.add('btn-shake');
      btnNext.addEventListener('animationend', () => btnNext.classList.remove('btn-shake'), { once: true });
    }

    /* ── Navigation ── */
    btnNext.addEventListener('click', () => {
      if (currentStep === 1) {
        if (!validateStep1()) { shakeBtn(); return; }
        currentStep = 2;
        updateUI(2, 'forward');
      } else if (currentStep === 2) {
        if (!validateStep2()) { shakeBtn(); return; }
        currentStep = 3;
        updateUI(3, 'forward');
      } else {
        // Step 3 — submit
        if (!validateStep3()) { shakeBtn(); return; }
        submitForm();
      }
    });

    btnBack.addEventListener('click', () => {
      if (currentStep > 1) {
        currentStep--;
        updateUI(currentStep, 'back');
      }
    });

    /* ── Submit — calls real backend ── */
    function submitForm() {
      btnNext.disabled = true;
      btnNext.innerHTML = '<span class="loading-dots"><span></span><span></span><span></span></span>';
      const payload = {
        company_name: document.getElementById('company-name').value.trim(),
        email:        document.getElementById('email').value.trim(),
        password:     document.getElementById('password').value,
        industry:     document.getElementById('industry').value.trim(),
        company_size: document.getElementById('company-size').value.trim(),
        country:      document.getElementById('country').value.trim(),
        website:      null,
      };
      fetch('/api/v1/auth/signup', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload),
      }).then(res => res.json().then(data => ({ok: res.ok, data}))).then(({ok, data}) => {
        if (ok) { btnNext.innerHTML = '✓ Account created!'; btnNext.classList.add('btn-success'); setTimeout(() => { btnNext.textContent='Redirecting…'; window.location.href='/signin'; }, 1200); }
        else {
          btnNext.disabled=false; btnNext.textContent='Create Account →';
          let detail = data.detail;
          if (Array.isArray(detail)) detail = detail.map(d => d.msg || JSON.stringify(d)).join('; ');
          alert(detail || 'Signup failed.');
        }
      }).catch(() => { btnNext.disabled=false; btnNext.textContent='Create Account →'; alert('Network error.'); });
    }

    /* ══ Eye toggles ══ */
    function bindEye(btnId, inputId, iconId) {
      const btn = document.getElementById(btnId);
      const inp = document.getElementById(inputId);
      const icon = document.getElementById(iconId);
      let shown = false;
      const EYE_ON = `<path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z"/><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z"/>`;
      const EYE_OFF = `<path stroke-linecap="round" stroke-linejoin="round" d="M3.98 8.223A10.477 10.477 0 0 0 1.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.451 10.451 0 0 1 12 4.5c4.756 0 8.773 3.162 10.065 7.498a10.522 10.522 0 0 1-4.293 5.774M6.228 6.228 3 3m3.228 3.228 3.65 3.65m7.894 7.894L21 21m-3.228-3.228-3.65-3.65m0 0a3 3 0 1 0-4.243-4.243m4.242 4.242L9.88 9.88"/>`;
      btn.addEventListener('click', () => {
        shown = !shown;
        inp.type = shown ? 'text' : 'password';
        icon.innerHTML = shown ? EYE_OFF : EYE_ON;
      });
    }
    bindEye('eye-pw', 'password', 'eye-pw-icon');
    bindEye('eye-cpw', 'confirm-pw', 'eye-cpw-icon');

    /* ══ Password strength ══ */
    const pwInput = document.getElementById('password');
    const pwBar = document.getElementById('pw-bar');
    const pwLabel = document.getElementById('pw-label');

    pwInput.addEventListener('input', () => {
      const val = pwInput.value;
      let level = 0, color = '', text = '';
      if (val.length === 0) { level = 0; color = 'var(--text-dim)'; text = ''; }
      else if (val.length < 6) { level = 25; color = 'var(--error-red)'; text = 'WEAK'; }
      else if (val.length < 8) { level = 50; color = 'var(--accent-ember)'; text = 'FAIR'; }
      else if (/(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9])/.test(val) || val.length >= 12) {
        level = 100; color = 'var(--accent-green)'; text = 'EXCELLENT';
      } else { level = 75; color = 'var(--accent-blood)'; text = 'STRONG'; }

      pwBar.style.width = level + '%';
      pwBar.style.background = color;
      pwLabel.textContent = text;
      pwLabel.style.color = color;
    });

    /* ══ Confirm password match ══ */
    const confirmInput = document.getElementById('confirm-pw');
    const matchIcon = document.getElementById('match-icon');

    confirmInput.addEventListener('input', () => {
      const pw = pwInput.value;
      const cpw = confirmInput.value;
      if (cpw === '') { matchIcon.textContent = ''; matchIcon.classList.remove('visible'); return; }
      if (pw === cpw) {
        matchIcon.textContent = '✓';
        matchIcon.style.color = 'var(--accent-green)';
        matchIcon.classList.add('visible');
        confirmInput.classList.remove('has-error');
        showError('err-confirm-pw', false);
      } else {
        matchIcon.textContent = '✕';
        matchIcon.style.color = 'var(--error-red)';
        matchIcon.classList.add('visible');
      }
    });

    /* ══ Terms checkbox clears error ══ */
    document.getElementById('cb-terms').addEventListener('change', () => {
      document.getElementById('cb-terms-wrap').classList.remove('cb-error');
      showError('err-terms', false);
    });

    /* ══ Page load animations ══ */
    window.addEventListener('DOMContentLoaded', () => {
      const left = document.getElementById('panel-left');
      const right = document.getElementById('panel-right');

      left.style.opacity = '1';
      left.style.animation = 'fadeSlideLeft 600ms ease forwards';

      right.style.opacity = '1';
      right.style.animation = 'fadeSlideRight 600ms 100ms ease both';

      typewriter();
    });
