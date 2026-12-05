(() => {
  const token = localStorage.getItem('nh_admin_token');
  if (!token) {
    location.href = '/admin/signin';
    return;
  }

  const emailEl = document.getElementById('adminEmail');
  const storedEmail = localStorage.getItem('nh_admin_email');
  if (emailEl && storedEmail) emailEl.textContent = storedEmail;

  const headers = () => ({
    Authorization: 'Bearer ' + token,
    'Content-Type': 'application/json',
  });

  function money(n) {
    return '$' + Number(n || 0).toLocaleString();
  }

  async function api(path, options) {
    const res = await fetch(path, options);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) {
      localStorage.removeItem('nh_admin_token');
      location.href = '/admin/signin';
      throw new Error('Unauthorized');
    }
    if (!res.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  async function loadStats() {
    const stats = await api('/api/v1/admin/stats', { headers: headers() });
    document.getElementById('statTotal').textContent = stats.total_companies;
    document.getElementById('statActive').textContent = stats.active_companies;
    document.getElementById('statSuspended').textContent = stats.suspended_companies;
    document.getElementById('statMrr').textContent = money(stats.estimated_mrr_usd);
    document.getElementById('statArr').textContent = money(stats.estimated_arr_usd);
    const collectedEl = document.getElementById('statCollected');
    if (collectedEl) collectedEl.textContent = money(stats.collected_revenue_usd || 0);

    const board = document.getElementById('planBoard');
    const byPlan = stats.companies_by_plan || {};
    const prices = stats.plan_prices_usd || {};
    const limits = stats.plan_limits || {};
    board.innerHTML = ['starter', 'growth', 'enterprise'].map((plan) => {
      const count = byPlan[plan] || 0;
      const price = prices[plan] || 0;
      const limit = limits[plan] || 0;
      return `<div class="plan-card">
        <div class="name">${plan.charAt(0).toUpperCase() + plan.slice(1)}</div>
        <div class="meta">${count} active companies · ${money(price)}/mo · ${limit} interviews</div>
        <div class="meta" style="margin-top:6px">Board MRR from this plan: ${money(count * price)}</div>
      </div>`;
    }).join('');
  }

  async function loadCompanies() {
    const search = document.getElementById('search').value.trim();
    const plan = document.getElementById('planFilter').value;
    const accountStatus = document.getElementById('statusFilter').value;
    const qs = new URLSearchParams();
    if (search) qs.set('search', search);
    if (plan) qs.set('plan', plan);
    if (accountStatus) qs.set('account_status', accountStatus);
    const data = await api('/api/v1/admin/companies?' + qs.toString(), { headers: headers() });
    const body = document.getElementById('companyBody');
    const rows = data.companies || [];
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty">No companies found.</td></tr>';
      return;
    }
    body.innerHTML = rows.map((c) => {
      const active = c.is_active !== false;
      return `<tr data-id="${c.id}">
        <td>
          <div class="company-name">${c.company_name || '—'}</div>
          <div class="company-email">${c.email || ''}${c.country ? ' · ' + c.country : ''}</div>
        </td>
        <td>
          <span class="badge badge-plan">${c.plan}</span>
          <div class="company-email" style="margin-top:6px">
            <select class="plan-select" data-action="plan" data-id="${c.id}">
              <option value="starter" ${c.plan === 'starter' ? 'selected' : ''}>Starter</option>
              <option value="growth" ${c.plan === 'growth' ? 'selected' : ''}>Growth</option>
              <option value="enterprise" ${c.plan === 'enterprise' ? 'selected' : ''}>Enterprise</option>
            </select>
          </div>
        </td>
        <td>${c.monthly_count || 0} / ${c.monthly_limit || 0}</td>
        <td>${money(c.plan_price_usd)}/mo</td>
        <td><span class="badge ${active ? 'badge-active' : 'badge-suspended'}">${active ? 'Active' : 'Suspended'}</span></td>
        <td class="actions">
          <button class="btn ghost" data-action="toggle" data-id="${c.id}" data-active="${active}">${active ? 'Suspend' : 'Restore'}</button>
          <button class="btn danger" data-action="remove" data-id="${c.id}">Remove access</button>
        </td>
      </tr>`;
    }).join('');
  }

  async function onPlanChange(e) {
    const planSelect = e.target.closest('select[data-action="plan"]');
    if (!planSelect) return;
    try {
      await api('/api/v1/admin/companies/' + planSelect.dataset.id + '/plan', {
        method: 'PATCH',
        headers: headers(),
        body: JSON.stringify({ plan: planSelect.value }),
      });
      await Promise.all([loadStats(), loadCompanies()]);
    } catch (err) {
      alert(err.message || 'Plan update failed');
      await loadCompanies();
    }
  }

  async function onButtonClick(e) {
    const btn = e.target.closest('button[data-action]');
    if (!btn) return;
    e.preventDefault();
    const id = btn.dataset.id;
    const action = btn.dataset.action;
    try {
      if (action === 'toggle') {
        const currentlyActive = btn.dataset.active === 'true';
        await api('/api/v1/admin/companies/' + id + '/active', {
          method: 'PATCH',
          headers: headers(),
          body: JSON.stringify({ is_active: !currentlyActive }),
        });
      }
      if (action === 'remove') {
        if (!confirm('Remove login access for this company? They will be suspended and cannot sign in.')) return;
        await api('/api/v1/admin/companies/' + id + '/remove-access', {
          method: 'POST',
          headers: headers(),
        });
      }
      await Promise.all([loadStats(), loadCompanies()]);
    } catch (err) {
      alert(err.message || 'Action failed');
    }
  }

  document.getElementById('logoutBtn').addEventListener('click', () => {
    localStorage.removeItem('nh_admin_token');
    localStorage.removeItem('nh_admin_email');
    location.href = '/admin/signin';
  });
  // Plan select must only react to change — click was reloading the table and killing the dropdown.
  document.getElementById('companyBody').addEventListener('change', onPlanChange);
  document.getElementById('companyBody').addEventListener('click', onButtonClick);

  let searchTimer = null;
  ['search', 'planFilter', 'statusFilter'].forEach((id) => {
    document.getElementById(id).addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadCompanies, 250);
    });
    document.getElementById(id).addEventListener('change', loadCompanies);
  });

  Promise.all([loadStats(), loadCompanies()]).catch((err) => {
    const body = document.getElementById('companyBody');
    if (body) body.innerHTML = `<tr><td colspan="6" class="empty">${err.message || 'Failed to load'}</td></tr>`;
  });
})();
