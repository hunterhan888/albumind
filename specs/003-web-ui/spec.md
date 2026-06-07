# Feature Specification: Web UI

**Feature Branch**: `003-web-ui`

**Created**: 2026-06-07

**Status**: Draft

**Input**: User description: "为 Albumind 创建一个 Web 界面。用户通过浏览器访问网页，用户可以在搜索框中输入自然语言描述，需要支持用户的语音输入。后端调用现有的搜索引擎（FTS5 + CLIP向量搜索），返回匹配的照片缩略图展示在页面上。要求：FastAPI 后端，简单的 HTML/CSS/JS前端，支持照片预览和大图查看，搜索速度尽可能快，界面干净简洁适合面试展示。"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Search Photos via Web Interface (Priority: P1)

As a user, I want to open a web page, type a natural language description into a search box, and see matching photos displayed as thumbnails, so I can find photos without using the command line.

**Why this priority**: The entire purpose of Phase 3 is to provide a web-based search interface. Without it, there is no Phase 3.

**Independent Test**: Can be fully tested by opening the web page, typing "海滩" or "beach" in the search box, and verifying that matching photo thumbnails appear.

**Acceptance Scenarios**:

1. **Given** the web server is running, **When** the user opens the page in a browser, **Then** a clean search interface is displayed with a prominent search box
2. **Given** the user types a search query, **When** they press Enter or click Search, **Then** matching photo thumbnails appear in a grid layout within 2 seconds
3. **Given** a search that returns no results, **When** the search completes, **Then** a "No photos found" message is displayed with a suggestion to try a different query
4. **Given** a search that returns results, **When** displayed, **Then** each photo shows: thumbnail image, caption_short, scene, and match score

---

### User Story 2 - Voice Input for Search (Priority: P1)

As a user, I want to speak my search query instead of typing it, so I can search hands-free or when it's more convenient.

**Why this priority**: Voice input is explicitly requested and significantly improves the demo experience during interviews.

**Independent Test**: Can be tested by clicking the microphone icon on the search box, speaking a query, and verifying that the transcribed text appears in the search box and triggers a search.

**Acceptance Scenarios**:

1. **Given** the search page is open, **When** the user clicks the microphone icon, **Then** the browser starts listening for voice input (microphone permission prompt if needed)
2. **Given** the browser is listening, **When** the user speaks a search query, **Then** the transcribed text appears in the search box
3. **Given** voice transcription completes, **When** the user stops speaking, **Then** the search is automatically triggered with the transcribed text
4. **Given** the browser does not support speech recognition, **When** the page loads, **Then** the microphone icon is hidden or disabled with a tooltip

---

### User Story 3 - Photo Preview and Large View (Priority: P2)

As a user, I want to click on a photo thumbnail to see a larger version, so I can view photo details more clearly.

**Why this priority**: Photo preview completes the search experience. Without it, users can see thumbnails but can't examine photos.

**Independent Test**: Can be tested by clicking a search result thumbnail and verifying a larger version of the photo is displayed in an overlay or new view.

**Acceptance Scenarios**:

1. **Given** search results are displayed, **When** the user clicks a photo thumbnail, **Then** a larger version of the photo is shown in an overlay/modal
2. **Given** the photo preview overlay is open, **When** the user clicks outside the photo or presses Escape, **Then** the overlay closes
3. **Given** the photo preview overlay is open, **When** viewed, **Then** the photo details (caption, scene, tags, score) are shown alongside the image

### Edge Cases

- What happens when the database file doesn't exist? (Show an error page with instructions to run `albumind index` first)
- What happens when the backend server is not running? (Show a "Connection refused" error or loading spinner that times out)
- How does the system handle very large photo libraries (10,000+ photos)? (Search still works; thumbnails may take longer to load)
- What happens when a photo file has been deleted after indexing? (Show a placeholder image with "File not found" text)
- How does the system handle network errors during search? (Show an error message with retry option)
- What if the microphone permission is denied? (Show a tooltip explaining how to enable it)
- How does the system handle special characters or HTML injection in search queries? (Sanitize input before display)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST serve a web page with a search interface accessible via browser at `http://localhost:8000`
- **FR-002**: System MUST provide a search API endpoint that accepts a text query and returns matching photos with: file path, thumbnail URL, caption_short, scene, tags, match score
- **FR-003**: The search API MUST reuse the existing SearchEngine (FTS5 + optional CLIP vector search) from Phase 2
- **FR-004**: System MUST serve photo files as HTTP-accessible images for thumbnail display in the browser
- **FR-005**: System MUST display search results as a responsive grid of photo thumbnails with caption, scene, and score
- **FR-006**: System MUST support voice input via browser SpeechRecognition API with a microphone button in the search box
- **FR-007**: System MUST provide a photo preview overlay/modal when a thumbnail is clicked, showing a larger version of the photo and its metadata
- **FR-008**: Search results MUST load within 2 seconds for typical queries (text-only search on <1,000 photos)
- **FR-009**: The web interface MUST work without page reload on each search (single-page style)
- **FR-010**: System MUST display a friendly error message when the database is missing or empty
- **FR-011**: System MUST sanitize user input to prevent XSS in search queries and result display

### Key Entities

- **SearchQuery**: User's natural language input, submitted via text input or voice transcription
- **SearchResult**: Photo match with thumbnail URL, metadata (caption, scene, tags, score), and file reference
- **PhotoPreview**: Large-view overlay showing the photo image alongside its full metadata

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: User can type a search query and see results in under 2 seconds for a library of 1,000 photos
- **SC-002**: User can speak a search query and see results without touching the keyboard
- **SC-003**: 100% of searchable photos can be previewed in the large-view overlay
- **SC-004**: The web interface launches with a single command and is accessible at a local URL without additional configuration
- **SC-005**: The interface is visually clean and presentable for interview/team demo purposes

## Assumptions

- The Phase 2 SearchEngine and database already exist and are functional
- Photo files are accessible from the server via local file paths (no cloud storage)
- The web server runs on the same machine as the photo files
- Voice input uses the browser's built-in Web Speech API (no external speech service)
- Single-user mode (no authentication or multi-user support needed)
- The interface should work on modern browsers (Chrome, Firefox, Edge, Safari)
- No mobile responsive design required for v1 (but should not break on mobile)
