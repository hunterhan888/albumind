/* Albumind Web UI — Search, voice input, photo preview */

// ====== DOM References ======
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
const modalCaption = document.getElementById('modal-caption');
const modalScene = document.getElementById('modal-scene');
const modalTags = document.getElementById('modal-tags');
const modalScore = document.getElementById('modal-score');
const modalCaptionLong = document.getElementById('modal-caption-long');
const modalClose = document.getElementById('modal-close');

// ====== Utility Functions ======
function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

function show(element) { element.classList.remove('hidden'); }
function hide(element) { element.classList.add('hidden'); }

function setStatus(text) { statusBar.textContent = text; }

// ====== Search ======
async function doSearch(query) {
  if (!query || !query.trim()) return;

  hide(emptyState);
  hide(errorState);
  hide(resultsGrid);
  show(loadingEl);
  searchBtn.disabled = true;
  setStatus('搜索中...');

  const params = new URLSearchParams({ q: query.trim(), limit: 20 });

  try {
    const response = await fetch(`/api/search?${params}`);
    const data = await response.json();

    hide(loadingEl);
    searchBtn.disabled = false;

    if (!response.ok) {
      showError(data.detail || '搜索失败，请重试');
      return;
    }

    if (data.total === 0) {
      showEmpty('未找到匹配的照片。');
      setStatus('');
      return;
    }

    renderResults(data);
    setStatus(`找到 ${data.total} 张照片 (${data.duration_ms}ms, ${data.search_type === 'text' ? '文本' : data.search_type === 'vector' ? '语义' : '混合'}搜索)`);

  } catch (err) {
    hide(loadingEl);
    searchBtn.disabled = false;
    showError('连接失败，请确认服务器正在运行。');
    console.error('Search error:', err);
  }
}

function renderResults(data) {
  resultsGrid.innerHTML = '';
  hide(emptyState);
  hide(errorState);
  show(resultsGrid);

  for (const photo of data.results) {
    const card = document.createElement('div');
    card.className = 'photo-card';
    card.dataset.photoUrl = photo.photo_url;

    const tags = (photo.tags || []).slice(0, 3).join(', ');
    const displayName = photo.file_name.length > 25
      ? photo.file_name.substring(0, 22) + '...'
      : photo.file_name;

    card.innerHTML = `
      <img src="${escapeHtml(photo.photo_url)}"
           alt="${escapeHtml(photo.caption_short)}"
           loading="lazy"
           onerror="this.parentElement.innerHTML='<div class=\\'card-body\\'><p style=\\'padding:40px;text-align:center;color:#999\\'>📷 照片不可用</p></div>'"
      />
      <div class="card-body">
        <div class="card-caption" title="${escapeHtml(photo.caption_short)}">
          ${escapeHtml(photo.caption_short)}
        </div>
        <div class="card-meta">
          <span class="card-scene">${escapeHtml(photo.scene)}</span>
          <span class="card-score">${photo.score}%</span>
        </div>
      </div>
    `;

    card.addEventListener('click', () => openPreview(photo));
    resultsGrid.appendChild(card);
  }
}

function showEmpty(message) {
  hide(resultsGrid);
  hide(errorState);
  hide(loadingEl);
  emptyState.innerHTML = `
    <div class="empty-icon">🔍</div>
    <p>${escapeHtml(message)}</p>
    <p style="font-size:0.85rem;color:var(--text-secondary);margin-top:4px">
      建议尝试其他关键词
    </p>
  `;
  show(emptyState);
}

function showError(message) {
  hide(resultsGrid);
  hide(emptyState);
  hide(loadingEl);
  errorState.innerHTML = `
    <p>${escapeHtml(message)}</p>
    <button class="retry-btn" onclick="doSearch(searchInput.value)">重试</button>
  `;
  show(errorState);
}

// ====== Voice Input ======
let recognition = null;

function initVoice() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    micBtn.title = '语音输入 (当前浏览器不支持)';
    micBtn.style.opacity = '0.3';
    micBtn.style.cursor = 'not-allowed';
    return;
  }

  recognition = new SpeechRecognition();
  recognition.lang = 'zh-CN';
  recognition.continuous = false;
  recognition.interimResults = true;

  recognition.onresult = (event) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) {
        searchInput.value = event.results[i][0].transcript;
      } else {
        searchInput.value = event.results[i][0].transcript;
      }
    }
  };

  recognition.onend = () => {
    micBtn.classList.remove('listening');
    if (searchInput.value.trim()) {
      doSearch(searchInput.value.trim());
    }
  };

  recognition.onerror = (event) => {
    micBtn.classList.remove('listening');
    if (event.error === 'not-allowed') {
      micBtn.title = '请允许使用麦克风权限';
    }
  };

  micBtn.addEventListener('click', () => {
    if (micBtn.classList.contains('listening')) {
      recognition.stop();
      micBtn.classList.remove('listening');
      return;
    }
    try {
      recognition.start();
      micBtn.classList.add('listening');
    } catch (e) {
      console.error('Voice start failed:', e);
    }
  });
}

// ====== Photo Preview Modal ======
function openPreview(photo) {
  modalImage.src = photo.photo_url;
  modalImage.alt = photo.caption_short || '';
  modalCaption.textContent = photo.caption_short || '';
  modalScene.textContent = photo.scene || '';
  modalScore.textContent = `匹配度: ${photo.score}%`;

  if (photo.caption_long) {
    modalCaptionLong.textContent = photo.caption_long;
    show(modalCaptionLong);
  } else {
    hide(modalCaptionLong);
  }

  if (photo.tags && photo.tags.length > 0) {
    modalTags.innerHTML = photo.tags.map(t => `<span>${escapeHtml(t)}</span>`).join('');
    show(modalTags);
  } else {
    hide(modalTags);
  }

  show(modal);
  document.body.style.overflow = 'hidden';
}

function closePreview() {
  hide(modal);
  document.body.style.overflow = '';
}

// Modal close handlers
modalClose.addEventListener('click', closePreview);
modal.addEventListener('click', (e) => {
  if (e.target === modal || e.target.classList.contains('modal-backdrop')) {
    closePreview();
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePreview();
});

// ====== Event Listeners ======
searchBtn.addEventListener('click', () => doSearch(searchInput.value));
searchInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') doSearch(searchInput.value);
});

examples.forEach(el => {
  el.addEventListener('click', () => {
    const query = el.dataset.query;
    searchInput.value = query;
    doSearch(query);
  });
});

// ====== Init ======
initVoice();

// ====== Gallery ======
const galleryGrid = document.getElementById('gallery-grid');
const galleryEmpty = document.getElementById('gallery-empty');
const galleryLoading = document.getElementById('gallery-loading');
const galleryError = document.getElementById('gallery-error');
const loadMoreBtn = document.getElementById('load-more');
const galleryEl = document.getElementById('gallery');
const resultsEl = document.getElementById('results');

let galleryPage = 1;
let galleryTotalPages = 1;
const GALLERY_PAGE_SIZE = 20;

async function loadGallery() {
  show(galleryLoading);
  hide(galleryEmpty);
  hide(galleryError);
  loadMoreBtn.disabled = true;

  try {
    const resp = await fetch(`/api/photos?page=${galleryPage}&page_size=${GALLERY_PAGE_SIZE}`);
    const data = await resp.json();

    hide(galleryLoading);
    galleryTotalPages = data.total_pages;

    if (galleryPage === 1 && data.total === 0) {
      show(galleryEmpty);
      return;
    }

    for (const photo of data.photos) {
      const card = document.createElement('div');
      card.className = 'photo-card';
      card.innerHTML = `
        <img src="${escapeHtml(photo.photo_url)}"
             alt="${escapeHtml(photo.caption_short)}"
             loading="lazy"
             onerror="this.parentElement.innerHTML='<div class=\\'card-body\\'><p style=\\'padding:40px;text-align:center;color:#999\\'>📷</p></div>'"
        />
        <div class="card-body">
          <div class="card-caption">${escapeHtml(photo.caption_short)}</div>
          <div class="card-meta">
            <span class="card-scene">${escapeHtml(photo.scene)}</span>
          </div>
        </div>
      `;
      card.addEventListener('click', () => {
        // Open modal with just the photo
        modalImage.src = photo.photo_url;
        modalCaption.textContent = photo.caption_short || '';
        modalScene.textContent = photo.scene || '';
        modalScore.textContent = '';
        hide(modalTags);
        hide(modalCaptionLong);
        show(modal);
        document.body.style.overflow = 'hidden';
      });
      galleryGrid.appendChild(card);
    }

    // Show/hide load more button
    if (galleryPage < galleryTotalPages) {
      show(loadMoreBtn);
      loadMoreBtn.disabled = false;
    } else {
      hide(loadMoreBtn);
    }

    galleryPage++;

  } catch (err) {
    hide(galleryLoading);
    galleryError.innerHTML = `<p>加载失败</p><button class="retry-btn" onclick="location.reload()">重试</button>`;
    show(galleryError);
    console.error('Gallery error:', err);
  }
}

loadMoreBtn.addEventListener('click', loadGallery);

// Override doSearch to show search results and hide gallery
const _origDoSearch = doSearch;
doSearch = function(q) {
  hide(galleryEl);
  show(resultsEl);
  _origDoSearch(q);
};

// Show gallery when search input is cleared (press Escape or clear button)
searchInput.addEventListener('search', function() {
  if (!this.value) {
    showGallery();
  }
});

// Load gallery on page load
loadGallery();

// Auto-focus search box
searchInput.focus();

// Keep showGallery/showSearch accessible
function showGallery() {
  show(galleryEl);
  hide(resultsEl);
}

function showSearch() {
  hide(galleryEl);
  show(resultsEl);
}
