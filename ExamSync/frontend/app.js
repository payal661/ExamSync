/**
 * app.js — ExamSync shared application logic
 * ============================================
 * Cognito authentication, API access, rendering and UI helpers.
 *
 * API routes used (API Gateway, stage "prod"):
 *   POST /upload-url       -> getUploadUrl     (admin)
 *   GET  /my-exams         -> getMyExams       (student)
 *   GET  /exams            -> getAllExams      (admin)
 *   PUT  /exams/{examId}   -> updateExam       (admin)
 *
 * The amazon-cognito-identity-js SDK must be loaded before this script.
 */

const CONFIG = {
  region:     'ap-southeast-2',
  userPoolId: 'ap-southeast-2_PywNaKg1I',
  clientId:   '684i10hdc80g14s3s7osfck26i',
  apiBaseUrl: 'https://05u4fsgtt8.execute-api.ap-southeast-2.amazonaws.com/prod',
};

// ═══════════════════════════════════════════════════════════════════════════════
// Safe rendering + toast helpers
// ═══════════════════════════════════════════════════════════════════════════════
function _esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

function showToast(message, type = 'info', duration = 4000) {
  const container = document.getElementById('toastContainer');
  if (!container) return;

  const icons = {
    success: 'fa-check-circle',
    error: 'fa-exclamation-circle',
    info: 'fa-info-circle',
    warning: 'fa-exclamation-triangle',
  };
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;

  const icon = document.createElement('i');
  icon.className = `fas ${icons[type] || icons.info}`;
  const text = document.createElement('span');
  text.textContent = String(message ?? '');
  toast.append(icon, text);
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.animation = 'toastOut 0.3s ease forwards';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

function _errorMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (typeof data.error === 'string') return data.error;
  if (Array.isArray(data.errors)) return data.errors.join(' ');
  return data.message || fallback;
}

/** Call the API with the signed-in user's ID token. */
async function apiRequest(path, options = {}) {
  const init = {
    method: options.method || 'GET',
    headers: window.authFunctions.getAuthHeaders(),
  };
  if (options.body !== undefined) {
    init.body = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
  }

  const response = await fetch(`${CONFIG.apiBaseUrl}${path}`, init);
  let data = null;
  try { data = await response.json(); } catch { /* empty or non-JSON body */ }

  if (response.status === 401) {
    window.authFunctions.signOut();
    throw new Error('Your session has expired. Please sign in again.');
  }
  if (!response.ok) {
    throw new Error(_errorMessage(data, `Request failed (HTTP ${response.status}).`));
  }
  return data || {};
}

// ═══════════════════════════════════════════════════════════════════════════════
// Authentication (Amazon Cognito)
// ═══════════════════════════════════════════════════════════════════════════════
function _getUserPool() {
  if (typeof AmazonCognitoIdentity === 'undefined') {
    throw new Error('The Cognito SDK could not be loaded. Check your internet connection.');
  }
  return new AmazonCognitoIdentity.CognitoUserPool({
    UserPoolId: CONFIG.userPoolId,
    ClientId:   CONFIG.clientId,
  });
}

function _decodeJwt(token) {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(decodeURIComponent(escape(atob(base64))));
  } catch {
    return {};
  }
}

function _normalizeGroups(value) {
  if (Array.isArray(value)) return value.map(String);
  if (typeof value !== 'string') return [];
  return value.replace(/^\[|\]$/g, '').split(/[,\s]+/).filter(Boolean);
}

function _clearSession() {
  ['examsync_token', 'examsync_claims', 'examsync_role']
    .forEach((key) => sessionStorage.removeItem(key));
}

function _sessionIsValid() {
  const token = sessionStorage.getItem('examsync_token');
  if (!token) return false;
  const claims = _decodeJwt(token);
  return Boolean(claims.exp && claims.exp * 1000 > Date.now() + 30000);
}

/** Friendly text for the most common Cognito errors. */
function _cognitoError(error) {
  const code = error && (error.code || error.name);
  const map = {
    NotAuthorizedException: 'Incorrect email or password.',
    UserNotFoundException: 'No account found for this email.',
    UserNotConfirmedException: 'Your account is not confirmed yet. Please contact the administrator.',
    UsernameExistsException: 'An account with this email already exists.',
    InvalidPasswordException: 'Password must have 8+ characters with upper case, lower case and a number.',
    InvalidParameterException: error && error.message ? error.message : 'Invalid details. Please check the form.',
  };
  return new Error(map[code] || (error && error.message) || 'Something went wrong. Please try again.');
}

window.authFunctions = {
  /** Sign in, keep only the ID token + claims, then redirect by role. */
  signIn(email, password, expectedRole) {
    return new Promise((resolve, reject) => {
      let pool;
      try { pool = _getUserPool(); } catch (error) { reject(error); return; }

      const user = new AmazonCognitoIdentity.CognitoUser({ Username: email, Pool: pool });
      const authDetails = new AmazonCognitoIdentity.AuthenticationDetails({ Username: email, Password: password });

      user.authenticateUser(authDetails, {
        onSuccess: (session) => {
          const idToken  = session.getIdToken().getJwtToken();
          const claims   = _decodeJwt(idToken);
          const groups   = _normalizeGroups(claims['cognito:groups']);
          const userRole = groups.includes('admin') ? 'admin' : 'student';

          if (expectedRole && expectedRole !== userRole) {
            try { user.signOut(); } catch { /* ignore */ }
            reject(new Error(`This account is not registered as ${expectedRole}. Please select the correct role.`));
            return;
          }

          sessionStorage.setItem('examsync_token', idToken);
          sessionStorage.setItem('examsync_claims', JSON.stringify(claims));
          sessionStorage.setItem('examsync_role', userRole);

          resolve({ userRole, claims });
          window.location.href = userRole === 'admin' ? 'admin.html' : 'student.html';
        },
        onFailure: (error) => reject(_cognitoError(error)),
        newPasswordRequired: () => reject(new Error(
          'A password change is required. Ask the administrator to set a permanent password.'
        )),
      });
    });
  },

  /** Register a student (course + semester are stored as Cognito custom attributes). */
  signUp(name, rollNumber, email, password, course, semester) {
    return new Promise((resolve, reject) => {
      let pool;
      try { pool = _getUserPool(); } catch (error) { reject(error); return; }

      const attrs = [
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'email', Value: email }),
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'name', Value: name }),
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'custom:role', Value: 'student' }),
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'custom:course', Value: course }),
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'custom:semester', Value: String(semester) }),
        new AmazonCognitoIdentity.CognitoUserAttribute({ Name: 'custom:rollNumber', Value: rollNumber }),
      ];
      pool.signUp(email, password, attrs, null, (error, result) => {
        if (error) reject(_cognitoError(error));
        else resolve(result);
      });
    });
  },

  signOut() {
    try {
      const user = _getUserPool().getCurrentUser();
      if (user) user.signOut();
    } catch { /* the local session is cleared below anyway */ }
    _clearSession();
    window.location.href = 'index.html';
  },

  getCurrentUser() {
    if (!_sessionIsValid()) {
      _clearSession();
      return null;
    }
    const raw = sessionStorage.getItem('examsync_claims');
    try { return raw ? JSON.parse(raw) : null; } catch { return null; }
  },

  /**
   * API Gateway's Cognito authorizer expects the raw ID token in the
   * Authorization header (no "Bearer " prefix).
   */
  getAuthHeaders() {
    const token = sessionStorage.getItem('examsync_token');
    return token
      ? { Authorization: token, 'Content-Type': 'application/json' }
      : { 'Content-Type': 'application/json' };
  },

  checkAuth(requiredRole) {
    const role = sessionStorage.getItem('examsync_role');
    if (!_sessionIsValid()) {
      _clearSession();
      window.location.href = 'index.html';
      return false;
    }
    if (requiredRole && role !== requiredRole) {
      window.location.href = role === 'admin' ? 'admin.html' : 'student.html';
      return false;
    }
    return true;
  },
};

// ═══════════════════════════════════════════════════════════════════════════════
// Student dashboard
// ═══════════════════════════════════════════════════════════════════════════════
window.studentFunctions = {
  _exams: [],
  _countdownInterval: null,

  async init() {
    if (!window.authFunctions.checkAuth('student')) return;
    const claims = window.authFunctions.getCurrentUser();
    const name   = claims?.name || claims?.email || 'Student';
    const course = claims?.['custom:course'] || '';
    const sem    = claims?.['custom:semester'] || '';

    const el = (id) => document.getElementById(id);
    if (el('studentName'))     el('studentName').textContent     = name;
    if (el('studentInitials')) el('studentInitials').textContent = _initials(name);
    if (el('studentCourse'))   el('studentCourse').textContent   = course || 'Course not set';
    if (el('studentSemester')) el('studentSemester').textContent = sem ? `Semester ${sem}` : 'Semester not set';
    if (el('greetingName'))    el('greetingName').textContent    = name.split(' ')[0];
    if (el('currentDate')) {
      el('currentDate').textContent = new Date().toLocaleDateString('en-IN', {
        weekday: 'long', year: 'numeric', month: 'long', day: 'numeric',
      });
    }

    await this.loadExams();
  },

  async loadExams() {
    const loadingEl = document.getElementById('examsLoading');
    const tableEl   = document.getElementById('examsTable');
    const emptyEl   = document.getElementById('examsEmpty');
    if (loadingEl) loadingEl.style.display = 'block';
    if (tableEl)   tableEl.style.display   = 'none';
    if (emptyEl)   emptyEl.style.display   = 'none';

    try {
      const data = await apiRequest('/my-exams');
      this._exams = Array.isArray(data.exams) ? data.exams : [];
    } catch (error) {
      this._exams = [];
      showToast(error.message || 'Failed to load exams.', 'error');
    }

    if (loadingEl) loadingEl.style.display = 'none';
    this.renderStats(this._exams);
    this.renderUpcoming(this._exams);

    if (this._exams.length === 0) {
      if (emptyEl) emptyEl.style.display = 'flex';
    } else {
      if (tableEl) tableEl.style.display = 'block';
      this.renderExamTable(this._exams);
      this.startCountdowns();
    }
  },

  renderStats(exams) {
    const today = _todayString();
    const in7   = _addDaysString(7);
    const active   = exams.filter((e) => e.status !== 'cancelled');
    const upcoming = active.filter((e) => e.date > today && e.date <= in7).length;
    const todayEx  = active.filter((e) => e.date === today).length;
    const done     = exams.filter((e) => e.date < today).length;

    const setEl = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setEl('statTotal',    exams.length);
    setEl('statUpcoming', upcoming);
    setEl('statToday',    todayEx);
    setEl('statDone',     done);
  },

  renderUpcoming(exams) {
    const container = document.getElementById('upcomingExams');
    if (!container) return;
    const today = _todayString();
    const next3 = exams.filter((e) => e.status !== 'cancelled' && e.date >= today).slice(0, 3);

    if (next3.length === 0) {
      container.innerHTML = '<p style="color:var(--text-muted);text-align:center;padding:20px;">No upcoming exams.</p>';
      return;
    }

    container.innerHTML = next3.map((e, i) => `
      <div class="upcoming-card" style="animation-delay:${i * 0.1}s">
        <div class="upcoming-left">
          <div class="upcoming-date">${_esc(_formatDate(e.date))}</div>
          <div class="upcoming-time"><i class="fas fa-clock"></i> ${_esc(e.startTime)} IST</div>
        </div>
        <div class="upcoming-center">
          <div class="upcoming-subject">${_esc(e.subject)}</div>
          <div class="upcoming-venue"><i class="fas fa-map-marker-alt"></i> ${_esc(e.venue)}</div>
        </div>
        <div class="upcoming-right">
          ${_statusBadge(e.status)}
          <div class="countdown" data-exam-dt="${_esc(_examIso(e))}">
            <span class="countdown-timer">Calculating...</span>
          </div>
        </div>
      </div>`).join('');
  },

  renderExamTable(exams) {
    const tbody = document.getElementById('examsTbody');
    if (!tbody) return;
    const today = _todayString();

    tbody.innerHTML = exams.map((e) => `
      <tr class="${e.date < today ? 'row-past' : ''}">
        <td><span class="subject-pill">${_esc(e.subject)}</span></td>
        <td>${_esc(_formatDate(e.date))}</td>
        <td><span class="time-chip"><i class="fas fa-clock"></i> ${_esc(e.startTime)}</span></td>
        <td><i class="fas fa-map-marker-alt" style="color:var(--primary);margin-right:6px;"></i>${_esc(e.venue)}</td>
        <td>${_statusBadge(e.status)}</td>
      </tr>`).join('');
  },

  startCountdowns() {
    if (this._countdownInterval) clearInterval(this._countdownInterval);
    const tick = () => {
      document.querySelectorAll('.countdown-timer').forEach((el) => {
        const wrapper = el.closest('.countdown');
        if (!wrapper) return;
        const diff = new Date(wrapper.dataset.examDt).getTime() - Date.now();
        el.textContent = diff <= 0 ? 'Exam started' : _formatCountdown(diff);
        el.style.color = diff < 3600000 ? '#ef4444' : diff < 86400000 ? '#f59e0b' : '#10b981';
      });
    };
    tick();
    this._countdownInterval = setInterval(tick, 1000);
  },
};

// ═══════════════════════════════════════════════════════════════════════════════
// Admin dashboard
// ═══════════════════════════════════════════════════════════════════════════════
window.adminFunctions = {
  _exams: [],
  _editingExamId: null,
  _selectedFile: null,

  async init() {
    if (!window.authFunctions.checkAuth('admin')) return;
    const claims = window.authFunctions.getCurrentUser();
    const name   = claims?.name || claims?.email || 'Admin';
    const el = (id) => document.getElementById(id);
    if (el('adminName'))     el('adminName').textContent     = name;
    if (el('adminInitials')) el('adminInitials').textContent = _initials(name);
    if (el('greetingName'))  el('greetingName').textContent  = name.split(' ')[0];
    if (el('currentDate')) {
      el('currentDate').textContent = new Date().toLocaleDateString('en-IN', {
        weekday: 'long', year: 'numeric', month: 'long', day: 'numeric',
      });
    }
    this.setupDragDrop();
    this.renderLogs();
    await this.loadAllExams();
  },

  // ── CSV upload: browser -> pre-signed S3 URL -> S3 event -> uploadTimetable Lambda ──
  async uploadCSV(file) {
    const progressBar  = document.getElementById('uploadProgress');
    const progressFill = document.getElementById('progressFill');
    const statusEl     = document.getElementById('uploadStatus');
    const reset = () => {
      if (progressBar)  progressBar.style.display = 'none';
      if (progressFill) progressFill.style.width = '0%';
      if (statusEl)     statusEl.textContent = '';
    };

    if (file.size > 2 * 1024 * 1024) {
      showToast('CSV is larger than 2 MB. Split the timetable into smaller files.', 'error');
      return;
    }
    if (progressBar)  progressBar.style.display = 'block';
    if (progressFill) progressFill.style.width = '15%';
    if (statusEl)     statusEl.textContent = 'Preparing secure upload...';

    let uploadData;
    try {
      uploadData = await apiRequest('/upload-url', { method: 'POST', body: {} });
    } catch (error) {
      showToast(error.message || 'Could not get an upload URL.', 'error');
      reset();
      return;
    }

    if (progressFill) progressFill.style.width = '45%';
    if (statusEl)     statusEl.textContent = 'Uploading CSV to Amazon S3...';

    try {
      const response = await fetch(uploadData.uploadUrl, {
        method: 'PUT',
        headers: { 'Content-Type': 'text/csv' },
        body: file,
      });
      if (!response.ok) throw new Error(`S3 upload failed (HTTP ${response.status}).`);
    } catch (error) {
      showToast(error.message || 'Upload failed.', 'error');
      reset();
      return;
    }

    if (progressFill) progressFill.style.width = '100%';
    if (statusEl)     statusEl.textContent = 'Uploaded. Lambda is processing the timetable...';
    showToast('CSV uploaded. Exams will appear in a few seconds.', 'success');

    this._selectedFile = null;
    // The Lambda runs asynchronously, so refresh the list a couple of times.
    setTimeout(() => this.loadAllExams(), 3500);
    setTimeout(() => this.loadAllExams(), 8000);
    setTimeout(reset, 8000);
  },

  setupDragDrop() {
    const zone  = document.getElementById('dropZone');
    const input = document.getElementById('csvFileInput');
    if (!zone || !input) return;

    zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('drag-over'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
    zone.addEventListener('drop', (e) => {
      e.preventDefault();
      zone.classList.remove('drag-over');
      const file = e.dataTransfer.files[0];
      if (file) this._handleFileSelect(file);
    });
    zone.addEventListener('click', () => input.click());
    input.addEventListener('change', () => {
      if (input.files[0]) this._handleFileSelect(input.files[0]);
    });
  },

  _handleFileSelect(file) {
    if (!file.name.toLowerCase().endsWith('.csv')) {
      showToast('Please select a .csv file.', 'error');
      return;
    }
    this._selectedFile = file;
    const infoEl = document.getElementById('fileInfo');
    const nameEl = document.getElementById('fileName');
    const sizeEl = document.getElementById('fileSize');
    if (infoEl) infoEl.style.display = 'flex';
    if (nameEl) nameEl.textContent = file.name;
    if (sizeEl) sizeEl.textContent = `${(file.size / 1024).toFixed(1)} KB`;
    showToast(`"${file.name}" selected. Click Upload & Process to continue.`, 'info');
  },

  async triggerUpload() {
    if (!this._selectedFile) {
      showToast('Please select a CSV file first.', 'warning');
      return;
    }
    const file = this._selectedFile;
    await this.uploadCSV(file);
    const infoEl = document.getElementById('fileInfo');
    if (infoEl) infoEl.style.display = 'none';
    const input = document.getElementById('csvFileInput');
    if (input) input.value = '';
  },

  // ── Exams table ────────────────────────────────────────────────────────────
  async loadAllExams() {
    try {
      const data = await apiRequest('/exams');
      this._exams = Array.isArray(data.exams) ? data.exams : [];
      this._exams.sort((a, b) => `${a.date} ${a.startTime}`.localeCompare(`${b.date} ${b.startTime}`));
      this.renderAdminStats(this._exams);
      this.renderAdminTable(this._exams);
    } catch (error) {
      showToast(error.message || 'Failed to load exams.', 'error');
    }
  },

  renderAdminStats(exams) {
    const today    = _todayString();
    const courses  = new Set(exams.map((e) => e.course).filter(Boolean)).size;
    const upcoming = exams.filter((e) => e.date >= today && e.status !== 'cancelled').length;
    const active   = exams.filter((e) => ['scheduled', 'rescheduled'].includes(e.status)).length;
    const setEl = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setEl('statTotalExams', exams.length);
    setEl('statCourses',    courses);
    setEl('statActive',     active);
    setEl('statUpcoming',   upcoming);
  },

  renderAdminTable(exams) {
    const tbody = document.getElementById('adminExamsTbody');
    if (!tbody) return;
    if (exams.length === 0) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--text-muted);padding:40px;">No exams yet. Upload a CSV to get started.</td></tr>';
      return;
    }

    tbody.innerHTML = exams.map((e) => `
      <tr>
        <td><span class="subject-pill">${_esc(e.subject)}</span></td>
        <td><span class="course-tag">${_esc(e.course)}</span></td>
        <td>Sem ${_esc(e.semester)}</td>
        <td>${_esc(_formatDate(e.date))}</td>
        <td><span class="time-chip"><i class="fas fa-clock"></i> ${_esc(e.startTime)}</span></td>
        <td>${_esc(e.venue)}</td>
        <td>${_statusBadge(e.status)}</td>
        <td>
          <div class="action-btns">
            <button class="action-btn edit-btn" data-edit-exam="${_esc(e.examId)}" title="Edit exam" aria-label="Edit ${_esc(e.subject)}">
              <i class="fas fa-edit"></i>
            </button>
            <button class="action-btn cancel-btn" data-cancel-exam="${_esc(e.examId)}" title="Cancel exam"
              aria-label="Cancel ${_esc(e.subject)}" ${e.status === 'cancelled' ? 'disabled' : ''}>
              <i class="fas fa-ban"></i>
            </button>
          </div>
        </td>
      </tr>`).join('');

    tbody.querySelectorAll('[data-edit-exam]').forEach((btn) => {
      btn.addEventListener('click', () => this.openEditModal(btn.dataset.editExam));
    });
    tbody.querySelectorAll('[data-cancel-exam]').forEach((btn) => {
      btn.addEventListener('click', () => this.confirmCancel(btn.dataset.cancelExam));
    });
  },

  // ── Edit / cancel ──────────────────────────────────────────────────────────
  openEditModal(examId) {
    const exam = this._exams.find((e) => e.examId === examId);
    if (!exam) return;
    this._editingExamId = examId;
    const el = (id) => document.getElementById(id);
    if (el('editSubject')) el('editSubject').value = exam.subject   || '';
    if (el('editDate'))    el('editDate').value    = exam.date      || '';
    if (el('editTime'))    el('editTime').value    = exam.startTime || '';
    if (el('editVenue'))   el('editVenue').value   = exam.venue     || '';
    if (el('editStatus'))  el('editStatus').value  = exam.status    || 'scheduled';
    if (el('editModal'))   el('editModal').classList.add('active');
  },

  closeEditModal() {
    const modal = document.getElementById('editModal');
    if (modal) modal.classList.remove('active');
    this._editingExamId = null;
  },

  async saveEdit() {
    if (!this._editingExamId) return;
    const el = (id) => document.getElementById(id);
    const payload = {
      subject:   (el('editSubject')?.value || '').trim(),
      date:      el('editDate')?.value || '',
      startTime: el('editTime')?.value || '',
      venue:     (el('editVenue')?.value || '').trim(),
      status:    el('editStatus')?.value || 'scheduled',
    };
    if (!payload.subject || !payload.date || !payload.startTime || !payload.venue) {
      showToast('Subject, date, time and venue are required.', 'warning');
      return;
    }

    const saveBtn = el('saveEditBtn');
    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.innerHTML = '<span class="loading-spinner"></span> Saving...';
    }
    try {
      const result = await apiRequest(`/exams/${encodeURIComponent(this._editingExamId)}`, {
        method: 'PUT',
        body: payload,
      });
      this._toastUpdateResult(result);
      this.closeEditModal();
      await this.loadAllExams();
    } catch (error) {
      showToast(error.message || 'Update failed.', 'error');
    } finally {
      if (saveBtn) {
        saveBtn.disabled = false;
        saveBtn.innerHTML = '<i class="fas fa-save"></i> Save Changes';
      }
    }
  },

  confirmCancel(examId) {
    const exam = this._exams.find((e) => e.examId === examId);
    if (!exam) return;
    if (!window.confirm(`Cancel "${exam.subject}"? Every affected student will be emailed.`)) return;
    this.updateExam(examId, { status: 'cancelled' });
  },

  async updateExam(examId, data) {
    try {
      const result = await apiRequest(`/exams/${encodeURIComponent(examId)}`, { method: 'PUT', body: data });
      this._toastUpdateResult(result);
      await this.loadAllExams();
    } catch (error) {
      showToast(error.message || 'Update failed.', 'error');
    }
  },

  _toastUpdateResult(result) {
    const sent   = result.notifications?.sent || 0;
    const failed = result.notifications?.failed || 0;
    if (failed) showToast(`Exam updated. ${sent} student(s) emailed, ${failed} email(s) failed.`, 'warning', 6000);
    else if (sent) showToast(`Exam updated. ${sent} student(s) emailed.`, 'success');
    else showToast('Exam updated.', 'success');
  },

  // ── Activity panel ─────────────────────────────────────────────────────────
  // Reminder activity is written to Amazon CloudWatch Logs by the Lambda functions.
  renderLogs() {
    const html = `
      <div class="log-entry">
        <div class="log-icon log-normal"><i class="fas fa-cloud"></i></div>
        <div class="log-info">
          <div class="log-subject">Reminders run automatically every 10 minutes</div>
          <div class="log-meta">Amazon EventBridge triggers the sendReminders Lambda. 1-day and 1-hour emails are sent through Amazon SES.</div>
        </div>
        <div class="log-status log-ok">active</div>
      </div>
      <div class="log-entry">
        <div class="log-icon log-update"><i class="fas fa-file-alt"></i></div>
        <div class="log-info">
          <div class="log-subject">Detailed delivery logs</div>
          <div class="log-meta">Open CloudWatch → Log groups → /aws/lambda/sendReminders to see every email sent.</div>
        </div>
        <div class="log-status log-ok">cloudwatch</div>
      </div>`;
    ['logsContainer', 'logsContainerDash'].forEach((id) => {
      const container = document.getElementById(id);
      if (container) container.innerHTML = html;
    });
  },
};

// ═══════════════════════════════════════════════════════════════════════════════
// Formatting helpers (everything is shown in IST, matching the backend)
// ═══════════════════════════════════════════════════════════════════════════════
function _initials(name) {
  return String(name || '?').trim().split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase() || '?';
}

function _todayString() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}

function _addDaysString(days) {
  return new Date(Date.now() + days * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}

function _formatDate(dateString) {
  if (!dateString) return '—';
  const date = new Date(`${dateString}T00:00:00+05:30`);
  if (Number.isNaN(date.getTime())) return dateString;
  return date.toLocaleDateString('en-IN', {
    weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata',
  });
}

function _examIso(exam) {
  const date = new Date(`${exam.date}T${exam.startTime}:00+05:30`);
  return Number.isNaN(date.getTime()) ? '' : date.toISOString();
}

function _formatCountdown(ms) {
  const total   = Math.max(0, Math.floor(ms / 1000));
  const days    = Math.floor(total / 86400);
  const hours   = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (days > 0)  return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m ${seconds}s`;
  return `${minutes}m ${seconds}s`;
}

function _statusBadge(status) {
  const map = {
    scheduled:   ['badge-scheduled',   'fa-calendar-check', 'Scheduled'],
    rescheduled: ['badge-rescheduled', 'fa-sync',           'Rescheduled'],
    cancelled:   ['badge-cancelled',   'fa-ban',            'Cancelled'],
  };
  const [cls, icon, label] = map[status] || ['badge-scheduled', 'fa-calendar-check', String(status || 'Unknown')];
  return `<span class="badge ${cls}"><i class="fas ${icon}"></i> ${_esc(label)}</span>`;
}
