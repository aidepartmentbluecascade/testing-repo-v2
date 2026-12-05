/* NeuralHire — Company Sign In */
document.addEventListener('DOMContentLoaded', function () {
  const brandPanel = document.getElementById('panel-brand');
  const formPanel = document.getElementById('panel-form');
  if (brandPanel) brandPanel.classList.add('panel-left-anim');
  if (formPanel) formPanel.classList.add('panel-right-anim');

  document.querySelectorAll(
    '.form-section-label, .form-title, .form-subtitle, .field-group, #btn-submit'
  ).forEach(function (el, i) {
    el.style.opacity = '0';
    el.style.animationDelay = (300 + i * 80) + 'ms';
    el.classList.add('animate-in');
    el.style.animationFillMode = 'forwards';
  });

  /* Vortex decoration */
  var canvas = document.getElementById('vortex-deco');
  if (canvas && canvas.getContext) {
    var ctx = canvas.getContext('2d');
    var cx = 100, cy = 100;
    [
      [90, 'rgba(192,57,43,0.20)'],
      [70, 'rgba(192,57,43,0.18)'],
      [50, 'rgba(192,57,43,0.15)'],
      [32, 'rgba(192,57,43,0.25)'],
      [14, 'rgba(192,57,43,0.50)'],
    ].forEach(function (r) {
      ctx.beginPath();
      ctx.arc(cx, cy, r[0], 0, Math.PI * 2);
      ctx.strokeStyle = r[1];
      ctx.lineWidth = 0.8;
      ctx.stroke();
    });
    ctx.beginPath();
    ctx.arc(cx, cy, 4, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(192,57,43,0.7)';
    ctx.fill();
  }

  /* Eye toggle */
  var eyeBtn = document.getElementById('eye-toggle');
  var pwdInput = document.getElementById('field-password');
  var eyeOpen = document.getElementById('eye-icon-open');
  var eyeClosed = document.getElementById('eye-icon-closed');
  var pwdVisible = false;
  if (eyeBtn && pwdInput) {
    eyeBtn.addEventListener('click', function () {
      pwdVisible = !pwdVisible;
      pwdInput.type = pwdVisible ? 'text' : 'password';
      if (eyeOpen) eyeOpen.style.display = pwdVisible ? 'none' : 'block';
      if (eyeClosed) eyeClosed.style.display = pwdVisible ? 'block' : 'none';
      eyeBtn.setAttribute('aria-label', pwdVisible ? 'Hide password' : 'Show password');
    });
  }

  var emailInput = document.getElementById('field-email');
  var emailError = document.getElementById('error-email');
  var emailErrorText = document.getElementById('error-email-text');
  var passwordInput = document.getElementById('field-password');
  var passwordError = document.getElementById('error-password');
  var passwordErrorText = document.getElementById('error-password-text');

  function showError(input, errorEl, textEl, msg) {
    if (!input || !errorEl) return;
    input.classList.add('has-error');
    errorEl.classList.add('visible');
    if (textEl) textEl.textContent = msg;
    errorEl.style.animation = 'none';
    void errorEl.offsetWidth;
    errorEl.style.animation = '';
  }

  function clearError(input, errorEl) {
    if (!input || !errorEl) return;
    input.classList.remove('has-error');
    errorEl.classList.remove('visible');
  }

  function validateEmail() {
    var val = emailInput.value.trim();
    if (!val) {
      showError(emailInput, emailError, emailErrorText, 'This field is required');
      return false;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val)) {
      showError(emailInput, emailError, emailErrorText, 'Enter a valid email address');
      return false;
    }
    clearError(emailInput, emailError);
    return true;
  }

  function validatePassword() {
    var val = passwordInput.value;
    if (!val) {
      showError(passwordInput, passwordError, passwordErrorText, 'Password is required');
      return false;
    }
    if (val.length < 6) {
      showError(passwordInput, passwordError, passwordErrorText, 'Password must be at least 6 characters');
      return false;
    }
    clearError(passwordInput, passwordError);
    return true;
  }

  if (emailInput) {
    emailInput.addEventListener('input', function () {
      if (emailInput.classList.contains('has-error') && emailInput.value.trim()) {
        clearError(emailInput, emailError);
      }
    });
    emailInput.addEventListener('blur', validateEmail);
  }
  if (passwordInput) {
    passwordInput.addEventListener('input', function () {
      if (passwordInput.classList.contains('has-error') && passwordInput.value) {
        clearError(passwordInput, passwordError);
      }
    });
    passwordInput.addEventListener('blur', validatePassword);
  }

  var btnSubmit = document.getElementById('btn-submit');
  var form = document.getElementById('signin-form');

  function showApiError(msg) {
    var errEl = document.getElementById('login-api-error');
    if (!errEl && btnSubmit) {
      errEl = document.createElement('p');
      errEl.id = 'login-api-error';
      errEl.style.cssText = 'color:#EF4444;font-size:13px;margin-top:10px;font-family:DM Sans,sans-serif;text-align:center;';
      btnSubmit.parentNode.insertBefore(errEl, btnSubmit.nextSibling);
    }
    if (errEl) errEl.textContent = msg;
  }

  if (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      e.stopImmediatePropagation();

      var emailOk = validateEmail();
      var pwdOk = validatePassword();
      if (!emailOk || !pwdOk) {
        if (btnSubmit) {
          btnSubmit.classList.remove('btn-shake');
          void btnSubmit.offsetWidth;
          btnSubmit.classList.add('btn-shake');
          btnSubmit.addEventListener('animationend', function () {
            btnSubmit.classList.remove('btn-shake');
          }, { once: true });
        }
        return;
      }

      var email = emailInput.value.trim();
      var password = passwordInput.value;

      if (btnSubmit) {
        btnSubmit.disabled = true;
        btnSubmit.innerHTML = '<div class="loading-dots"><span></span><span></span><span></span></div>';
      }

      fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email, password: password })
      })
        .then(function (res) {
          return res.json().then(function (d) { return { ok: res.ok, data: d }; });
        })
        .then(function (result) {
          if (result.ok) {
            localStorage.setItem('nh_token', result.data.access_token);
            localStorage.setItem('nh_company', result.data.company_name || '');
            localStorage.setItem('nh_email', result.data.email || email);
            localStorage.setItem('nh_company_id', result.data.company_id || '');
            if (btnSubmit) {
              btnSubmit.classList.add('btn-success');
              btnSubmit.innerHTML = '&#10003; Signed in &mdash; redirecting...';
            }
            setTimeout(function () { window.location.href = '/dashboard'; }, 800);
          } else {
            if (btnSubmit) {
              btnSubmit.disabled = false;
              btnSubmit.innerHTML = 'Sign In &rarr;';
            }
            var detail = result.data.detail;
            if (Array.isArray(detail)) {
              detail = detail.map(function (d) { return d.msg || JSON.stringify(d); }).join('; ');
            }
            showApiError(detail || 'Login failed. Check your credentials.');
          }
        })
        .catch(function () {
          if (btnSubmit) {
            btnSubmit.disabled = false;
            btnSubmit.innerHTML = 'Sign In &rarr;';
          }
          showApiError('Network error — is the server running on this port?');
        });
    });
  }

  var forgot = document.getElementById('link-forgot');
  if (forgot) {
    forgot.addEventListener('click', function (e) {
      e.preventDefault();
      showApiError('Password reset is not available yet. Contact support or create a new account.');
    });
  }

  var register = document.getElementById('link-register');
  if (register) {
    register.addEventListener('click', function (e) {
      e.preventDefault();
      window.location.href = '/signup';
    });
  }
});
