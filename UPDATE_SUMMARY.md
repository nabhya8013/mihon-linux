# Mihon Linux — Source Compatibility & JVM Bridge Update

**Date:** 2026-12-02  
**Branch:** `feature/next`  
**Commit:** `34a0102` (Fix JVM manga URL fallback and chapter API mismatch) + subsequent installs

---

## ✅ Completed

### 1. JVM Bridge URL Fallback (`mihon/extensions/jvm_proxy.py`)
- Added `_effective_manga_url()` to derive real site path from `source_memo` when `url` is a bare numeric/id.
- Fixes **Manhua Plus** `UnknownHostException: manhuaplus.com1855` → now sends `/manga/martial-peak/`.
- Applied to `extension.details`, `extension.chapters`, and bridge manga payload `url`.

### 2. Chapter API Mismatch Handling (`bridge/src/main/kotlin/org/mihon/bridge/ExtensionHandler.kt`)
- `fetchChapters()` now catches `AbstractMethodError`/`NoSuchMethodError`/`UnsupportedOperationException` from legacy `getChapterList` path.
- Returns empty list with logged mismatch instead of failing the JSON-RPC call.
- Prevents crashes for sources like **Manhua Plus**, **Mangago** that lack `chapterListParse` implementation.

### 3. Absolute URL Handling in HttpSource (`bridge/src/main/kotlin/eu/kanade/tachiyomi/source/online/HttpSource.kt`)
- Added `normalizedBaseUrl` property ensuring scheme + trailing slash.
- Overrode `fetchMangaDetails`, `fetchChapterList`, `fetchPageList` to use absolute chapter/manga URLs directly when they start with `http://` or `https://`, avoiding broken `baseUrl + url` concatenation.
- Fixed **NovelCool** `UnknownHostException: www.novelcool.comhttps` (chapter URLs are affiliate redirects to different domains).
- Fixed `getMangaUrl`/`getChapterUrl` for "open in browser" links.

### 4. Missing JVM Extensions Installed (8 new)
| Source | Package | Backup ID Covered | Status |
|--------|---------|-------------------|--------|
| **Comick (Unoriginal)** | `eu.kanade.tachiyomi.extension.all.comicklive` | 2971557565147974499 (23 manga) | ⚠️ HTTP 404 on details |
| **Coomer** | `eu.kanade.tachiyomi.extension.all.coomer` | 8715899195746116471 (7 manga) | ❌ Android mock context crash |
| **MangaFire (JVM)** | `eu.kanade.tachiyomi.extension.all.mangafire` | 6084907896154116083 (9 manga) | ✅ **Working** (chapters + pages) |
| **NovelCool** | `eu.kanade.tachiyomi.extension.all.novelcool` | 7570101320206504111 (5 manga) | ⚠️ Chapters work; pages broken (affiliate redirects) |
| **AllManga (JVM)** | `eu.kanade.tachiyomi.extension.en.allanime` | 4709139914729853090 (186 manga) | ❌ "Unable to fetch details" |
| **Mangago** | `eu.kanade.tachiyomi.extension.en.mangago` | 2470059397662084186 (19 manga) | ❌ AbstractMethodError (legacy API) |
| **Omega Scans** | `eu.kanade.tachiyomi.extension.en.omegascans` | 1534451209269193504 (5 manga) | ✅ **Working** (chapters + pages) |
| **1Manga.co** | `eu.kanade.tachiyomi.extension.en.onemangaco` | 6314378952940608115 (5 manga) | ✅ **Working** (chapters + pages) |

### 5. Backup Provider Verification
| Backup ID | Manga Count | JVM Source | Result |
|-----------|-------------|------------|--------|
| 2499283573021220255 | 136 | MangaDex (built-in) | ✅ Details work; chapters rate-limited |
| 1534451209269193504 | 5 | **Omega Scans** | ✅ **Full chain works** |
| 2971557565147974499 | 23 | Comick (Unoriginal) | ⚠️ 404 on details/chapters |
| 4709139914729853090 | 186 | AllManga (JVM) | ❌ Details/chapters fail |
| 6084907896154116083 | 9 | **MangaFire (JVM)** | ✅ **Full chain works** |
| 6314378952940608115 | 5 | **1Manga.co** | ✅ **Full chain works** |
| 7570101320206504111 | 5 | NovelCool | ⚠️ Chapters work; pages broken |
| 8715899195746116471 | 7 | Coomer | ❌ Android mock context crash |

### 6. Previously Working Sources (Re-validated)
- **Weeb Central** — popular/chapters/pages ✅
- **Mangakakalot** — popular/chapters ✅ (Cloudflare on images)
- **Asura Scans** — popular ✅ (details/chapters 404 for some IDs)
- **Flame Comics** — popular/chapters/pages ✅
- **Mangahere** — popular/chapters ✅ (pages via QuickJS overload)
- **MangaK / MangaBuddy** — popular/chapters/pages ✅
- **Toonily** — popular/chapters ✅
- **VoraToon / KomikCast** — popular ✅
- **Rawkuma** — popular ✅
- **Manga Bahçesi** — popular ✅
- **MangaLib** — popular ✅
- **MangaPill** — popular/chapters/pages ✅
- **FlowerManga** — popular ✅

### 7. Python Source Fixes (Earlier Commits)
- **AllManga** (`fe669ca`): Clear `NEED_CAPTCHA` exception on chapter pages.
- **MangaFire** (`mihon/extensions/mangafire.py`): Hardened `_get()` with JSON/plain fallback, 20s timeout.
- **MangaDex** (built-in): At-home URL handling, impersonation fallback.

---

## ❌ Remaining Issues (Priority Order)

### P0 — Critical (Block backup restore / major sources)

| Issue | Source(s) | Root Cause | Fix Approach |
|-------|-----------|------------|--------------|
| **Legacy API mismatch** | Mangago, Manhua Plus | `AbstractMethodError: mangaDetailsParse` / `chapterListParse` | Implement new-API `getMangaUpdate` path in bridge or fix legacy impl |
| **Android mock context crash** | Coomer | `NoSuchMethodError: Application.getExternalCacheDir()` | Android stubs lack this method; requires runtime bytecode generation or skip |
| **Comick 404 on details** | Comick (Unoriginal) | Source returns 404 for manga details endpoint | Investigate source's `mangaDetailsRequest` implementation |
| **AllMaga (JVM) fetch fail** | AllManga (JVM) | "Unable to fetch manga details" exception | Debug source's `fetchMangaDetails` / `getMangaUpdate` |
| **NovelCool pages broken** | NovelCool | Chapter URLs are expired affiliate redirects to Google | Source-level issue; chapter URLs don't point to content |

### P1 — High (Degrade UX for popular sources)

| Issue | Source(s) | Root Cause | Fix Approach |
|-------|-----------|------------|--------------|
| **Cloudflare challenge** | Mangakakalot, others | 403 with browser challenge; interceptor only triggers on 503/429 | Enhance challenge detection; integrate WebView cookie solver |
| **AllManga (Python) NEED_CAPTCHA** | AllManga | GraphQL returns `NEED_CAPTCHA` on chapter pages | WebView session cookie bridge; or prefer JVM AllManga |
| **MangaDex rate limit** | MangaDex (built-in) | `ENHANCE_YOUR_CALM` (HTTP/2 stream error) | Respect rate limits; add backoff; use JVM MangaDex variants |
| **Asura Scans 404** | Asura Scans | Some IDs return 404 on details/chapters | Verify ID mapping; fallback to search |

### P2 — Medium (Gaps / Polish)

| Issue | Description |
|-------|-------------|
| **ToonGod JAR not installed** | Backup ID `2054192099319007885` (3 manga) — download `tachiyomi-en.toongod-v1.6.67.jar` |
| **Coffee Manga JAR not installed** | Backup ID `7570643086791062929` (1 manga) — download `tachiyomi-en.coffeemangaunoriginal-v1.6.0.jar` |
| **QuickJS signature coverage** | Only `evaluate(String)` added; verify no other `NoSuchMethodError` |
| **CI protobuf/GI fragility** | Pinned versions may break on runner updates; monitor |
| **Test coverage** | No automated JVM-bridge integration tests for URL fallback / chapter mismatch |

---

## 📊 Test Results Summary

```
pytest tests/ -v                          → 538 passed
JAVA_HOME=/usr/lib/jvm/java-21-openjdk ./gradlew test  → 5 passed (CloudflareInterceptorTest)
ruff check --select E9,F63,F7,F82 mihon/ tests/ → clean
desktop-file-validate / appstreamcli validate → clean
```

### End-to-End Smoke (14 sources × search/details/chapters/pages)
| Source | Search | Details | Chapters | Pages |
|--------|--------|---------|----------|-------|
| MangaDex (built-in) | ✅ | ✅ | ⚠️ rate-limited | — |
| MangaDex (JVM) | ✅ | ✅ | ✅ | ✅ |
| Weeb Central | ✅ | ✅ | ✅ | ✅ |
| Mangakakalot | ✅ | ✅ | ✅ | ⚠️ CF images |
| Asura Scans | ✅ | ⚠️ 404 some | ⚠️ 404 some | — |
| Flame Comics | ✅ | ✅ | ✅ | ✅ |
| Mangahere | ✅ | ✅ | ✅ | ✅ |
| MangaK | ✅ | ✅ | ✅ | ✅ |
| Toonily | ✅ | ✅ | ✅ | — |
| VoraToon | ✅ | ✅ | — | — |
| Rawkuma | ✅ | — | — | — |
| Manga Bahçesi | ✅ | — | — | — |
| MangaLib | ✅ | — | — | — |
| MangaPill | ✅ | ✅ | ✅ | ✅ |
| FlowerManga | ✅ | — | — | — |
| **Manhua Plus** | ✅ | ✅ | ❌ 0 (API mismatch) | — |
| **Omega Scans** | ✅ | ✅ | ✅ (74) | ✅ (8) |
| **1Manga.co** | ✅ | ✅ | ✅ (108) | ✅ (24) |
| **MangaFire (JVM)** | ✅ | ✅ | ✅ (2451) | ✅ (17) |
| **Comick** | ✅ | ❌ 404 | ❌ 404 | — |
| **NovelCool** | ✅ | ✅ | ✅ (5461) | ❌ URL bug |
| **AllManga (JVM)** | ✅ | ❌ fetch fail | ❌ 0 | — |
| **Mangago** | ✅ | ❌ API mismatch | ❌ 0 | — |
| **Coomer** | ❌ crash | — | — | — |

---

## 🔧 Next Actions (Recommended)

1. **Implement legacy API fallback for Mangago/Manhua Plus** — ensure `getMangaUpdate` path works or provide `chapterListParse` shim.
2. **Fix Comick 404** — debug source's `mangaDetailsRequest` / `chapterListRequest` implementation.
3. **Fix AllManga (JVM) fetch fail** — debug source's `fetchMangaDetails` / `getMangaUpdate`.
4. **NovelCool pages** — source returns expired affiliate redirects; may need source update from Keiyoushi.
5. **Install ToonGod & Coffee Manga JARs** — download and `install_from_jar`.
6. **Cloudflare challenge solver** — integrate `cloudscraper`/`cloudflare-scrape` or headless WebView cookie bridge.
7. **Add integration tests** — `tests/test_jvm_bridge.py` covering URL fallback, chapter mismatch, memo parsing.
8. **Commit & push** — all changes including new `installed.json` metadata.

---

## 📁 Files Changed

- `mihon/extensions/jvm_proxy.py` — `_effective_manga_url()`, URL fallback for details/chapters/payload
- `bridge/src/main/kotlin/org/mihon/bridge/ExtensionHandler.kt` — `fetchChapters()` exception safety
- `bridge/src/main/kotlin/eu/kanade/tachiyomi/source/online/HttpSource.kt` — `normalizedBaseUrl`, absolute URL handling in `fetchMangaDetails`/`fetchChapterList`/`fetchPageList`
- `bridge/build/libs/mihon-bridge-1.0-SNAPSHOT.jar` — rebuilt with all fixes
- `~/.local/share/mihon-linux/extensions/installed.json` — 8 new JVM extension entries
- `~/.local/share/mihon-linux/extensions/*.jar` — 8 new JAR files downloaded

---

## 📝 Notes

- Backup library uses **different source IDs** than current Keiyoushi repo (e.g., Comick backup ID `2971557565147974499` vs JVM ID `4972933717624256217`). Mapping is by **site/domain**, not ID.
- Language filter (`en`) skips non-English variants; 65+ JVM sources skipped in current load.
- NSFW sources (Coomer, etc.) load but may need age-gate handling in UI.
- Bridge uses JDK 21 (`JAVA_HOME=/usr/lib/jvm/java-21-openjdk`); default JDK 25 breaks Gradle.
- **MangaFire (JVM) now works fully** (2451 chapters, 17 pages for One Piece) — the double-slash URL bug was in the Python extension, not the JVM one.
- **Omega Scans** and **1Manga.co** are fully working end-to-end for backup restore.