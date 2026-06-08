/* Albumind Web UI — Search, gallery, preview, edit */

// ====== DOM ======
const searchInput = document.getElementById('search-input');
const searchBtn = document.getElementById('search-btn');
const micBtn = document.getElementById('mic-btn');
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
    if (!r.ok) { showError(d.detail||'搜索失败'); return; }
    if (d.total === 0) { showEmpty('未找到匹配的照片。'); setStatus(''); return; }
    renderResults(d);
    const t = d.search_type === 'text' ? '文本' : d.search_type === 'vector' ? '语义' : '混合';
    setStatus(`找到 ${d.total} 张照片 (${d.duration_ms}ms, ${t}搜索)`);
  } catch (_) {
    hide(loadingEl); searchBtn.disabled = false;
    showError('连接失败，请确认服务器正在运行。');
  }
}

function renderResults(data) {
  resultsGrid.innerHTML = '';
  hide(emptyState); hide(errorState); show(resultsGrid);
  for (const p of data.results) {
    const card = document.createElement('div');
    card.className = 'photo-card';
    card.innerHTML = `
      <img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy"
        onerror="this.innerHTML='<p style=padding:40px;text-align:center>📷</p>'" />
      <div class="card-body">
        <div class="card-caption">${escapeHtml(p.caption_short)}</div>
        <div class="card-meta">
          <span class="card-scene">${escapeHtml(p.scene)}</span>
          <span class="card-score">${p.score}%</span>
        </div>
      </div>`;
    card.addEventListener('click', () => openPhotoPreview(p.id || p.rank));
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

// ====== Voice (Doubao ASR via backend) ======
let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;

function initVoice() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    micBtn.title = '浏览器不支持录音';
    micBtn.style.opacity = '0.3';
    return;
  }

  micBtn.addEventListener('click', async () => {
    if (isRecording) {
      mediaRecorder.stop();
      isRecording = false;
      micBtn.classList.remove('listening');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);

      mediaRecorder.ondataavailable = e => {
        if (e.data.size > 0) audioChunks.push(e.data);
      };

      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        micBtn.title = '识别中...';

        const blob = new Blob(audioChunks, { type: 'audio/webm' });
        const reader = new FileReader();
        reader.readAsDataURL(blob);
        reader.onloadend = async () => {
          const base64data = reader.result.split(',')[1];

          try {
            const resp = await fetch('/api/voice', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ audio_data: base64data }),
            });
            const data = await resp.json();

            if (resp.ok && data.text) {
              searchInput.value = data.text;
              doSearch(data.text);
            } else {
              micBtn.title = data.detail || '语音识别失败';
              setTimeout(() => { micBtn.title = '语音输入'; }, 3000);
            }
          } catch (_) {
            micBtn.title = '语音识别失败';
            setTimeout(() => { micBtn.title = '语音输入'; }, 3000);
          }
        };
      };

      mediaRecorder.start();
      isRecording = true;
      micBtn.classList.add('listening');
      micBtn.title = '点击停止';

      // Auto-stop after 15 seconds
      setTimeout(() => {
        if (isRecording) {
          mediaRecorder.stop();
          isRecording = false;
          micBtn.classList.remove('listening');
        }
      }, 15000);

    } catch (err) {
      if (err.name === 'NotAllowedError') {
        micBtn.title = '请允许麦克风权限';
      } else {
        micBtn.title = '录音失败';
      }
    }
  });
}

// ====== Gallery Pagination ======
let currentPage = 1, totalPages = 1;
let photoIds = [];  // all loaded photo IDs for prev/next navigation
const PS = 20;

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
      card.innerHTML = `<img src="${escapeHtml(p.photo_url)}" alt="${escapeHtml(p.caption_short)}" loading="lazy"
        onerror="this.innerHTML='<p style=padding:40px;text-align:center>📷</p>'" />
        <div class="card-body"><div class="card-caption">${escapeHtml(p.caption_short)}</div>
        <div class="card-meta"><span class="card-scene">${escapeHtml(p.scene)}</span></div></div>`;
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
const navPrev = document.getElementById('modal-prev');
const navNext = document.getElementById('modal-next');

function openPhotoPreviewByIdx(idx) {
  if (idx < 0 || idx >= photoIds.length) return;
  currentIdx = idx;
  openPhotoPreview(photoIds[idx]);
}

async function openPhotoPreview(id) {
  try {
    const r = await fetch(`/api/photos/${id}`);
    if (!r.ok) return;
    const p = await r.json();
    currentPhotoId = p.id;
    modalImage.src = p.photo_url; modalImage.alt = p.caption_short||'';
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
    navPrev.style.display = currentIdx > 0 ? 'flex' : 'none';
    navNext.style.display = currentIdx < photoIds.length - 1 ? 'flex' : 'none';
    show(modal); document.body.style.overflow='hidden';
  } catch(_) {}
}

navPrev.addEventListener('click', (e) => { e.stopPropagation(); openPhotoPreviewByIdx(currentIdx - 1); });
navNext.addEventListener('click', (e) => { e.stopPropagation(); openPhotoPreviewByIdx(currentIdx + 1); });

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
document.addEventListener('keydown', e => { if (e.key==='Escape') closePreview(); });

// ====== Events ======
searchBtn.addEventListener('click', () => doSearch(searchInput.value));
searchInput.addEventListener('keydown', e => { if (e.key==='Enter') doSearch(searchInput.value); });
examples.forEach(el => el.addEventListener('click', () => { searchInput.value=el.dataset.query; doSearch(el.dataset.query); }));

// ====== View Toggle ======
function showGallery() { show(galleryEl); hide(resultsEl); }
function showSearchView() { hide(galleryEl); show(resultsEl); }
const _origSearch = doSearch;
doSearch = function(q) { showSearchView(); _origSearch(q); };
searchInput.addEventListener('search', function() { if (!this.value) showGallery(); });

// ====== Init ======
initVoice();
loadGallery(1);
searchInput.focus();
