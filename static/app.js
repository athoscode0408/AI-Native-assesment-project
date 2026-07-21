const state = {
  users: [],
  currentUserId: null,
  documents: [],
  currentDocument: null,
  saveTimer: null,
  lastSavedSnapshot: null,
  presenceTimer: null,
  activityTimer: null,
  selectedQuote: '',
  selectedSuggestionText: '',
  comments: [],
  suggestions: [],
  versions: [],
  sessionId: sessionStorage.getItem('ajaiaSessionId') || createSessionId(),
};

sessionStorage.setItem('ajaiaSessionId', state.sessionId);

const els = {
  userSelect: document.getElementById('userSelect'),
  documentList: document.getElementById('documentList'),
  newDocumentButton: document.getElementById('newDocumentButton'),
  emptyNewButton: document.getElementById('emptyNewButton'),
  refreshButton: document.getElementById('refreshButton'),
  fileInput: document.getElementById('fileInput'),
  emptyState: document.getElementById('emptyState'),
  editorView: document.getElementById('editorView'),
  titleInput: document.getElementById('titleInput'),
  editor: document.getElementById('editor'),
  toolbar: document.getElementById('toolbar'),
  formatBlock: document.getElementById('formatBlock'),
  ownerLabel: document.getElementById('ownerLabel'),
  ownershipBadge: document.getElementById('ownershipBadge'),
  saveStatus: document.getElementById('saveStatus'),
  presenceList: document.getElementById('presenceList'),
  shareButton: document.getElementById('shareButton'),
  deleteButton: document.getElementById('deleteButton'),
  exportButton: document.getElementById('exportButton'),
  exportOptions: document.getElementById('exportOptions'),
  shareDialog: document.getElementById('shareDialog'),
  shareEmail: document.getElementById('shareEmail'),
  sharePermission: document.getElementById('sharePermission'),
  grantAccessButton: document.getElementById('grantAccessButton'),
  shareList: document.getElementById('shareList'),
  collaborationPanel: document.getElementById('collaborationPanel'),
  togglePanelButton: document.getElementById('togglePanelButton'),
  commentSelectionButton: document.getElementById('commentSelectionButton'),
  suggestSelectionButton: document.getElementById('suggestSelectionButton'),
  commentDialog: document.getElementById('commentDialog'),
  commentQuotePreview: document.getElementById('commentQuotePreview'),
  commentBody: document.getElementById('commentBody'),
  submitCommentButton: document.getElementById('submitCommentButton'),
  quickCommentBody: document.getElementById('quickCommentBody'),
  quickCommentButton: document.getElementById('quickCommentButton'),
  commentList: document.getElementById('commentList'),
  commentCount: document.getElementById('commentCount'),
  suggestionDialog: document.getElementById('suggestionDialog'),
  suggestionOriginalPreview: document.getElementById('suggestionOriginalPreview'),
  suggestedText: document.getElementById('suggestedText'),
  submitSuggestionButton: document.getElementById('submitSuggestionButton'),
  suggestionList: document.getElementById('suggestionList'),
  suggestionCount: document.getElementById('suggestionCount'),
  versionList: document.getElementById('versionList'),
  toast: document.getElementById('toast'),
};

function createSessionId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID().replaceAll('-', '_');
  return `session_${Date.now()}_${Math.random().toString(36).slice(2, 14)}`;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || 'Something went wrong.');
  return payload;
}

function jsonOptions(method, body) {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.className = `toast show${isError ? ' error' : ''}`;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => { els.toast.className = 'toast'; }, 3000);
}

function escapeHtml(value) {
  const node = document.createElement('div');
  node.textContent = value ?? '';
  return node.innerHTML;
}

function formatDate(value, withTime = false) {
  const date = new Date(value);
  const options = withTime
    ? { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }
    : { month: 'short', day: 'numeric' };
  return new Intl.DateTimeFormat(undefined, options).format(date);
}

function canEdit() {
  return ['owner', 'editor'].includes(state.currentDocument?.permission);
}

function canComment() {
  return ['owner', 'editor', 'commenter'].includes(state.currentDocument?.permission);
}

async function bootstrap() {
  try {
    state.users = await api('/api/users');
    els.userSelect.innerHTML = state.users.map(user =>
      `<option value="${user.id}">${escapeHtml(user.name)} — ${escapeHtml(user.email)}</option>`
    ).join('');
    const savedUserId = Number(localStorage.getItem('ajaiaUserId'));
    state.currentUserId = state.users.some(user => user.id === savedUserId)
      ? savedUserId
      : state.users[0]?.id;
    els.userSelect.value = String(state.currentUserId);
    await loadDocuments();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function loadDocuments(selectId = null) {
  state.documents = await api(`/api/documents?user_id=${state.currentUserId}`);
  renderDocumentList();

  const targetId = selectId || state.currentDocument?.id;
  if (targetId && state.documents.some(doc => doc.id === targetId)) {
    await openDocument(targetId, false);
  } else {
    await clearEditor();
  }
}

function renderDocumentList() {
  if (!state.documents.length) {
    els.documentList.innerHTML = '<div class="list-empty">No documents yet.</div>';
    return;
  }
  els.documentList.innerHTML = state.documents.map(doc => `
    <button class="document-item ${state.currentDocument?.id === doc.id ? 'active' : ''}" data-id="${doc.id}" type="button">
      <span class="document-item-title">${escapeHtml(doc.title)}</span>
      <span class="document-item-meta">
        <span class="relationship">${escapeHtml(doc.relationship)} · ${escapeHtml(doc.permission)}</span>
        <span>${formatDate(doc.updated_at)}</span>
      </span>
    </button>
  `).join('');
  els.documentList.querySelectorAll('.document-item').forEach(item => {
    item.addEventListener('click', () => openDocument(Number(item.dataset.id)));
  });
}

async function openDocument(documentId, rerender = true) {
  try {
    const previousDocumentId = state.currentDocument?.id;
    if (previousDocumentId) await flushPendingSave();
    if (previousDocumentId && previousDocumentId !== documentId) {
      await leavePresence(previousDocumentId);
    }

    const doc = await api(`/api/documents/${documentId}?user_id=${state.currentUserId}`);
    state.currentDocument = doc;
    state.lastSavedSnapshot = snapshot(doc.title, doc.content_html);
    els.titleInput.value = doc.title;
    els.editor.innerHTML = doc.content_html || '<p><br></p>';
    els.ownerLabel.textContent = `Owner: ${doc.owner_name}`;
    els.ownershipBadge.textContent = doc.permission;
    els.ownershipBadge.className = `badge permission-${doc.permission}`;
    els.saveStatus.textContent = 'Saved';

    const editable = canEdit();
    const commentable = canComment();
    els.titleInput.disabled = !editable;
    els.editor.contentEditable = String(editable);
    els.toolbar.querySelectorAll('[data-command]').forEach(button => { button.disabled = !editable; });
    els.formatBlock.disabled = !editable;
    els.commentSelectionButton.disabled = !commentable;
    els.suggestSelectionButton.disabled = !commentable;
    els.quickCommentBody.disabled = !commentable;
    els.quickCommentButton.disabled = !commentable;
    els.shareButton.disabled = doc.permission !== 'owner';
    els.deleteButton.disabled = doc.permission !== 'owner';
    els.exportButton.disabled = false;

    els.emptyState.classList.add('hidden');
    els.editorView.classList.remove('hidden');
    if (rerender) renderDocumentList();

    await Promise.all([loadComments(), loadSuggestions(), loadVersions()]);
    await heartbeatPresence();
    startLiveUpdates();
  } catch (error) {
    showToast(error.message, true);
    await loadDocuments();
  }
}

async function clearEditor() {
  const previousDocumentId = state.currentDocument?.id;
  if (previousDocumentId) await leavePresence(previousDocumentId);
  stopLiveUpdates();
  state.currentDocument = null;
  state.lastSavedSnapshot = null;
  state.comments = [];
  state.suggestions = [];
  state.versions = [];
  els.editorView.classList.add('hidden');
  els.emptyState.classList.remove('hidden');
  els.shareButton.disabled = true;
  els.deleteButton.disabled = true;
  els.exportButton.disabled = true;
  els.exportOptions.classList.add('hidden');
  els.presenceList.textContent = 'No one else active';
  renderDocumentList();
}

async function createDocument() {
  try {
    await flushPendingSave();
    const doc = await api('/api/documents', jsonOptions('POST', {
      user_id: state.currentUserId,
      title: 'Untitled document',
      content_html: '<p><br></p>',
    }));
    await loadDocuments(doc.id);
    els.titleInput.focus();
    els.titleInput.select();
  } catch (error) {
    showToast(error.message, true);
  }
}

function snapshot(title = els.titleInput.value, content = els.editor.innerHTML) {
  return JSON.stringify({ title, content });
}

function scheduleSave() {
  if (!state.currentDocument || !canEdit()) return;
  els.saveStatus.textContent = 'Unsaved changes';
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveDocument, 800);
}

async function saveDocument() {
  if (!state.currentDocument || !canEdit()) return;
  clearTimeout(state.saveTimer);
  state.saveTimer = null;
  const nextSnapshot = snapshot();
  if (nextSnapshot === state.lastSavedSnapshot) return;
  els.saveStatus.textContent = 'Saving…';
  try {
    const updated = await api(
      `/api/documents/${state.currentDocument.id}`,
      jsonOptions('PUT', {
        user_id: state.currentUserId,
        title: els.titleInput.value,
        content_html: els.editor.innerHTML,
        reason: 'autosave',
      }),
    );
    state.currentDocument = updated;
    state.lastSavedSnapshot = snapshot(updated.title, updated.content_html);
    els.saveStatus.textContent = 'Saved';
    const item = state.documents.find(doc => doc.id === updated.id);
    if (item) {
      item.title = updated.title;
      item.updated_at = updated.updated_at;
    }
    renderDocumentList();
    await loadVersions();
  } catch (error) {
    els.saveStatus.textContent = 'Save failed';
    showToast(error.message, true);
  }
}

async function flushPendingSave() {
  if (state.saveTimer) await saveDocument();
}

async function importFile(file) {
  if (!file) return;
  const form = new FormData();
  form.append('user_id', state.currentUserId);
  form.append('file', file);
  try {
    const doc = await api('/api/import', { method: 'POST', body: form });
    showToast(`Imported ${file.name}`);
    await loadDocuments(doc.id);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    els.fileInput.value = '';
  }
}

async function deleteCurrentDocument() {
  if (!state.currentDocument || state.currentDocument.permission !== 'owner') return;
  const confirmed = window.confirm(`Delete “${state.currentDocument.title}”? This cannot be undone.`);
  if (!confirmed) return;
  try {
    const documentId = state.currentDocument.id;
    await api(`/api/documents/${documentId}`, jsonOptions('DELETE', {
      user_id: state.currentUserId,
    }));
    showToast('Document deleted.');
    state.currentDocument = null;
    await loadDocuments();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function openShareDialog() {
  if (!state.currentDocument || state.currentDocument.permission !== 'owner') return;
  const otherUsers = state.users.filter(user => user.id !== state.currentUserId);
  els.shareEmail.innerHTML = otherUsers.map(user =>
    `<option value="${escapeHtml(user.email)}">${escapeHtml(user.name)} — ${escapeHtml(user.email)}</option>`
  ).join('');
  await loadShares();
  els.shareDialog.showModal();
}

async function loadShares() {
  try {
    const shares = await api(`/api/documents/${state.currentDocument.id}/shares?user_id=${state.currentUserId}`);
    if (!shares.length) {
      els.shareList.innerHTML = '<div class="list-empty">Only the owner has access.</div>';
      return;
    }
    els.shareList.innerHTML = shares.map(share => `
      <div class="share-person">
        <div class="share-identity">
          <strong>${escapeHtml(share.name)}</strong>
          <small>${escapeHtml(share.email)}</small>
        </div>
        <select class="share-role" data-email="${escapeHtml(share.email)}" aria-label="Permission for ${escapeHtml(share.name)}">
          <option value="viewer" ${share.permission === 'viewer' ? 'selected' : ''}>Viewer</option>
          <option value="commenter" ${share.permission === 'commenter' ? 'selected' : ''}>Commenter</option>
          <option value="editor" ${share.permission === 'editor' ? 'selected' : ''}>Editor</option>
        </select>
        <button type="button" class="remove-share" data-user-id="${share.id}">Remove</button>
      </div>
    `).join('');
    els.shareList.querySelectorAll('.remove-share').forEach(button => {
      button.addEventListener('click', () => revokeShare(Number(button.dataset.userId)));
    });
    els.shareList.querySelectorAll('.share-role').forEach(select => {
      select.addEventListener('change', () => grantAccess(select.dataset.email, select.value));
    });
  } catch (error) {
    showToast(error.message, true);
  }
}

async function grantAccess(email = els.shareEmail.value, permission = els.sharePermission.value) {
  try {
    const result = await api(
      `/api/documents/${state.currentDocument.id}/share`,
      jsonOptions('POST', {
        owner_user_id: state.currentUserId,
        email,
        permission,
      }),
    );
    showToast(result.message);
    await loadShares();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function revokeShare(userId) {
  try {
    await api(
      `/api/documents/${state.currentDocument.id}/share/${userId}`,
      jsonOptions('DELETE', { owner_user_id: state.currentUserId }),
    );
    showToast('Access removed.');
    await loadShares();
  } catch (error) {
    showToast(error.message, true);
  }
}

function selectedEditorText() {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) return '';
  const range = selection.getRangeAt(0);
  const container = range.commonAncestorContainer.nodeType === Node.TEXT_NODE
    ? range.commonAncestorContainer.parentElement
    : range.commonAncestorContainer;
  if (!els.editor.contains(container)) return '';
  return selection.toString().trim().slice(0, 1000);
}

function openCommentDialog() {
  if (!canComment()) return;
  state.selectedQuote = selectedEditorText();
  els.commentQuotePreview.textContent = state.selectedQuote
    ? `Commenting on: “${state.selectedQuote.slice(0, 180)}${state.selectedQuote.length > 180 ? '…' : ''}”`
    : 'General document comment';
  els.commentBody.value = '';
  els.commentDialog.showModal();
  setTimeout(() => els.commentBody.focus(), 0);
}

async function postComment(body, quotedText = '') {
  if (!state.currentDocument || !canComment()) return;
  const cleanBody = body.trim();
  if (!cleanBody) {
    showToast('Enter a comment first.', true);
    return;
  }
  try {
    await api(
      `/api/documents/${state.currentDocument.id}/comments`,
      jsonOptions('POST', {
        user_id: state.currentUserId,
        body: cleanBody,
        quoted_text: quotedText,
      }),
    );
    els.commentDialog.close();
    els.quickCommentBody.value = '';
    showToast('Comment posted.');
    activatePanelTab('comments');
    await loadComments();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function loadComments() {
  if (!state.currentDocument) return;
  try {
    state.comments = await api(
      `/api/documents/${state.currentDocument.id}/comments?user_id=${state.currentUserId}`
    );
    renderComments();
  } catch (error) {
    showToast(error.message, true);
  }
}

function renderComments() {
  const openCount = state.comments.filter(comment => comment.status === 'open').length;
  els.commentCount.textContent = String(openCount);
  if (!state.comments.length) {
    els.commentList.innerHTML = '<div class="list-empty">No comments yet.</div>';
    return;
  }
  els.commentList.innerHTML = state.comments.map(comment => {
    const canChange = canEdit() || comment.author_id === state.currentUserId;
    const actionLabel = comment.status === 'open' ? 'Resolve' : 'Reopen';
    const nextStatus = comment.status === 'open' ? 'resolved' : 'open';
    return `
      <article class="activity-card ${comment.status}">
        <div class="activity-heading">
          <strong>${escapeHtml(comment.author_name)}</strong>
          <span class="status-chip ${comment.status}">${escapeHtml(comment.status)}</span>
        </div>
        ${comment.quoted_text ? `<blockquote>“${escapeHtml(comment.quoted_text)}”</blockquote>` : ''}
        <p>${escapeHtml(comment.body)}</p>
        <div class="activity-footer">
          <time>${formatDate(comment.created_at, true)}</time>
          ${canChange ? `<button type="button" class="text-button comment-status" data-id="${comment.id}" data-status="${nextStatus}">${actionLabel}</button>` : ''}
        </div>
      </article>
    `;
  }).join('');
  els.commentList.querySelectorAll('.comment-status').forEach(button => {
    button.addEventListener('click', () => updateCommentStatus(
      Number(button.dataset.id), button.dataset.status
    ));
  });
}

async function updateCommentStatus(commentId, status) {
  try {
    const result = await api(
      `/api/documents/${state.currentDocument.id}/comments/${commentId}`,
      jsonOptions('PATCH', { user_id: state.currentUserId, status }),
    );
    showToast(result.message);
    await loadComments();
  } catch (error) {
    showToast(error.message, true);
  }
}

function openSuggestionDialog() {
  if (!canComment()) return;
  const selected = selectedEditorText();
  if (!selected) {
    showToast('Select text in the document first.', true);
    return;
  }
  state.selectedSuggestionText = selected;
  els.suggestionOriginalPreview.textContent = `Replace: “${selected.slice(0, 220)}${selected.length > 220 ? '…' : ''}”`;
  els.suggestedText.value = selected;
  els.suggestionDialog.showModal();
  setTimeout(() => {
    els.suggestedText.focus();
    els.suggestedText.select();
  }, 0);
}

async function submitSuggestion() {
  if (!state.currentDocument || !canComment()) return;
  try {
    await api(
      `/api/documents/${state.currentDocument.id}/suggestions`,
      jsonOptions('POST', {
        user_id: state.currentUserId,
        original_text: state.selectedSuggestionText,
        suggested_text: els.suggestedText.value,
      }),
    );
    els.suggestionDialog.close();
    showToast('Suggestion created.');
    activatePanelTab('suggestions');
    await loadSuggestions();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function loadSuggestions() {
  if (!state.currentDocument) return;
  try {
    state.suggestions = await api(
      `/api/documents/${state.currentDocument.id}/suggestions?user_id=${state.currentUserId}`
    );
    renderSuggestions();
  } catch (error) {
    showToast(error.message, true);
  }
}

function renderSuggestions() {
  const pendingCount = state.suggestions.filter(item => item.status === 'pending').length;
  els.suggestionCount.textContent = String(pendingCount);
  if (!state.suggestions.length) {
    els.suggestionList.innerHTML = '<div class="list-empty">No suggestions yet.</div>';
    return;
  }
  els.suggestionList.innerHTML = state.suggestions.map(item => `
    <article class="activity-card ${item.status}">
      <div class="activity-heading">
        <strong>${escapeHtml(item.author_name)}</strong>
        <span class="status-chip ${item.status}">${escapeHtml(item.status)}</span>
      </div>
      <div class="diff-block">
        <div class="diff-old"><span>−</span>${escapeHtml(item.original_text)}</div>
        <div class="diff-new"><span>+</span>${escapeHtml(item.suggested_text) || '<em>Delete text</em>'}</div>
      </div>
      <div class="activity-footer">
        <time>${formatDate(item.created_at, true)}</time>
        ${item.status === 'pending' && canEdit() ? `
          <span class="inline-actions">
            <button type="button" class="text-button accept-suggestion" data-id="${item.id}">Accept</button>
            <button type="button" class="text-button danger-text reject-suggestion" data-id="${item.id}">Reject</button>
          </span>
        ` : ''}
      </div>
    </article>
  `).join('');
  els.suggestionList.querySelectorAll('.accept-suggestion').forEach(button => {
    button.addEventListener('click', () => reviewSuggestion(Number(button.dataset.id), 'accept'));
  });
  els.suggestionList.querySelectorAll('.reject-suggestion').forEach(button => {
    button.addEventListener('click', () => reviewSuggestion(Number(button.dataset.id), 'reject'));
  });
}

async function reviewSuggestion(suggestionId, action) {
  try {
    await flushPendingSave();
    const result = await api(
      `/api/documents/${state.currentDocument.id}/suggestions/${suggestionId}`,
      jsonOptions('PATCH', { user_id: state.currentUserId, action }),
    );
    showToast(result.message);
    if (action === 'accept') {
      state.currentDocument = result.document;
      els.editor.innerHTML = result.document.content_html || '<p><br></p>';
      state.lastSavedSnapshot = snapshot(result.document.title, result.document.content_html);
    }
    await Promise.all([loadSuggestions(), loadVersions()]);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function loadVersions() {
  if (!state.currentDocument) return;
  try {
    state.versions = await api(
      `/api/documents/${state.currentDocument.id}/versions?user_id=${state.currentUserId}`
    );
    renderVersions();
  } catch (error) {
    showToast(error.message, true);
  }
}

function renderVersions() {
  if (!state.versions.length) {
    els.versionList.innerHTML = '<div class="list-empty">No saved versions yet.</div>';
    return;
  }
  const latestNumber = state.versions[0].version_number;
  els.versionList.innerHTML = state.versions.map(version => `
    <article class="activity-card version-card">
      <div class="activity-heading">
        <strong>Version ${version.version_number}</strong>
        ${version.version_number === latestNumber ? '<span class="status-chip current">Current</span>' : ''}
      </div>
      <p class="version-reason">${escapeHtml(version.reason)}</p>
      <p class="version-preview">${escapeHtml(version.preview || 'Empty document')}</p>
      <div class="activity-footer">
        <span>${escapeHtml(version.created_by_name)} · ${formatDate(version.created_at, true)}</span>
        ${canEdit() && version.version_number !== latestNumber ? `<button type="button" class="text-button restore-version" data-id="${version.id}" data-number="${version.version_number}">Restore</button>` : ''}
      </div>
    </article>
  `).join('');
  els.versionList.querySelectorAll('.restore-version').forEach(button => {
    button.addEventListener('click', () => restoreVersion(
      Number(button.dataset.id), Number(button.dataset.number)
    ));
  });
}

async function restoreVersion(versionId, versionNumber) {
  const confirmed = window.confirm(`Restore version ${versionNumber}? The current state will remain in history.`);
  if (!confirmed) return;
  try {
    await flushPendingSave();
    const restored = await api(
      `/api/documents/${state.currentDocument.id}/versions/${versionId}/restore`,
      jsonOptions('POST', { user_id: state.currentUserId }),
    );
    state.currentDocument = restored;
    els.titleInput.value = restored.title;
    els.editor.innerHTML = restored.content_html || '<p><br></p>';
    state.lastSavedSnapshot = snapshot(restored.title, restored.content_html);
    els.saveStatus.textContent = 'Restored and saved';
    showToast(`Version ${versionNumber} restored.`);
    await loadVersions();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function heartbeatPresence() {
  if (!state.currentDocument) return;
  const documentId = state.currentDocument.id;
  try {
    await api(
      `/api/documents/${documentId}/presence`,
      jsonOptions('POST', {
        user_id: state.currentUserId,
        session_id: state.sessionId,
      }),
    );
    await loadPresence(documentId);
  } catch (error) {
    if (state.currentDocument?.id === documentId) showToast(error.message, true);
  }
}

async function loadPresence(documentId = state.currentDocument?.id) {
  if (!documentId || state.currentDocument?.id !== documentId) return;
  try {
    const people = await api(
      `/api/documents/${documentId}/presence?user_id=${state.currentUserId}`
    );
    if (state.currentDocument?.id !== documentId) return;
    const others = people.filter(person => person.id !== state.currentUserId);
    if (!others.length) {
      els.presenceList.innerHTML = '<span class="presence-dot solo"></span>No one else active';
      return;
    }
    const names = others.map(person => person.name.split(' ')[0]);
    const label = names.length <= 2
      ? `${names.join(' and ')} active now`
      : `${names.slice(0, 2).join(', ')} and ${names.length - 2} more active`;
    els.presenceList.innerHTML = `<span class="presence-dot"></span>${escapeHtml(label)}`;
  } catch (error) {
    // Presence is supplementary; avoid interrupting editing on transient polling errors.
  }
}

async function leavePresence(documentId) {
  if (!documentId) return;
  try {
    await api(
      `/api/documents/${documentId}/presence/leave`,
      jsonOptions('POST', {
        user_id: state.currentUserId,
        session_id: state.sessionId,
      }),
    );
  } catch (_) {
    // Presence rows expire automatically.
  }
}

function startLiveUpdates() {
  stopLiveUpdates();
  state.presenceTimer = setInterval(heartbeatPresence, 8000);
  state.activityTimer = setInterval(async () => {
    if (!state.currentDocument) return;
    await Promise.all([loadPresence(), loadComments(), loadSuggestions()]);
  }, 6000);
}

function stopLiveUpdates() {
  clearInterval(state.presenceTimer);
  clearInterval(state.activityTimer);
  state.presenceTimer = null;
  state.activityTimer = null;
}

function activatePanelTab(tabName) {
  document.querySelectorAll('.panel-tab').forEach(tab => {
    tab.classList.toggle('active', tab.dataset.tab === tabName);
  });
  document.querySelectorAll('.panel-content').forEach(panel => {
    panel.classList.toggle('active', panel.dataset.panel === tabName);
  });
  els.collaborationPanel.classList.remove('collapsed');
}

function applyCommand(command, value = null) {
  if (!canEdit()) return;
  els.editor.focus();
  document.execCommand(command, false, value);
  scheduleSave();
}

function exportDocument(format) {
  if (!state.currentDocument) return;
  els.exportOptions.classList.add('hidden');
  const url = `/api/documents/${state.currentDocument.id}/export?user_id=${state.currentUserId}&format=${encodeURIComponent(format)}`;
  window.location.assign(url);
}

els.userSelect.addEventListener('change', async () => {
  const oldDocumentId = state.currentDocument?.id;
  await flushPendingSave();
  if (oldDocumentId) await leavePresence(oldDocumentId);
  state.currentUserId = Number(els.userSelect.value);
  localStorage.setItem('ajaiaUserId', String(state.currentUserId));
  state.currentDocument = null;
  await loadDocuments();
});
els.newDocumentButton.addEventListener('click', createDocument);
els.emptyNewButton.addEventListener('click', createDocument);
els.refreshButton.addEventListener('click', () => loadDocuments());
els.fileInput.addEventListener('change', event => importFile(event.target.files[0]));
els.titleInput.addEventListener('input', scheduleSave);
els.editor.addEventListener('input', scheduleSave);
els.shareButton.addEventListener('click', openShareDialog);
els.deleteButton.addEventListener('click', deleteCurrentDocument);
els.grantAccessButton.addEventListener('click', () => grantAccess());
els.exportButton.addEventListener('click', event => {
  event.stopPropagation();
  els.exportOptions.classList.toggle('hidden');
});
els.exportOptions.querySelectorAll('[data-export]').forEach(button => {
  button.addEventListener('click', () => exportDocument(button.dataset.export));
});
els.toolbar.querySelectorAll('[data-command]').forEach(button => {
  button.addEventListener('click', () => applyCommand(button.dataset.command));
});
els.formatBlock.addEventListener('change', () => applyCommand('formatBlock', els.formatBlock.value));
els.commentSelectionButton.addEventListener('mousedown', event => event.preventDefault());
els.suggestSelectionButton.addEventListener('mousedown', event => event.preventDefault());
els.commentSelectionButton.addEventListener('click', openCommentDialog);
els.suggestSelectionButton.addEventListener('click', openSuggestionDialog);
els.submitCommentButton.addEventListener('click', () => postComment(els.commentBody.value, state.selectedQuote));
els.quickCommentButton.addEventListener('click', () => postComment(els.quickCommentBody.value));
els.submitSuggestionButton.addEventListener('click', submitSuggestion);
els.togglePanelButton.addEventListener('click', () => {
  els.collaborationPanel.classList.toggle('collapsed');
});
document.querySelectorAll('.panel-tab').forEach(tab => {
  tab.addEventListener('click', () => activatePanelTab(tab.dataset.tab));
});
document.addEventListener('click', event => {
  if (!event.target.closest('.export-menu')) els.exportOptions.classList.add('hidden');
});
window.addEventListener('beforeunload', () => {
  if (!state.currentDocument) return;
  const payload = JSON.stringify({
    user_id: state.currentUserId,
    session_id: state.sessionId,
  });
  navigator.sendBeacon(
    `/api/documents/${state.currentDocument.id}/presence/leave`,
    new Blob([payload], { type: 'application/json' }),
  );
});

document.addEventListener('DOMContentLoaded', bootstrap);
