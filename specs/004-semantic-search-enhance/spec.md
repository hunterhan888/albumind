# Feature Specification: 语义搜索增强 (Semantic Search Enhance)

**Feature Branch**: `004-semantic-search-enhance`

**Created**: 2026-06-08

**Status**: Draft

**Input**: User description: "web首页一打开做一个所有照片的展示，可以做成分页形式。现在用户说 找到我之前胖的照片、找一张我戴着花的照片 这样的表达还没有实现，需要实现这些功能，这个功能是区别去传统图片搜索的核心。"

## Clarifications

This feature builds on Phase 2 (Search CLI) and Phase 3 (Web UI).

### Session 2026-06-08

- Q: 大图预览右侧展示哪些结构化数据？ → A: 展示全部 AI 生成字段（caption_short, caption_long, scene, tags, main_subjects, activities, style_labels, quality_flags, people_count, taken_at），其中 caption_short、tags、scene 可编辑。
- Q: 编辑数据后如何保存？ → A: 直接保存用户输入到数据库，不经过 LLM 重新生成。

**Constitution Alignment**:
- **Principle I** (搜索时省钱): Complex semantic queries (<15% of searches) use CLIP vector search; 80%+ remain text-only.
- **Principle III** (两级过滤设计): Text matching first (for known keywords like "花", "胖"), vector fallback for semantic understanding.
- **Principle V** (隐私优先): All CLIP vector computation runs locally. No data leaves the machine.

> **2026-06-08 更新**: US2（语义向量搜索）因 CLIP 环境依赖问题已取消。当前实现范围：照片画廊 + 搜索结果显示增强。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Photo Gallery with Pagination (Priority: P1)

As a user, I want to see all my indexed photos displayed as a gallery when I open the web page, so I can browse without typing a search query.

**Why this priority**: Without a gallery, new users see an empty search box and don't know what photos are available. Gallery provides immediate value.

**Independent Test**: Open the web page and verify that photo thumbnails appear in a grid layout below the search box, with pagination controls at the bottom.

**Acceptance Scenarios**:

1. **Given** a database with 45 indexed photos, **When** the user opens the web page, **Then** the first 20 photos are displayed as thumbnails in a grid
2. **Given** more than 20 photos exist, **When** the user scrolls to the bottom, **Then** a "加载更多" button or pagination controls are shown
3. **Given** the user clicks a pagination page number, **When** navigating, **Then** the next set of photos is loaded without page reload
4. **Given** photos are loaded, **When** displayed, **Then** each thumbnail shows file name and caption_short

---

### ~~User Story 2 - Complex Semantic Search (Priority: P1)~~ ❌ 已取消

**取消原因**: CLIP 因 numpy 版本冲突无法在当前环境安装。等以后环境改善后可重新评估。

---

### User Story 3 - Search Result Relevance Display (Priority: P2)

As a user, I want to understand why a photo was returned as a search result, so I can trust and refine my searches.

**Why this priority**: Explainability builds trust and helps users craft better queries.

**Independent Test**: Search for a complex query and verify that each result shows which terms matched and whether text or vector search found it.

**Acceptance Scenarios**:

1. **Given** search results from text matching, **When** displayed, **Then** each result shows which keywords matched (e.g., "匹配: 花")
2. **Given** search results from vector search, **When** displayed, **Then** each result shows "语义匹配" label with similarity percentage

### Edge Cases

- What happens when the gallery has no photos? (Show "暂无照片，请先运行 albumind index")
- How does pagination handle very large photo sets (10,000+)? (Page numbers truncated with "...", e.g., 1 2 3 ... 10)
- What happens when editing and saving fails? (Show error toast, keep edit state)
- What happens when the photo file no longer exists? (Show placeholder "📷 照片不可用" in the preview modal)
- How does preview handle very large images? (Image max-width: 60vw, scrollable if needed)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST display all photos as a paginated gallery on the web home page, default 20 photos per page
- **FR-002**: System MUST provide a `GET /api/photos` endpoint that returns paginated photo list (page, page_size, total, photos[])
- **FR-003**: Pagination MUST use page number controls (上一页/下一页 + 页码) instead of infinite scroll / load-more
- **FR-004**: System MUST display search result explanation showing which keywords matched (e.g., "匹配: 花")
- **FR-005**: Photo preview modal MUST show the full image without cropping, with structured metadata panel on the right side
- **FR-006**: Preview metadata panel MUST display all AI-generated fields: caption_short, caption_long, scene, tags, main_subjects, activities, style_labels, quality_flags, people_count, taken_at
- **FR-007**: caption_short, tags, and scene MUST be editable inline in the preview modal
- **FR-008**: Edits MUST be saved directly to the database via a `PUT /api/photos/{id}` endpoint
- **FR-009**: Gallery pagination MUST show page numbers with 上一页/下一页 buttons

### Key Entities

- **PhotoGallery**: Paginated collection of all photos, with page number, page size, total count, total_pages
- **PhotoPreview**: Large photo view with editable metadata panel on the right side

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Gallery page loads first 20 photos in under 1 second
- **SC-002**: Gallery pagination with page numbers allows navigating to any page in 1 click
- **SC-003**: Search result explanations clearly show which keywords matched
- **SC-004**: Photo preview shows full image and all metadata fields on the right
- **SC-005**: Users can edit caption, tags, and scene and save changes to database

## Assumptions

- CLIP model and torch are not yet installed; Phase 1 photo embeddings may not exist
- Gallery shows all photos from the database, ordered by most recent first
- Pagination uses infinite scroll with "加载更多" button (not traditional page numbers)
- Complex queries like "我之前胖的照片" rely on CLIP's visual understanding — exact results depend on photo content
- Search results combine text and vector matches, with text matches ranked higher
