/**
 * HeaLU Core UI & Global Emergency Simulation Handler
 */
(function () {
  window.HeaLU = {
    getCsrfToken() {
      const el = document.querySelector('meta[name="csrf-token"]');
      if (el) return el.getAttribute('content');
      const match = document.cookie.match(/csrftoken=([^;]+)/);
      return match ? decodeURIComponent(match[1]) : '';
    },

    initLucide() {
      if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
      }
    },

    initClock() {
      const clockEl = document.getElementById('healu-live-clock');
      const dateEl = document.getElementById('healu-live-date');
      if (!clockEl && !dateEl) return;

      const update = () => {
        const now = new Date();
        if (clockEl) {
          clockEl.textContent = now.toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
          });
        }
        if (dateEl) {
          dateEl.textContent = now.toLocaleDateString([], {
            weekday: 'short',
            year: 'numeric',
            month: 'short',
            day: 'numeric',
          });
        }
      };
      update();
      setInterval(update, 1000);
    },

    initSidebar() {
      const sidebar = document.getElementById('healu-sidebar');
      const overlay = document.getElementById('sidebar-overlay');
      const toggleBtn = document.getElementById('mobile-menu-toggle');
      if (!sidebar || !toggleBtn) return;

      const close = () => {
        sidebar.classList.remove('open');
        if (overlay) overlay.classList.remove('open');
      };

      toggleBtn.addEventListener('click', () => {
        sidebar.classList.toggle('open');
        if (overlay) overlay.classList.toggle('open');
      });

      if (overlay) overlay.addEventListener('click', close);
    },

    initDropdowns() {
      const notifBtn = document.getElementById('notif-dropdown-btn');
      const notifPanel = document.getElementById('notif-dropdown-panel');
      if (notifBtn && notifPanel) {
        notifBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          notifPanel.classList.toggle('open');
        });
        document.addEventListener('click', (e) => {
          if (!notifPanel.contains(e.target) && e.target !== notifBtn) {
            notifPanel.classList.remove('open');
          }
        });
      }
    },

    async triggerEmergency(eventType, isSimulated = true, extraVitals = {}) {
      try {
        const resp = await fetch('/alerts/api/simulate/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': this.getCsrfToken(),
          },
          body: JSON.stringify({
            event_type: eventType,
            is_simulated: isSimulated,
            ...extraVitals,
          }),
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          alert(data.error || 'Unable to trigger emergency alert.');
          return null;
        }
        this.showEmergencyModal(data);
        return data;
      } catch (err) {
        console.error('Emergency trigger failed:', err);
        alert('Network error while triggering emergency alert.');
        return null;
      }
    },

    showEmergencyModal(data) {
      const modal = document.getElementById('global-emergency-modal');
      if (!modal) return;
      const ev = data.event;
      document.getElementById('em-modal-title').textContent = ev.title;
      document.getElementById('em-modal-desc').textContent = ev.description;
      document.getElementById('em-modal-mode').textContent = ev.is_simulated
        ? 'SIMULATED PROTOTYPE EVENT'
        : 'MANUAL SOS DISPATCH';
      document.getElementById('em-modal-vitals').textContent =
        `HR: ${ev.heart_rate ?? '--'} BPM  |  SpO2: ${ev.spo2 ?? '--'}%  |  Temp: ${ev.temperature ?? '--'}°C`;

      const contactsList = document.getElementById('em-modal-contacts');
      contactsList.innerHTML = '';
      if (data.contacts_notified && data.contacts_notified.length) {
        data.contacts_notified.forEach((c) => {
          const li = document.createElement('li');
          li.textContent = `${c.name} (${c.relationship}) — ${c.phone} [${c.channel}]`;
          contactsList.appendChild(li);
        });
      } else {
        const li = document.createElement('li');
        li.textContent = 'No emergency contacts registered yet (add contacts in Settings).';
        contactsList.appendChild(li);
      }

      const cgEl = document.getElementById('em-modal-caregivers');
      if (data.caregivers_notified && data.caregivers_notified.length) {
        cgEl.textContent = `Caregiver notification sent to: ${data.caregivers_notified.map((g) => g.name).join(', ')}`;
      } else {
        cgEl.textContent = 'Caregiver notification logged in platform alert feed (no external caregiver linked yet).';
      }

      modal.classList.add('open');
    },

    closeEmergencyModal(reloadAfter = false) {
      const modal = document.getElementById('global-emergency-modal');
      if (modal) modal.classList.remove('open');
      if (reloadAfter) window.location.reload();
    },
  };

  document.addEventListener('DOMContentLoaded', () => {
    window.HeaLU.initLucide();
    window.HeaLU.initClock();
    window.HeaLU.initSidebar();
    window.HeaLU.initDropdowns();
  });
})();
