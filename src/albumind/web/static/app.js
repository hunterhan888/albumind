/* Albumind Web UI — Search, gallery, preview, edit */

// ====== DOM ======
const searchInput = document.getElementById('search-input');
const searchBtn = document.getElementById('search-btn');
const searchQueryTag = document.getElementById('search-query-tag');
const searchQueryText = document.getElementById('search-query-text');
const searchQueryClose = document.getElementById('search-query-close');
const resultsGrid = document.getElementById('results-grid');
const emptyState = document.getElementById('empty-state');
const loadingEl = document.getElementById('loading');
const errorState = document.getElementById('error-state');
const statusBar = document.getElementById('status-bar');
const examples = document.querySelectorAll('.example');
const modal = document.getElementById('photo-modal');
const modalImage = document.getElementById('modal-image');
const modalClose = document.getElementById('modal-close');
const galleryGrid = document.getElementById('gallery-grid');
const galleryEmpty = document.getElementById('gallery-empty');
const galleryLoading = document.getElementById('gallery-loading');
const galleryError = document.getElementById('gallery-error');
const galleryPagination = document.getElementById('gallery-pagination');
const pageNumbers = document.getElementById('page-numbers');
const pagePrev = document.getElementById('page-prev');
const pageNext = document.getElementById('page-next');
const galleryEl = document.getElementById('gallery');
const resultsEl = document.getElementById('results');

// Meta panel refs
const metaCaption = document.getElementById('meta-caption');
const metaCaptionLong = document.getElementById('meta-caption-long');
const metaScene = document.getElementById('meta-scene');
const metaTags = document.getElementById('meta-tags');
const metaTagInput = document.getElementById('meta-tag-input');
const metaSubjects = document.getElementById('meta-subjects');
const metaActivities = document.getElementById('meta-activities');
const metaStyles = document.getElementById('meta-styles');
const metaQuality = document.getElementById('meta-quality');
const metaPeople = document.getElementById('meta-people');
const metaTaken = document.getElementById('meta-taken');
const metaGps = document.getElementById('meta-gps');
const metaSaveBtn = document.getElementById('meta-save-btn');
const metaSaveStatus = document.getElementById('meta-save-status');

// ====== Utils ======
function escapeHtml(t) {
  const d = document.createElement('div');
  d.textContent = t;
  return d.innerHTML;
}
function show(el) { el.classList.remove('hidden'); }
function hide(el) { el.classList.add('hidden'); }
function setStatus(t) { statusBar.textContent = t; }

// ====== Search ======
async function doSearch(query) {
  if (!query || !query.trim()) return;
  hide(emptyState); hide(errorState); hide(resultsGrid);
  show(loadingEl); searchBtn.disabled = true; setStatus('搜索中...');

  try {
    const r = await fetch(`/api/search?${new URLSearchParams({q:query.trim(), limit:20})}`);
    const d = await r.json();
    hide(loadingEl); searchBtn.disabled = false;
    if (!r.ok) { showError(d.detail||'搜索失败'); hide(searchQueryTag); return; }
    if (d.total === 0) { showEmpty('未找到匹配的照片。'); setStatus(''); hide(searchQueryTag); return; }
    renderResults(d);
    const t = d.search_type === 'text' ? '文本' : d.search_type === 'vector' ? '语义' : '混合';
    setStatus(`找到 ${d.total} 张照片 (${d.duration_ms}ms, ${t}搜索)`);
  } catch (_) {
    hide(loadingEl); searchBtn.disabled = false;
    showError('连接失败，请确认服务器正在运行。'); hide(searchQueryTag);
  }
}

function renderResults(data) {
  resultsGrid.innerHTML = '';
  hide(emptyState); hide(errorState); show(resultsGrid);
  searchPhotoIds = [];
  for (const p of data.results) {
    searchPhotoIds.push(p.id || p.rank);
    const _idx = searchPhotoIds.length - 1;
    const card = document.createElement('div');
    card.className = 'photo-card';
    card.innerHTML = `
      <img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy" />
      <div class="card-body">
        <div class="card-caption">${escapeHtml(p.caption_short)}</div>
        <div class="card-meta">
          <span class="card-scene">${escapeHtml(p.scene)}</span>
          <span class="card-score">${p.score}%</span>
        </div>
      </div>`;
    const img = card.querySelector('img');
    img.addEventListener('error', () => {
      img.style.display = 'none';
      const fb = document.createElement('div');
      fb.className = 'card-img-fallback';
      fb.textContent = '📷';
      card.insertBefore(fb, card.querySelector('.card-body'));
    });
    card.addEventListener('click', () => openSearchPreview(_idx));
    resultsGrid.appendChild(card);
  }
}

function showEmpty(m) {
  hide(resultsGrid); hide(errorState); hide(loadingEl);
  emptyState.innerHTML = `<div class="empty-icon">🔍</div><p>${escapeHtml(m)}</p>`;
  show(emptyState);
}
function showError(m) {
  hide(resultsGrid); hide(emptyState); hide(loadingEl);
  errorState.innerHTML = `<p>${escapeHtml(m)}</p><button class="retry-btn" onclick="doSearch(searchInput.value)">重试</button>`;
  show(errorState);
}

// ====== DeepSeek LLM Search Toggle ======
const llmToggleContainer = document.getElementById('llm-toggle-container');
const llmToggleInput = document.getElementById('llm-toggle-input');
let llmSearchAvailable = false;

async function initLlmSearch() {
  try {
    const r = await fetch('/api/search-llm-status');
    const d = await r.json();
    llmSearchAvailable = d.available;
    if (llmSearchAvailable) {
      show(llmToggleContainer);
      llmToggleContainer.classList.remove('disabled');
    }
    if (!llmSearchAvailable) {
      llmToggleContainer.classList.add('disabled');
      llmToggleInput.title = '请配置DeepSeek API key';
    }
  } catch (_) {
    // If status endpoint fails, hide toggle
    llmToggleContainer.classList.add('disabled');
  }
}

async function doLlmSearch(query) {
  if (!query || !query.trim()) return;
  hide(emptyState); hide(errorState); hide(resultsGrid);
  show(loadingEl); searchBtn.disabled = true; setStatus('DeepSeek AI搜索中...');

  try {
    const r = await fetch('/api/search/llm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ q: query.trim(), limit: 20 }),
    });
    const d = await r.json();
    hide(loadingEl); searchBtn.disabled = false;

    if (!r.ok) {
      showError(d.detail || 'DeepSeek搜索失败');
      hide(searchQueryTag);
      return;
    }

    if (d.llm_fallback) {
      // DeepSeek failed, showing text results
      if (d.total === 0) {
        showEmpty('未找到匹配的照片。'); setStatus(''); return;
      }
      renderTextResults(d);
      setStatus(`找到 ${d.total} 张照片 (文本搜索, AI不可用)`);
      return;
    }

    if (d.total === 0) {
      showEmpty('未找到匹配的照片。'); setStatus(''); hide(searchQueryTag); return;
    }
    renderLlmResults(d);
    setStatus(`找到 ${d.total} 张照片 (${d.duration_ms}ms, DeepSeek AI搜索)`);
  } catch (_) {
    hide(loadingEl); searchBtn.disabled = false;
    showError('连接失败，请确认服务器正在运行。');
  }
}

function renderLlmResults(data) {
  resultsGrid.innerHTML = '';
  hide(emptyState); hide(errorState); show(resultsGrid);
  searchPhotoIds = [];
  for (const p of data.results) {
    searchPhotoIds.push(p.id);
    const _idx = searchPhotoIds.length - 1;
    const card = document.createElement('div');
    card.className = 'photo-card llm-result';
    card.innerHTML = `
      <img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy" />
      <div class="card-body">
        <div class="card-caption">${escapeHtml(p.caption_short)}</div>
        <div class="card-meta">
          <span class="llm-badge">DeepSeek AI</span>
          <span class="llm-score">${Math.round(p.relevance_score * 100)}%</span>
        </div>
        ${p.explanation ? `<div class="llm-explanation">${escapeHtml(p.explanation)}</div>` : ''}
      </div>`;
    const img = card.querySelector('img');
    img.addEventListener('error', () => {
      img.style.display = 'none';
      const fb = document.createElement('div');
      fb.className = 'card-img-fallback';
      fb.textContent = '📷';
      card.insertBefore(fb, card.querySelector('.card-body'));
    });
    card.addEventListener('click', () => openSearchPreview(_idx));
    resultsGrid.appendChild(card);
  }
}

function renderTextResults(data) {
  resultsGrid.innerHTML = '';
  hide(emptyState); hide(errorState); show(resultsGrid);
  searchPhotoIds = [];
  for (const p of data.results) {
    searchPhotoIds.push(p.id);
    const _idx = searchPhotoIds.length - 1;
    const card = document.createElement('div');
    card.className = 'photo-card';
    card.innerHTML = `
      <img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy" />
      <div class="card-body">
        <div class="card-caption">${escapeHtml(p.caption_short)}</div>
        <div class="card-meta">
          <span class="card-score">${Math.round(p.relevance_score * 100)}%</span>
        </div>
      </div>`;
    const img = card.querySelector('img');
    img.addEventListener('error', () => {
      img.style.display = 'none';
      const fb = document.createElement('div');
      fb.className = 'card-img-fallback';
      fb.textContent = '📷';
      card.insertBefore(fb, card.querySelector('.card-body'));
    });
    card.addEventListener('click', () => openSearchPreview(_idx));
    resultsGrid.appendChild(card);
  }
}

// ====== Gallery Pagination ======
let currentPage = 1, totalPages = 1;
let photoIds = [];  // all loaded photo IDs for prev/next navigation
const PS = 20;

// ====== Reindex Button ======
const reindexBtn = document.getElementById('reindex-btn');

async function doReindex() {
  reindexBtn.disabled = true;
  reindexBtn.textContent = '🔄 扫描中...';
  setStatus('正在扫描照片文件夹...');

  try {
    const r = await fetch('/api/reindex', { method: 'POST' });
    const d = await r.json();
    if (d.status === 'already_running') {
      setStatus('扫描进行中 (' + d.done + '/' + d.total + ')');
    }
    // Poll indexing status until done
    const poll = async () => {
      try {
        const r2 = await fetch('/api/indexing-status');
        const s2 = await r2.json();
        if (s2.in_progress) {
          reindexBtn.textContent = '🔄 扫描中 (' + s2.done + '/' + s2.total + ')';
          setStatus('正在扫描照片文件夹 (' + s2.done + '/' + s2.total + ')');
          setTimeout(poll, 800);
        } else {
          reindexBtn.disabled = false;
          reindexBtn.textContent = '🔄 刷新照片';
          setStatus('扫描完成');
          currentPage = 1;
          loadGallery(1);
          setTimeout(() => setStatus(''), 2000);
        }
      } catch(_) {
        reindexBtn.disabled = false;
        reindexBtn.textContent = '🔄 刷新照片';
      }
    };
    setTimeout(poll, 800);
  } catch(_) {
    reindexBtn.disabled = false;
    reindexBtn.textContent = '🔄 刷新照片';
    setStatus('扫描失败，请检查服务器');
  }
}

reindexBtn.addEventListener('click', doReindex);

async function loadGallery(page) {
  show(galleryLoading); hide(galleryEmpty); hide(galleryError);
  galleryGrid.innerHTML = '';
  photoIds = [];
  try {
    const r = await fetch(`/api/photos?page=${page}&page_size=${PS}`);
    const d = await r.json();
    hide(galleryLoading); totalPages = Math.max(1, d.total_pages);
    if (d.total===0) { show(galleryEmpty); hide(galleryPagination); return; }
    for (const p of d.photos) {
      photoIds.push(p.id);
      const card = document.createElement('div'); card.className = 'photo-card';
      card.innerHTML = `<img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy" />
        <div class="card-meta"><span class="card-scene">${escapeHtml(p.scene)}</span></div>`;
      const img = card.querySelector('img');
      img.addEventListener('error', () => {
        img.style.display = 'none';
        const fb = document.createElement('div');
        fb.className = 'card-img-fallback';
        fb.textContent = '📷';
        card.insertBefore(fb, card.querySelector('.card-meta'));
      });
      const idx = photoIds.length - 1;
      card.addEventListener('click', () => openPhotoPreviewByIdx(idx));
      galleryGrid.appendChild(card);
    }
    renderPagination(); show(galleryPagination);
  } catch(_) {
    hide(galleryLoading); galleryError.innerHTML='<p>加载失败</p><button class="retry-btn" onclick="location.reload()">重试</button>';
    show(galleryError); hide(galleryPagination);
  }
}

function renderPagination() {
  pageNumbers.innerHTML = '';
  const add = n => { const b=document.createElement('div'); b.className='page-num'+(n===currentPage?' active':''); b.textContent=n;
    b.addEventListener('click',()=>goToPage(n)); pageNumbers.appendChild(b); };
  const dots = () => { const d=document.createElement('div'); d.className='page-num dots'; d.textContent='...'; pageNumbers.appendChild(d); };
  let s=Math.max(1,currentPage-3), e=Math.min(totalPages,s+6);
  if(e-s<6) s=Math.max(1,e-6);
  if(s>1) { add(1); if(s>2) dots(); }
  for(let i=s;i<=e;i++) add(i);
  if(e<totalPages) { if(e<totalPages-1) dots(); add(totalPages); }
  pagePrev.disabled=currentPage<=1; pageNext.disabled=currentPage>=totalPages;
}
function goToPage(n) { if(n<1||n>totalPages||n===currentPage) return; currentPage=n; loadGallery(n); window.scrollTo({top:0,behavior:'smooth'}); }
pagePrev.addEventListener('click',()=>goToPage(currentPage-1));
pageNext.addEventListener('click',()=>goToPage(currentPage+1));

// ====== Photo Preview with Metadata & Prev/Next ======
let currentPhotoId = null, currentTags = [], currentIdx = 0;
let searchPhotoIds = [];
let isSearchPreview = false;
let zoomLevel = 1, translateX = 0, translateY = 0;
let isDragging = false, dragStartX = 0, dragStartY = 0, dragImgX = 0, dragImgY = 0;
const ZOOM_STEP = 0.25;
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 5;
const navPrev = document.getElementById('modal-prev');
const navNext = document.getElementById('modal-next');
const zoomIn = document.getElementById('zoom-in');
const zoomOut = document.getElementById('zoom-out');
const zoomReset = document.getElementById('zoom-reset');
const zoomLevelDisplay = document.getElementById('zoom-level');
const modalImageContainer = document.querySelector('.modal-image-container');

function openPhotoPreviewByIdx(idx) {
  if (idx < 0 || idx >= photoIds.length) return;
  currentIdx = idx;
  isSearchPreview = false;
  openPhotoPreview(photoIds[idx]);
}

function openSearchPreview(idx) {
  if (idx < 0 || idx >= searchPhotoIds.length) return;
  currentIdx = idx;
  isSearchPreview = true;
  openPhotoPreview(searchPhotoIds[idx]);
}

async function openPhotoPreview(id) {
  try {
    const r = await fetch(`/api/photos/${id}`);
    if (!r.ok) return;
    const p = await r.json();
    currentPhotoId = p.id;
    modalImage.src = p.photo_url; modalImage.alt = p.caption_short||'';
    // Wait for image to load before resetting zoom (needed for correct layout)
    modalImage.onload = () => resetZoom();
    metaCaption.textContent = p.caption_short||'';
    metaCaptionLong.textContent = p.caption_long||'';
    metaScene.textContent = p.scene||'';
    currentTags = p.tags||[]; renderTags();
    metaSubjects.textContent = (p.main_subjects||[]).join(', ')||'—';
    metaActivities.textContent = (p.activities||[]).join(', ')||'—';
    metaStyles.textContent = (p.style_labels||[]).join(', ')||'—';
    metaQuality.textContent = (p.quality_flags||[]).join(', ')||'—';
    metaPeople.textContent = p.people_count!=null ? p.people_count+' 人' : '—';
    metaTaken.textContent = p.taken_at||'—';
    metaGps.textContent = (p.gps_lat&&p.gps_lng) ? `${p.gps_lat}, ${p.gps_lng}` : '—';
    metaSaveStatus.textContent = '';
    // Show/hide nav arrows
    var _navLen = (isSearchPreview ? searchPhotoIds : photoIds).length;
    navPrev.style.display = currentIdx > 0 ? 'flex' : 'none';
    navNext.style.display = currentIdx < _navLen - 1 ? 'flex' : 'none';
    resetZoom();
    show(modal); document.body.style.overflow='hidden';
  } catch(_) {}
}

function updateTransform() {
  modalImage.style.transform = `translate(${translateX}px, ${translateY}px) scale(${zoomLevel})`;
}

function resetZoom() {
  zoomLevel = 1; translateX = 0; translateY = 0;
  updateTransform();
  zoomLevelDisplay.textContent = '100%';
  modalImageContainer.style.cursor = 'default';
}

function setZoom(l) {
  zoomLevel = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, l));
  updateTransform();
  zoomLevelDisplay.textContent = Math.round(zoomLevel * 100) + '%';
  modalImageContainer.style.cursor = zoomLevel > 1 ? 'grab' : 'default';
}

// ====== Drag pan when zoomed ======
modalImageContainer.addEventListener('mousedown', (e) => {
  if (zoomLevel <= 1) return;
  if (e.target.closest('.modal-nav, .modal-zoom-btn, .modal-close-btn')) return;
  isDragging = true;
  dragStartX = e.clientX; dragStartY = e.clientY;
  dragImgX = translateX; dragImgY = translateY;
  modalImageContainer.style.cursor = 'grabbing';
  e.preventDefault();
});

document.addEventListener('mousemove', (e) => {
  if (!isDragging) return;
  const dx = e.clientX - dragStartX;
  const dy = e.clientY - dragStartY;
  translateX = dragImgX + dx;
  translateY = dragImgY + dy;
  updateTransform();
  e.preventDefault();
});

document.addEventListener('mouseup', () => {
  if (!isDragging) return;
  isDragging = false;
  modalImageContainer.style.cursor = zoomLevel > 1 ? 'grab' : 'default';
});

modalImageContainer.addEventListener('mouseleave', () => {
  if (!isDragging) return;
  isDragging = false;
  modalImageContainer.style.cursor = zoomLevel > 1 ? 'grab' : 'default';
});

zoomIn.addEventListener('click', (e) => { e.stopPropagation(); setZoom(zoomLevel + ZOOM_STEP); });
zoomOut.addEventListener('click', (e) => { e.stopPropagation(); setZoom(zoomLevel - ZOOM_STEP); });
zoomReset.addEventListener('click', (e) => { e.stopPropagation(); resetZoom(); });

function goToPrev() {
  if (currentIdx <= 0) return;
  if (isSearchPreview) openSearchPreview(currentIdx - 1);
  else openPhotoPreviewByIdx(currentIdx - 1);
}
function goToNext() {
  var _m = (isSearchPreview ? searchPhotoIds : photoIds).length - 1;
  if (currentIdx >= _m) return;
  if (isSearchPreview) openSearchPreview(currentIdx + 1);
  else openPhotoPreviewByIdx(currentIdx + 1);
}
navPrev.addEventListener('click', (e) => { e.stopPropagation(); goToPrev(); });
navNext.addEventListener('click', (e) => { e.stopPropagation(); goToNext(); });

function renderTags() {
  metaTags.innerHTML = currentTags.map((t,i)=>`<span class="meta-tag-item">${escapeHtml(t)}<span class="tag-remove" data-i="${i}">×</span></span>`).join('');
  metaTags.querySelectorAll('.tag-remove').forEach(el => el.addEventListener('click',()=>{ currentTags.splice(+el.dataset.i,1); renderTags(); }));
}
metaTagInput.addEventListener('keydown', e => {
  if (e.key==='Enter' && metaTagInput.value.trim()) { currentTags.push(metaTagInput.value.trim()); metaTagInput.value=''; renderTags(); }
});

metaSaveBtn.addEventListener('click', async () => {
  metaSaveBtn.disabled=true; metaSaveStatus.textContent='保存中...'; metaSaveStatus.className='meta-save-status';
  try {
    const r = await fetch(`/api/photos/${currentPhotoId}`, {
      method:'PUT', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({caption_short:metaCaption.textContent, scene:metaScene.textContent, tags:currentTags}),
    });
    if (!r.ok) throw Error();
    metaSaveStatus.textContent='✅ 保存成功'; metaSaveStatus.className='meta-save-status success';
  } catch(_) { metaSaveStatus.textContent='❌ 保存失败'; metaSaveStatus.className='meta-save-status error'; }
  finally { metaSaveBtn.disabled=false; }
});

function closePreview() { hide(modal); document.body.style.overflow=''; }
modalClose.addEventListener('click', closePreview);
modal.addEventListener('click', e => { if (e.target===modal||e.target.classList.contains('modal-backdrop')) closePreview(); });
document.addEventListener('keydown', e => {
  const isVisible = !modal.classList.contains('hidden');
  if (e.key==='Escape') closePreview();
  if (isVisible && e.key==='ArrowLeft') {
    e.preventDefault(); goToPrev();
  }
  if (isVisible && e.key==='ArrowRight') {
    e.preventDefault(); goToNext();
  }
});

// ====== Events ======
searchBtn.addEventListener('click', () => doSearch(searchInput.value));
searchInput.addEventListener('keydown', e => { if (e.key==='Enter') doSearch(searchInput.value); });
examples.forEach(el => el.addEventListener('click', () => { searchInput.value=el.dataset.query; doSearch(el.dataset.query); }));

// ====== View Toggle ======
function showGallery() { show(galleryEl); hide(resultsEl); hide(searchQueryTag); searchInput.value=''; }
function showSearchView(q) { hide(galleryEl); show(resultsEl); searchQueryText.textContent = q; show(searchQueryTag); }
const _origSearch = doSearch;
doSearch = function(q) {
  if (!q || !q.trim()) return;
  showSearchView(q);
  if (llmToggleInput.checked) {
    doLlmSearch(q);
  } else {
    _origSearch(q);
  }
};
searchQueryClose.addEventListener('click', showGallery);
searchInput.addEventListener('input', function() { if (!this.value) showGallery(); });
searchInput.addEventListener('search', function() { if (!this.value) showGallery(); });

// ====== Init ======
async function initGallery() {
  // Always try to load photos immediately
  await loadGallery(1);

  // If no photos, check if indexing is in progress
  try {
    const r = await fetch('/api/indexing-status');
    const s = await r.json();
    if (s.total === 0) return;
    if (s.in_progress) {
      galleryEmpty.innerHTML = '<div class="empty-icon">📷</div><p>索引中... (' + s.done + '/' + s.total + ')</p>';
      show(galleryEmpty);
      // Poll until done, then reload
      const poll = async () => {
        const r2 = await fetch('/api/indexing-status');
        const s2 = await r2.json();
        if (s2.in_progress) {
          setTimeout(poll, 800);
        } else {
          hide(galleryEmpty);
          loadGallery(1);
        }
      };
      setTimeout(poll, 800);
    }
  } catch (_) {}
}

initLlmSearch();
initGallery();
searchInput.focus();
