# Contracts: Web UI

## REST API

### `GET /api/search`

Search photos using natural language.

**Request**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `q` | string | (required) | Search query (natural language) |
| `limit` | int | 20 | Max results (max: 100) |
| `threshold` | int | 3 | Min text matches before vector search |
| `vector` | bool | false | Force vector search |

**Response 200**:

```json
{
  "query": "海滩",
  "total": 5,
  "duration_ms": 15,
  "search_type": "text",
  "results": [
    {
      "rank": 1,
      "file_name": "beach_sunset.jpg",
      "photo_url": "/api/photos/test_photos/beach_sunset.jpg",
      "caption_short": "沙滩日落",
      "caption_long": "金色夕阳洒在沙滩上，海浪轻轻拍打岸边",
      "scene": "户外",
      "tags": ["沙滩", "日落", "金色"],
      "score": 95,
      "search_type": "text"
    }
  ]
}
```

**Response 400** (empty query):

```json
{
  "detail": "Query parameter 'q' is required"
}
```

**Response 404** (no database):

```json
{
  "detail": "Database not found at ./albumind.db. Run `albumind index` first."
}
```

### `GET /api/photos/{path:path}`

Serve a photo file for browser display.

**Request**: `GET /api/photos/test_photos/beach_sunset.jpg`

**Response 200**: The photo file with appropriate Content-Type header.

**Response 404**: `{"detail": "Photo not found"}`

### `GET /api/stats`

Get indexing statistics (same as `albumind status`).

**Response 200**:

```json
{
  "total": 45,
  "indexed": 45,
  "pending": 0,
  "failed": 0,
  "stale": 0,
  "last_indexed": "2026-06-07 09:37:32"
}
```

### `GET /`

Serve the main web page (`index.html`).

**Response 200**: HTML page with search interface.

## Frontend Contract

### HTML Structure

```html
<!-- Main layout -->
<div id="app">
  <header>
    <h1>Albumind</h1>
    <p class="subtitle">自然语言照片搜索</p>
  </header>
  
  <div id="search-container">
    <div id="search-box">
      <input type="text" id="search-input" placeholder="描述你想找的照片..." />
      <button id="mic-btn" title="语音输入">🎤</button>
      <button id="search-btn">搜索</button>
    </div>
  </div>
  
  <div id="results">
    <!-- Result grid rendered by JS -->
  </div>
  
  <div id="photo-modal" class="modal hidden">
    <!-- Large photo preview -->
  </div>
</div>
```

### CSS Design Tokens

```css
:root {
  --bg: #f8f9fa;
  --card-bg: #ffffff;
  --text: #1a1a2e;
  --text-secondary: #6c757d;
  --accent: #4361ee;
  --accent-hover: #3a56d4;
  --border: #dee2e6;
  --shadow: 0 2px 8px rgba(0,0,0,0.08);
  --radius: 12px;
  --max-width: 1200px;
}
```

### JavaScript API

```javascript
// Search function
async function search(query, options = {}) {
  const params = new URLSearchParams({ q: query, ...options });
  const response = await fetch(`/api/search?${params}`);
  return response.json();
}

// Get photo stats
async function getStats() {
  const response = await fetch('/api/stats');
  return response.json();
}
```

### Voice Input API

```javascript
// Web Speech API integration
const recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
recognition.lang = 'zh-CN';
recognition.continuous = false;
recognition.interimResults = true;

micBtn.addEventListener('click', () => {
  recognition.start();
  micBtn.classList.add('listening');
});

recognition.onresult = (event) => {
  const transcript = event.results[0][0].transcript;
  searchInput.value = transcript;
};

recognition.onend = () => {
  micBtn.classList.remove('listening');
  // Auto-submit if we have a query
  if (searchInput.value.trim()) {
    doSearch(searchInput.value.trim());
  }
};
```

## Error Handling

| Scenario | Frontend Behavior |
|----------|-------------------|
| Database not found | Show error banner with link to CLI instructions |
| API network error | Show "连接失败" with retry button |
| No results | Show empty state with example queries |
| Voice not supported | Hide mic button, show tooltip |
| Mic permission denied | Show toast "请允许使用麦克风" |
| Photo file not found | Show placeholder image "📷" |
